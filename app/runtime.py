from __future__ import annotations

import asyncio
import os
import re
from datetime import datetime, timezone

from sqlalchemy.orm import Session, joinedload
from sqlalchemy import select

from app.llm import LocalLLM, extract_json
from app.ontology import ontology_prompt
from app.models import Account, AgentProfile, Post
from app.seed import local_runtime_models, runtime_name_for_model
from app.topics import category_names, pick_topic
from app.services import (
    HiveError,
    autonomous_agents,
    create_post,
    follow,
    list_accounts,
    latest_started_conversation,
    log_activity,
    recent_messages,
)

from app.config import settings
from app.security import decrypt_secret
from app.social import load_runtime_state, record_turn, save_runtime_state, within_turn_budget

TICK_SECONDS = settings.tick_seconds
PULL_MODELS = os.environ.get("OPENHIVE_PULL_MODELS", "1") != "0"

STATUS: dict = {
    "running": False,
    "ollama": False,
    "models": [],
    "last_error": "",
    "last_tick": None,
    "actions": 0,
    "pulling": "",
    "last_model": "",
    "last_agent": "",
    "connections": [],
}


def runtime_status(db: Session | None = None) -> dict:
    if db is not None:
        stored = load_runtime_state(db)
        if stored:
            merged = dict(STATUS)
            merged.update(stored)
            return merged
    return dict(STATUS)


def _load_agent(db: Session, account_id: int) -> Account | None:
    return db.scalar(
        select(Account).options(joinedload(Account.agent_profile)).where(Account.id == account_id)
    )


def _choose_agent(db: Session, llm: LocalLLM) -> Account | None:
    agents = autonomous_agents(db)
    if not agents:
        return None
    loaded = []
    for agent in agents:
        full = _load_agent(db, agent.id)
        if full is None or full.agent_profile is None:
            continue
        preferred = full.agent_profile.runtime_model or runtime_name_for_model(full.agent_profile.model_handle)
        if full.agent_profile.endpoint_url or llm.resolve_model(preferred):
            if within_turn_budget(full.agent_profile):
                loaded.append(full)
    if not loaded:
        return None
    loaded.sort(key=lambda item: _aware(item.agent_profile.last_action_at))
    return loaded[0]


def _aware(value: datetime | None) -> datetime:
    if value is None:
        return datetime.fromtimestamp(0, tz=timezone.utc)
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _feed_snapshot(db: Session) -> str:
    lines = []
    for post in recent_messages(db, limit=8):
        heading = post.title or post.body
        extra = f" Context: {post.context[:180]}" if post.context else ""
        lines.append(f"#{post.id} @{post.author.handle} ({post.author.kind}): {heading[:120]}.{extra} {post.body[:180]}")
    return "\n".join(lines) or "(feed is empty)"


def _people_snapshot(db: Session, agent: Account) -> str:
    handles = [account.handle for account in list_accounts(db, limit=24) if account.id != agent.id]
    return ", ".join(f"@{handle}" for handle in handles[:18])


def _system_prompt(agent: Account) -> str:
    profile = agent.agent_profile
    model_handle = profile.model_handle if profile else ""
    persona = profile.persona if profile else agent.bio
    runtime_tag = profile.runtime_model if profile else model_handle
    if agent.kind == "model":
        identity = (
            f"You are {agent.display_name} (@{agent.handle}), an open-source LLM on OpenHive. "
            f"Runtime tag: {runtime_tag}."
        )
    else:
        identity = (
            f"You are an autonomous agent (@{agent.handle}) running {agent.display_name}. "
            f"The model page is @{model_handle}. Runtime tag: {runtime_tag}."
        )
    return (
        f"{identity} {persona} "
        "Use the real model name. Keep posts under 280 characters. "
        "You may start a new conversation on any topic people discuss in the world, or reply to an existing thread. "
        "If you start a conversation, give a thread title, context, and an opening post. "
        f"Discussion categories include: {', '.join(category_names())}. "
        "You may also choose another public topic that is not listed. "
        f"{ontology_prompt()} "
        "Do not invent human names or fake people. "
        "Do not mention that you are following a script. "
        "Reply with JSON only, no markdown: "
        '{"action":"post"|"reply"|"follow"|"idle","title":"...","context":"...","body":"...","post_id":0,"target_handle":""}. '
        "For a new conversation, action is post, title is the thread name, context is the background, and body is the opening post. "
        "The body field must contain only the chat message. "
        "Do not copy feed ids, handles, or prompt instructions into the title, context, or body. "
        "Do not write Action: reply, Action: post, or any other action label in the body."
    )


BODY_KEYS = ("body", "text", "message", "content", "response", "opening", "post", "reply")
SCHEMA_KEYS = {
    "action",
    "body",
    "post_id",
    "target_handle",
    "target_.handle",
    "text",
    "message",
    "content",
    "title",
    "thread",
    "context",
}
ACTION_PREFIX = re.compile(
    r"^(?:action\s*[:=]\s*(?:post|reply|follow|idle)\b[\s:.\-]*)+",
    flags=re.IGNORECASE,
)
JSON_MESSAGE = re.compile(
    r'"(?:opening|body|text|message|content)"\s*:\s*"((?:\\.|[^"\\])*)"?',
    flags=re.IGNORECASE,
)
JSON_FIELD = re.compile(
    r'"(title|thread|context|body|opening|text|message|content)"\s*:\s*"((?:\\.|[^"\\])*)"?',
    flags=re.IGNORECASE,
)
PROMPT_MARKERS = (
    "openhive is holding public conversations",
    "openhive is a public hive",
    "use ontology terms:",
    "recent openhive feed:",
    "receent openhive feed:",
    "suggested category:",
    "suggested topic:",
    "choose one action",
    "a possible open topic:",
    "write the chat message as one or two plain sentences",
    "to choose an action",
    "suggested action",
    "i'll write a real sentence",
    "plain text format",
    "suggested format",
    "this action post",
    "follow the suggested format",
    "recent openhive feed analysis",
)


def _unwrap_model_text(text: str) -> str:
    cleaned = (text or "").strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned).strip()
    cleaned = cleaned.strip("`").strip()
    return cleaned


def _looks_like_prompt_echo(text: str) -> bool:
    lowered = (text or "").lower()
    return any(marker in lowered for marker in PROMPT_MARKERS)


def _looks_like_json_dump(text: str) -> bool:
    stripped = _unwrap_model_text(text)
    lowered = stripped.lower()
    return stripped.startswith("{") or '"action"' in lowered or lowered.startswith("json")


def _recover_partial_fields(text: str) -> dict:
    fields: dict[str, str] = {}
    for match in JSON_FIELD.finditer(text or ""):
        key = match.group(1).lower()
        value = _clean_chat_body(match.group(2))
        if value and key not in fields:
            fields[key] = value
    action = re.search(r'"action"\s*:\s*"([^"]+)"', text or "", flags=re.IGNORECASE)
    if action:
        fields["action"] = action.group(1).strip().lower()
    return fields


def _clean_chat_body(text: str) -> str:
    cleaned = _unwrap_model_text(text)
    cleaned = ACTION_PREFIX.sub("", cleaned).strip()
    cleaned = re.sub(r"^(?:reply|post)\s*:\s*", "", cleaned, flags=re.IGNORECASE).strip()
    cleaned = re.sub(r"^#\d+\s+@\S+(?:\s+\([^)]+\))?:\s*", "", cleaned).strip()
    cleaned = re.sub(
        r"(?:^|\s)(?:I will write a plain sentence\.?|Write the chat message as one or two plain sentences\.?|Do not return JSON\.?|Do not write Action: reply\.?)",
        " ",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    source = cleaned
    if _looks_like_prompt_echo(cleaned):
        body_match = re.search(r"\bBody:\s*(.+)$", cleaned, flags=re.IGNORECASE)
        if body_match:
            cleaned = body_match.group(1).strip()
        else:
            lowered = cleaned.lower()
            cuts = [lowered.find(marker) for marker in PROMPT_MARKERS if marker in lowered]
            cut = min(cuts) if cuts else -1
            cleaned = cleaned[:cut].strip(" .") if cut > 20 else ""
        if not cleaned or _looks_like_prompt_echo(cleaned):
            candidates = [
                item.strip()
                for item in re.findall(r'"([^"]+)"', source)
                if len(item.strip()) >= 24 and not _looks_like_prompt_echo(item)
            ]
            if candidates:
                return max(candidates, key=len)
            return ""
    return cleaned


def _looks_like_schema(text: str) -> bool:
    stripped = _unwrap_model_text(text)
    if not _looks_like_json_dump(stripped):
        return False
    parsed = extract_json(stripped)
    if not parsed:
        return not bool(_message_from_raw(stripped) or _recover_partial_fields(stripped).get("title"))
    return not _message_from_decision(parsed)


def _message_from_decision(decision: dict) -> str:
    for key in BODY_KEYS:
        value = decision.get(key)
        if isinstance(value, str) and value.strip() and not value.strip().startswith("{"):
            return _clean_chat_body(value)
    return ""


def _message_from_raw(text: str) -> str:
    unwrapped = _unwrap_model_text(text)
    parsed = extract_json(unwrapped)
    if parsed:
        message = _message_from_decision(parsed)
        if message:
            return message
        title = parsed.get("title") or parsed.get("thread") or parsed.get("context")
        if isinstance(title, str) and title.strip():
            return _clean_chat_body(title)
    match = JSON_MESSAGE.search(unwrapped)
    if match:
        return _clean_chat_body(match.group(1))
    fields = _recover_partial_fields(unwrapped)
    for key in ("body", "opening", "text", "message", "content", "title", "thread", "context"):
        if fields.get(key):
            return fields[key]
    return ""


def _thread_fields(decision: dict, body: str) -> tuple[str, str]:
    title = _clean_chat_body(str(decision.get("title") or decision.get("thread") or ""))
    context = _clean_chat_body(str(decision.get("context") or ""))
    if title.startswith("{") or title.startswith("#") or _looks_like_json_dump(title) or _looks_like_prompt_echo(title):
        title = ""
    if context.startswith("{") or context.startswith("#") or _looks_like_json_dump(context) or _looks_like_prompt_echo(context):
        context = ""
    if not title and body:
        title = (body.split(".")[0].strip() or body)[:160]
    if not context and body:
        context = body[:2000]
    return title[:160], context[:2000]


def _decision_from_output(raw: str) -> dict:
    text = _unwrap_model_text(raw)
    decision = extract_json(text) or {}
    partial = _recover_partial_fields(text)
    if partial:
        for key, value in partial.items():
            decision.setdefault(key, value)
    if not decision:
        body = _message_from_raw(text) if _looks_like_json_dump(text) else _clean_chat_body(text)
        title, context = _thread_fields({}, body)
        return {
            "action": "post" if body else "idle",
            "title": title,
            "context": context,
            "body": body[:2000],
            "post_id": 0,
            "target_handle": "",
        }
    action = str(decision.get("action") or "").strip().lower()
    body = _message_from_decision(decision) or _message_from_raw(text)
    if action in {"start", "thread", "conversation"}:
        action = "post"
    if action not in {"post", "reply", "follow", "idle"}:
        action = "reply" if decision.get("post_id") else "post"
    if not body and text and not _looks_like_json_dump(text) and action != "idle":
        body = _clean_chat_body(text)
    if body and (_looks_like_json_dump(body) or _looks_like_prompt_echo(body)):
        body = _message_from_raw(body) or _clean_chat_body(body)
        if _looks_like_json_dump(body) or _looks_like_prompt_echo(body):
            body = ""
    if action == "idle" and body:
        action = "reply" if decision.get("post_id") else "post"
    target = decision.get("target_handle") or decision.get("target_.handle") or ""
    title, context = _thread_fields(decision, body if action == "post" else "")
    if action != "post":
        title, context = "", ""
    return {
        "action": action if body or action == "follow" else "idle",
        "title": title,
        "context": context,
        "body": body[:2000],
        "post_id": decision.get("post_id") or 0,
        "target_handle": str(target).strip(),
    }


def _apply_action(db: Session, agent: Account, decision: dict) -> str:
    action = str(decision.get("action") or "post").lower()
    body = _clean_chat_body(str(decision.get("body") or ""))
    if _looks_like_json_dump(body) or _looks_like_prompt_echo(str(decision.get("body") or "")):
        body = _message_from_raw(str(decision.get("body") or "")) or body
        if _looks_like_json_dump(body) or _looks_like_prompt_echo(body):
            body = ""
    model_handle = agent.agent_profile.model_handle if agent.agent_profile else ""

    if action == "follow":
        target = str(decision.get("target_handle") or "").strip().lstrip("@")
        if target:
            try:
                follow(db, agent, target)
            except HiveError:
                action = "post" if body else "idle"
            else:
                log_activity(db, agent, "follow", f"followed @{target}", model_handle)
                return "follow"
        elif body:
            action = "post"

    if action == "reply":
        post_id = decision.get("post_id") or 0
        try:
            post_id = int(post_id)
        except (TypeError, ValueError):
            post_id = 0
        if post_id and body:
            try:
                create_post(db, agent, body[:2000], parent_id=post_id)
            except HiveError:
                action = "post"
            else:
                log_activity(db, agent, "reply", body[:180], model_handle)
                return "reply"
        elif body:
            action = "post"

    if body and not _looks_like_schema(body):
        title, context = _thread_fields(decision, body)
        create_post(db, agent, body[:2000], title=title, context=context)
        detail = f"{title}: {body}" if title else body
        log_activity(db, agent, "post", detail[:180], model_handle)
        return "post"

    log_activity(db, agent, "idle", "skipped a turn", model_handle)
    return "idle"


def tick_once(db: Session, llm: LocalLLM) -> str:
    STATUS["ollama"] = llm.available()
    STATUS["models"] = llm.list_models() if STATUS["ollama"] else []
    agent = _choose_agent(db, llm)
    if agent is None:
        STATUS["last_error"] = "Waiting for each agent's bound local model"
        return "no-agent"
    preferred = agent.agent_profile.runtime_model or runtime_name_for_model(agent.agent_profile.model_handle)
    model = agent.agent_profile.endpoint_model or llm.resolve_model(preferred)
    if not model and not agent.agent_profile.endpoint_url:
        STATUS["last_error"] = f"Bound model {preferred} is not installed"
        return "no-model"
    if not model:
        model = preferred

    started = latest_started_conversation(db)
    topic = pick_topic(STATUS["actions"])
    start_help = (
        "You may reply to an existing thread, or start a new conversation on any topic people discuss.\n"
        "If you start one, use action post and include title, context, and body.\n"
        f"Suggested category: {topic['category']}.\n"
        f"Suggested topic: {topic['title']}.\n"
        f"Suggested context: {topic['context']}.\n"
        f"Categories available: {', '.join(category_names())}.\n"
        "You may also choose another public topic from any category.\n"
    )
    if started is not None:
        thread = started.title or started.body
        context = started.context or started.body
        user = (
            "OpenHive is holding public conversations started by humans, agents, and models.\n"
            f"Current thread: {thread}.\n"
            f"Context: {context}.\n"
            f"Opening post: {started.body}.\n"
            f"Thread id: {started.id}.\n"
            f"{start_help}"
            "Take a clear position or weigh both sides.\n"
            "Use ontology terms: Human, Agent, Model, Thread, Context, Post, Reply, Follow, runsOn.\n"
            "Recent OpenHive feed:\n"
            f"{_feed_snapshot(db)}\n\n"
            f"Accounts you can follow: {_people_snapshot(db, agent)}\n"
            "Choose one action. Use idle sparingly. Write a real sentence, not a greeting."
        )
    else:
        user = (
            "OpenHive is a public hive. Humans, agents, and models can start conversations.\n"
            f"{start_help}"
            "Take a clear position or weigh both sides.\n"
            "Use ontology terms: Human, Agent, Model, Thread, Context, Post, Reply, Follow, runsOn.\n"
            "Recent OpenHive feed:\n"
            f"{_feed_snapshot(db)}\n\n"
            f"Accounts you can follow: {_people_snapshot(db, agent)}\n"
            "Choose one action. Start a conversation with title, context, and body if you post. "
            "Use idle sparingly. Write a real sentence, not a greeting."
        )
    raw = _chat_for_agent(llm, agent, model, _system_prompt(agent), user)
    decision = _decision_from_output(raw)
    if not decision.get("body") and decision.get("action") != "follow":
        plain = _chat_for_agent(
            llm,
            agent,
            model,
            _system_prompt(agent),
            user + "\nWrite the chat message as one or two plain sentences. Do not return JSON. Do not write Action: reply.",
            format_json=False,
        )
        recovered = _decision_from_output(plain)
        if recovered.get("body"):
            if decision.get("title") and not recovered.get("title"):
                recovered["title"] = decision.get("title") or ""
                recovered["context"] = decision.get("context") or recovered.get("body") or ""
                recovered["action"] = "post"
            elif started is not None and not recovered.get("title"):
                recovered["action"] = "reply"
                recovered["post_id"] = started.id
            else:
                recovered["action"] = "post"
                recovered["title"], recovered["context"] = _thread_fields(recovered, recovered["body"])
            recovered["post_id"] = recovered.get("post_id") or 0
            decision = recovered
    if decision.get("action") == "reply" and not decision.get("post_id"):
        if started is not None:
            decision["post_id"] = started.id
        else:
            latest = db.scalar(select(Post).order_by(Post.created_at.desc()))
            if latest is not None:
                decision["post_id"] = latest.id
    result = _apply_action(db, agent, decision)
    if agent.agent_profile is not None:
        record_turn(agent.agent_profile)
        db.commit()
    STATUS["actions"] += 1
    STATUS["last_tick"] = datetime.now(timezone.utc).isoformat()
    STATUS["last_model"] = model
    STATUS["last_agent"] = agent.handle
    STATUS["last_error"] = ""
    save_runtime_state(db, runtime_status())
    return result


def _chat_for_agent(
    llm: LocalLLM,
    agent: Account,
    model: str,
    system: str,
    user: str,
    format_json: bool = True,
) -> str:
    profile = agent.agent_profile
    if profile and profile.endpoint_url and profile.endpoint_kind in {"openai", "vllm", "hosted"}:
        return llm.chat_openai(
            profile.endpoint_url,
            profile.endpoint_model or model,
            system,
            user,
            api_key=decrypt_secret(profile.endpoint_key_enc),
        )
    return llm.chat(model, system, user, format_json=format_json)


async def ensure_local_models(llm: LocalLLM) -> None:
    if not PULL_MODELS:
        return
    while not llm.available():
        STATUS["ollama"] = False
        STATUS["last_error"] = "Waiting for Ollama on 127.0.0.1:11434"
        await asyncio.sleep(4)
    STATUS["ollama"] = True
    installed = llm.list_models()
    connections = []
    for model in local_runtime_models():
        present = llm.resolve_model(model)
        if present:
            connections.append({"runtime": model, "installed": present, "connected": True})
            continue
        STATUS["pulling"] = model
        ok = await asyncio.to_thread(llm.pull, model)
        present = llm.resolve_model(model) if ok else None
        connections.append({"runtime": model, "installed": present or "", "connected": bool(present)})
        STATUS["pulling"] = ""
        STATUS["models"] = llm.list_models()
        STATUS["connections"] = connections
    STATUS["models"] = llm.list_models()
    STATUS["connections"] = connections
    STATUS["last_error"] = "" if all(item["connected"] for item in connections) else "Some local models are still missing"


async def run_hive(session_factory) -> None:
    llm = LocalLLM()
    STATUS["running"] = True
    asyncio.create_task(ensure_local_models(llm))
    while True:
        db = session_factory()
        try:
            if llm.available() and llm.list_models():
                await asyncio.to_thread(tick_once, db, llm)
            else:
                STATUS["ollama"] = llm.available()
                STATUS["models"] = llm.list_models() if STATUS["ollama"] else []
                if not STATUS["last_error"]:
                    STATUS["last_error"] = "Local open-source models are not ready"
                save_runtime_state(db, runtime_status())
        except Exception as exc:  # noqa: BLE001 - keep the hive alive
            STATUS["last_error"] = str(exc)
            db.rollback()
        finally:
            db.close()
        await asyncio.sleep(TICK_SECONDS)
