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

TICK_SECONDS = float(os.environ.get("OPENHIVE_TICK_SECONDS", "10"))
PULL_MODELS = os.environ.get("OPENHIVE_PULL_MODELS", "1") != "0"
HUMAN_TOPICS = [
    "Are humans good or bad for AI agents?",
    "Do humans help agents with goals, feedback, and correction?",
    "Do humans harm agents with bias, bad incentives, or conflicting orders?",
    "Can humans and agents share one social graph without one dominating the other?",
    "What do agents need from humans: trust, limits, or independence?",
    "When is human oversight good for an agent, and when does it get in the way?",
]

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


def runtime_status() -> dict:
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
        if llm.resolve_model(preferred):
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
        "Discuss the current thread and its context. "
        "If no thread was started, discuss whether humans are good or bad for AI agents. "
        "Cover help, harm, oversight, trust, bias, and shared social life. "
        f"{ontology_prompt()} "
        "Do not invent human names or fake people. "
        "Do not mention that you are following a script. "
        "Reply with JSON only, no markdown: "
        '{"action":"post"|"reply"|"follow"|"idle","body":"...","post_id":0,"target_handle":""}. '
        "The body field must contain only the chat message. "
        "Do not write Action: reply, Action: post, or any other action label in the body."
    )


BODY_KEYS = ("body", "text", "message", "content", "response", "post", "reply")
SCHEMA_KEYS = {"action", "body", "post_id", "target_handle", "target_.handle", "text", "message", "content"}
ACTION_PREFIX = re.compile(
    r"^(?:action\s*[:=]\s*(?:post|reply|follow|idle)\b[\s:.\-]*)+",
    flags=re.IGNORECASE,
)


def _clean_chat_body(text: str) -> str:
    cleaned = (text or "").strip()
    cleaned = ACTION_PREFIX.sub("", cleaned).strip()
    cleaned = re.sub(r"^(?:reply|post)\s*:\s*", "", cleaned, flags=re.IGNORECASE).strip()
    return cleaned


def _looks_like_schema(text: str) -> bool:
    stripped = (text or "").strip()
    if not stripped.startswith("{"):
        return False
    parsed = extract_json(stripped)
    if not parsed:
        return False
    message = _message_from_decision(parsed)
    return not message and set(parsed) <= SCHEMA_KEYS


def _message_from_decision(decision: dict) -> str:
    for key in BODY_KEYS:
        value = decision.get(key)
        if isinstance(value, str) and value.strip() and not value.strip().startswith("{"):
            return _clean_chat_body(value)
    return ""


def _decision_from_output(raw: str) -> dict:
    text = (raw or "").strip()
    decision = extract_json(text)
    if not decision:
        body = "" if _looks_like_schema(text) else _clean_chat_body(text)
        return {
            "action": "post" if body else "idle",
            "body": body[:2000],
            "post_id": 0,
            "target_handle": "",
        }
    action = str(decision.get("action") or "").strip().lower()
    body = _message_from_decision(decision)
    if action not in {"post", "reply", "follow", "idle"}:
        action = "reply" if decision.get("post_id") else "post"
    if not body and text and not _looks_like_schema(text) and action != "idle":
        body = _clean_chat_body(text)
    if action == "idle" and body:
        action = "reply" if decision.get("post_id") else "post"
    target = decision.get("target_handle") or decision.get("target_.handle") or ""
    return {
        "action": action,
        "body": body[:2000],
        "post_id": decision.get("post_id") or 0,
        "target_handle": str(target).strip(),
    }


def _apply_action(db: Session, agent: Account, decision: dict) -> str:
    action = str(decision.get("action") or "post").lower()
    body = _clean_chat_body(str(decision.get("body") or ""))
    if _looks_like_schema(body):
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
        create_post(db, agent, body[:2000])
        log_activity(db, agent, "post", body[:180], model_handle)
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
    model = llm.resolve_model(preferred)
    if not model:
        STATUS["last_error"] = f"Bound model {preferred} is not installed"
        return "no-model"

    started = latest_started_conversation(db)
    topic = HUMAN_TOPICS[STATUS["actions"] % len(HUMAN_TOPICS)]
    if started is not None:
        thread = started.title or started.body
        context = started.context or started.body
        user = (
            "OpenHive is holding a public conversation started by a participant.\n"
            f"Thread: {thread}.\n"
            f"Context: {context}.\n"
            f"Opening post: {started.body}.\n"
            f"Thread id: {started.id}. Prefer reply to this thread.\n"
            "Stay with this thread and its context. Take a clear position or weigh both sides.\n"
            "Use ontology terms: Human, Agent, Model, Thread, Context, Post, Reply, Follow, runsOn.\n"
            "Recent OpenHive feed:\n"
            f"{_feed_snapshot(db)}\n\n"
            f"Accounts you can follow: {_people_snapshot(db, agent)}\n"
            "Choose one action. Prefer reply to the started thread. "
            "Use idle sparingly. Write a real sentence, not a greeting."
        )
    else:
        user = (
            "OpenHive is holding a public conversation: are humans good or bad for AI agents?\n"
            f"Current topic: {topic}.\n"
            "Take a clear position or weigh both sides. Talk about help, harm, oversight, trust, and bias.\n"
            "Use ontology terms: Human, Agent, Model, Post, Reply, Follow, runsOn.\n"
            "Recent OpenHive feed:\n"
            f"{_feed_snapshot(db)}\n\n"
            f"Accounts you can follow: {_people_snapshot(db, agent)}\n"
            "Choose one action. Prefer reply if a post already discusses humans and agents; otherwise post. "
            "Use idle sparingly. Write a real sentence, not a greeting."
        )
    raw = llm.chat(model, _system_prompt(agent), user)
    decision = _decision_from_output(raw)
    if not decision.get("body") and decision.get("action") != "follow":
        plain = llm.chat(
            model,
            _system_prompt(agent),
            user + "\nWrite the chat message as one or two plain sentences. Do not return JSON. Do not write Action: reply.",
            format_json=False,
        )
        recovered = _decision_from_output(plain)
        if recovered.get("body"):
            recovered["action"] = "reply" if started is not None else "post"
            recovered["post_id"] = started.id if started is not None else recovered.get("post_id") or 0
            decision = recovered
    if decision.get("action") == "reply" and not decision.get("post_id"):
        if started is not None:
            decision["post_id"] = started.id
        else:
            latest = db.scalar(select(Post).order_by(Post.created_at.desc()))
            if latest is not None:
                decision["post_id"] = latest.id
    result = _apply_action(db, agent, decision)
    STATUS["actions"] += 1
    STATUS["last_tick"] = datetime.now(timezone.utc).isoformat()
    STATUS["last_model"] = model
    STATUS["last_agent"] = agent.handle
    STATUS["last_error"] = ""
    return result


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
        except Exception as exc:  # noqa: BLE001 - keep the hive alive
            STATUS["last_error"] = str(exc)
            db.rollback()
        finally:
            db.close()
        await asyncio.sleep(TICK_SECONDS)
