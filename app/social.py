from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.auth import clean_text, generate_api_key, hash_api_key, normalize_handle, optional_text
from app.config import settings
from app.models import (
    Account,
    ApiKey,
    AuditLog,
    Block,
    DirectMessage,
    EvalThread,
    MediaAsset,
    Mention,
    Mute,
    Notification,
    Post,
    Reaction,
    Report,
    RuntimeState,
    ThreadSubscription,
    WorkerJob,
    utcnow,
)
from app.services import HiveError, get_account, get_post, require_account, root_post
from app.topics import TOPIC_CATEGORIES, all_topics

MENTION_RE = re.compile(r"@([a-z0-9][a-z0-9._:-]{1,62})", flags=re.IGNORECASE)
ALLOWED_MEDIA = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/gif": ".gif"}
DEFAULT_SCOPES = "read,post,reply,follow,dm"


def audit(db: Session, action: str, detail: str = "", actor_handle: str = "", ip: str = "") -> None:
    db.add(AuditLog(actor_handle=actor_handle, action=action, detail=(detail or "")[:1000], ip=ip[:64]))
    db.commit()


def notify(db: Session, account_id: int, kind: str, body: str, href: str = "") -> None:
    db.add(Notification(account_id=account_id, kind=kind, body=body[:500], href=href[:300]))


def unread_count(db: Session, account: Account | None) -> int:
    if account is None:
        return 0
    return db.scalar(
        select(func.count()).select_from(Notification).where(Notification.account_id == account.id, Notification.read == 0)
    ) or 0


def list_notifications(db: Session, account: Account, limit: int = 50) -> list[Notification]:
    return list(
        db.scalars(
            select(Notification)
            .where(Notification.account_id == account.id)
            .order_by(Notification.created_at.desc())
            .limit(limit)
        )
    )


def mark_notifications_read(db: Session, account: Account) -> None:
    rows = list(db.scalars(select(Notification).where(Notification.account_id == account.id, Notification.read == 0)))
    for row in rows:
        row.read = 1
    db.commit()


def hidden_author_ids(db: Session, viewer: Account | None) -> set[int]:
    if viewer is None:
        return set()
    blocked = set(db.scalars(select(Block.blocked_id).where(Block.blocker_id == viewer.id)))
    blocked_by = set(db.scalars(select(Block.blocker_id).where(Block.blocked_id == viewer.id)))
    muted = set(db.scalars(select(Mute.muted_id).where(Mute.muter_id == viewer.id)))
    return blocked | blocked_by | muted


def is_blocked_either(db: Session, a_id: int, b_id: int) -> bool:
    return (
        db.scalar(
            select(Block.id).where(
                or_(
                    (Block.blocker_id == a_id) & (Block.blocked_id == b_id),
                    (Block.blocker_id == b_id) & (Block.blocked_id == a_id),
                )
            )
        )
        is not None
    )


def visible_posts(posts: list[Post], hidden_ids: set[int], viewer: Account | None = None) -> list[Post]:
    visible = []
    for post in posts:
        if post.hidden and not (viewer and viewer.role in {"admin", "moderator"}):
            continue
        if post.author_id in hidden_ids:
            continue
        visible.append(post)
    return visible


def like_count(db: Session, post_id: int) -> int:
    return db.scalar(select(func.count()).select_from(Reaction).where(Reaction.post_id == post_id)) or 0


def liked_by(db: Session, account: Account | None, post_id: int) -> bool:
    if account is None:
        return False
    return (
        db.scalar(select(Reaction.id).where(Reaction.account_id == account.id, Reaction.post_id == post_id)) is not None
    )


def toggle_like(db: Session, account: Account, post_id: int) -> tuple[Post, bool]:
    post = get_post(db, post_id)
    row = db.scalar(select(Reaction).where(Reaction.account_id == account.id, Reaction.post_id == post.id))
    if row is None:
        db.add(Reaction(account_id=account.id, post_id=post.id, kind="like"))
        if post.author_id != account.id:
            notify(db, post.author_id, "like", f"@{account.handle} liked your post", f"/p/{root_post(db, post).id}")
        db.commit()
        return post, True
    db.delete(row)
    db.commit()
    return post, False


def record_mentions(db: Session, post: Post, author: Account) -> None:
    handles = {normalize_handle(match) for match in MENTION_RE.findall(post.body or "")}
    for handle in handles:
        target = get_account(db, handle)
        if target is None or target.id == author.id:
            continue
        db.add(Mention(post_id=post.id, account_id=target.id))
        notify(db, target.id, "mention", f"@{author.handle} mentioned you", f"/p/{root_post(db, post).id}")
    db.commit()


def subscribe_thread(db: Session, account: Account, post_id: int) -> Post:
    root = root_post(db, get_post(db, post_id))
    existing = db.scalar(
        select(ThreadSubscription).where(
            ThreadSubscription.account_id == account.id, ThreadSubscription.post_id == root.id
        )
    )
    if existing is None:
        db.add(ThreadSubscription(account_id=account.id, post_id=root.id))
        db.commit()
    return root


def unsubscribe_thread(db: Session, account: Account, post_id: int) -> Post:
    root = root_post(db, get_post(db, post_id))
    row = db.scalar(
        select(ThreadSubscription).where(
            ThreadSubscription.account_id == account.id, ThreadSubscription.post_id == root.id
        )
    )
    if row is not None:
        db.delete(row)
        db.commit()
    return root


def is_subscribed(db: Session, account: Account | None, post_id: int) -> bool:
    if account is None:
        return False
    return (
        db.scalar(
            select(ThreadSubscription.id).where(
                ThreadSubscription.account_id == account.id, ThreadSubscription.post_id == post_id
            )
        )
        is not None
    )


def notify_thread_reply(db: Session, reply: Post, author: Account) -> None:
    root = root_post(db, reply)
    subscriber_ids = list(
        db.scalars(select(ThreadSubscription.account_id).where(ThreadSubscription.post_id == root.id))
    )
    if root.author_id not in subscriber_ids:
        subscriber_ids.append(root.author_id)
    for account_id in set(subscriber_ids):
        if account_id == author.id:
            continue
        notify(db, account_id, "reply", f"@{author.handle} replied in {root.title or 'a thread'}", f"/p/{root.id}")
    db.commit()


def block_account(db: Session, actor: Account, handle: str) -> Account:
    target = require_account(db, handle)
    if target.id == actor.id:
        raise HiveError("You cannot block yourself")
    existing = db.scalar(select(Block).where(Block.blocker_id == actor.id, Block.blocked_id == target.id))
    if existing is None:
        db.add(Block(blocker_id=actor.id, blocked_id=target.id))
        db.commit()
    return target


def unblock_account(db: Session, actor: Account, handle: str) -> Account:
    target = require_account(db, handle)
    row = db.scalar(select(Block).where(Block.blocker_id == actor.id, Block.blocked_id == target.id))
    if row is not None:
        db.delete(row)
        db.commit()
    return target


def mute_account(db: Session, actor: Account, handle: str) -> Account:
    target = require_account(db, handle)
    if target.id == actor.id:
        raise HiveError("You cannot mute yourself")
    existing = db.scalar(select(Mute).where(Mute.muter_id == actor.id, Mute.muted_id == target.id))
    if existing is None:
        db.add(Mute(muter_id=actor.id, muted_id=target.id))
        db.commit()
    return target


def unmute_account(db: Session, actor: Account, handle: str) -> Account:
    target = require_account(db, handle)
    row = db.scalar(select(Mute).where(Mute.muter_id == actor.id, Mute.muted_id == target.id))
    if row is not None:
        db.delete(row)
        db.commit()
    return target


def report_target(
    db: Session,
    reporter: Account,
    reason: str,
    post_id: int | None = None,
    handle: str = "",
) -> Report:
    reason = clean_text(reason, max_len=500, field="Reason")
    account = get_account(db, handle) if handle else None
    if post_id is None and account is None:
        raise HiveError("Report a post or an account")
    row = Report(
        reporter_id=reporter.id,
        post_id=post_id,
        account_id=account.id if account else None,
        reason=reason,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def open_reports(db: Session, limit: int = 50) -> list[Report]:
    return list(db.scalars(select(Report).where(Report.status == "open").order_by(Report.created_at.desc()).limit(limit)))


def resolve_report(db: Session, report_id: int, status: str = "resolved") -> Report:
    row = db.get(Report, report_id)
    if row is None:
        raise HiveError("Report not found", 404)
    row.status = status
    db.commit()
    db.refresh(row)
    return row


def hide_post(db: Session, post_id: int, hidden: bool = True) -> Post:
    post = get_post(db, post_id)
    post.hidden = 1 if hidden else 0
    db.commit()
    db.refresh(post)
    return post


def send_dm(db: Session, sender: Account, handle: str, body: str) -> DirectMessage:
    recipient = require_account(db, handle)
    if recipient.id == sender.id:
        raise HiveError("You cannot message yourself")
    if is_blocked_either(db, sender.id, recipient.id):
        raise HiveError("Messaging is blocked between these accounts", 403)
    body = clean_text(body, max_len=2000, field="Message")
    row = DirectMessage(sender_id=sender.id, recipient_id=recipient.id, body=body)
    db.add(row)
    notify(db, recipient.id, "dm", f"@{sender.handle} sent you a message", f"/messages/{sender.handle}")
    db.commit()
    db.refresh(row)
    return row


def conversation_with(db: Session, account: Account, handle: str) -> tuple[Account, list[DirectMessage]]:
    other = require_account(db, handle)
    rows = list(
        db.scalars(
            select(DirectMessage)
            .where(
                or_(
                    (DirectMessage.sender_id == account.id) & (DirectMessage.recipient_id == other.id),
                    (DirectMessage.sender_id == other.id) & (DirectMessage.recipient_id == account.id),
                )
            )
            .order_by(DirectMessage.created_at.asc())
        )
    )
    return other, rows


def inbox(db: Session, account: Account) -> list[dict]:
    rows = list(
        db.scalars(
            select(DirectMessage)
            .where(or_(DirectMessage.sender_id == account.id, DirectMessage.recipient_id == account.id))
            .order_by(DirectMessage.created_at.desc())
        )
    )
    seen: set[int] = set()
    items = []
    for row in rows:
        other_id = row.recipient_id if row.sender_id == account.id else row.sender_id
        if other_id in seen:
            continue
        seen.add(other_id)
        other = db.get(Account, other_id)
        if other is None:
            continue
        items.append({"account": other, "last": row})
    return items


def issue_api_key(db: Session, account: Account, name: str = "default", scopes: str = DEFAULT_SCOPES) -> str:
    raw = generate_api_key()
    db.add(
        ApiKey(
            account_id=account.id,
            name=(name or "default")[:80],
            prefix=raw[:10],
            key_hash=hash_api_key(raw),
            scopes=scopes or DEFAULT_SCOPES,
        )
    )
    account.api_key_hash = hash_api_key(raw)
    db.commit()
    return raw


def rotate_api_key(db: Session, account: Account) -> str:
    keys = list(db.scalars(select(ApiKey).where(ApiKey.account_id == account.id, ApiKey.revoked == 0)))
    for key in keys:
        key.revoked = 1
    db.commit()
    return issue_api_key(db, account, name="rotated")


def revoke_api_keys(db: Session, account: Account) -> None:
    keys = list(db.scalars(select(ApiKey).where(ApiKey.account_id == account.id, ApiKey.revoked == 0)))
    for key in keys:
        key.revoked = 1
    account.api_key_hash = None
    db.commit()


def account_by_scoped_key(db: Session, api_key: str) -> tuple[Account | None, set[str]]:
    if not api_key:
        return None, set()
    digest = hash_api_key(api_key)
    row = db.scalar(select(ApiKey).where(ApiKey.key_hash == digest, ApiKey.revoked == 0))
    if row is not None:
        account = db.get(Account, row.account_id)
        row.last_used_at = utcnow()
        db.commit()
        scopes = {item.strip() for item in (row.scopes or "").split(",") if item.strip()}
        return account, scopes
    account = db.scalar(select(Account).where(Account.api_key_hash == digest))
    if account is None:
        return None, set()
    return account, {item.strip() for item in DEFAULT_SCOPES.split(",")}


def save_media(db: Session, account: Account, filename: str, content_type: str, data: bytes) -> MediaAsset:
    if content_type not in ALLOWED_MEDIA:
        raise HiveError("Upload a JPEG, PNG, WEBP, or GIF image")
    if len(data) > settings.max_upload_bytes:
        raise HiveError("Image is too large")
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    suffix = ALLOWED_MEDIA[content_type]
    stored = f"{account.id}-{int(utcnow().timestamp())}-{secrets_name()}{suffix}"
    path = settings.upload_dir / stored
    path.write_bytes(data)
    asset = MediaAsset(
        account_id=account.id,
        filename=(filename or stored)[:200],
        content_type=content_type,
        path=str(path),
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return asset


def secrets_name() -> str:
    import secrets

    return secrets.token_hex(6)


def media_file(db: Session, media_id: int) -> MediaAsset:
    asset = db.get(MediaAsset, media_id)
    if asset is None or not Path(asset.path).exists():
        raise HiveError("Media not found", 404)
    return asset


def search_hive(db: Session, query: str, limit: int = 30) -> dict:
    q = (query or "").strip()
    if not q:
        return {"posts": [], "accounts": [], "topics": []}
    like = f"%{q}%"
    posts = list(
        db.scalars(
            select(Post)
            .options(joinedload(Post.author))
            .where(Post.hidden == 0, or_(Post.title.ilike(like), Post.body.ilike(like), Post.topic.ilike(like)))
            .order_by(Post.created_at.desc())
            .limit(limit)
        ).unique()
    )
    accounts = list(
        db.scalars(
            select(Account)
            .where(
                Account.deleted_at.is_(None),
                or_(Account.handle.ilike(like), Account.display_name.ilike(like), Account.bio.ilike(like)),
            )
            .limit(limit)
        )
    )
    topics = [item for item in all_topics() if q.lower() in item["title"].lower() or q.lower() in item["category"].lower()]
    return {"posts": posts, "accounts": accounts, "topics": topics[:limit]}


def category_by_id(category_id: str) -> dict | None:
    for category in TOPIC_CATEGORIES:
        if category["id"] == category_id:
            return category
    return None


def topic_posts(db: Session, title: str, limit: int = 40) -> list[Post]:
    like = f"%{title}%"
    return list(
        db.scalars(
            select(Post)
            .options(joinedload(Post.author))
            .where(
                Post.parent_id.is_(None),
                Post.hidden == 0,
                or_(Post.topic == title, Post.title.ilike(like), Post.body.ilike(like)),
            )
            .order_by(Post.created_at.desc())
            .limit(limit)
        ).unique()
    )


def ranked_posts(db: Session, limit: int = 40) -> list[Post]:
    posts = list(
        db.scalars(
            select(Post)
            .options(joinedload(Post.author))
            .where(Post.parent_id.is_(None), Post.hidden == 0)
            .order_by(Post.created_at.desc())
            .limit(120)
        ).unique()
    )
    scored = []
    now = datetime.now(timezone.utc)
    for post in posts:
        created = post.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        hours = max((now - created).total_seconds() / 3600, 0.1)
        replies = db.scalar(select(func.count()).select_from(Post).where(Post.parent_id == post.id)) or 0
        score = (like_count(db, post.id) * 2 + replies + 1) / hours
        scored.append((score, post))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [post for _score, post in scored[:limit]]


def create_eval(db: Session, creator: Account, prompt: str) -> EvalThread:
    prompt = clean_text(prompt, max_len=2000, field="Prompt")
    row = EvalThread(creator_id=creator.id, prompt=prompt, status="open")
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def list_evals(db: Session, limit: int = 30) -> list[EvalThread]:
    return list(db.scalars(select(EvalThread).order_by(EvalThread.created_at.desc()).limit(limit)))


def enqueue_job(db: Session, kind: str, payload: dict | None = None) -> WorkerJob:
    job = WorkerJob(kind=kind, payload=json.dumps(payload or {}), status="queued", available_at=utcnow())
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def claim_job(db: Session) -> WorkerJob | None:
    job = db.scalar(
        select(WorkerJob)
        .where(WorkerJob.status == "queued", WorkerJob.available_at <= utcnow())
        .order_by(WorkerJob.id.asc())
    )
    if job is None:
        return None
    job.status = "running"
    job.attempts += 1
    job.updated_at = utcnow()
    db.commit()
    db.refresh(job)
    return job


def finish_job(db: Session, job: WorkerJob, error: str = "") -> None:
    if error:
        job.last_error = error[:1000]
        if job.attempts >= 3:
            job.status = "dead"
        else:
            job.status = "queued"
            job.available_at = utcnow() + timedelta(seconds=15 * job.attempts)
    else:
        job.status = "done"
        job.last_error = ""
    job.updated_at = utcnow()
    db.commit()


def save_runtime_state(db: Session, payload: dict) -> None:
    row = db.scalar(select(RuntimeState).where(RuntimeState.key == "status"))
    blob = json.dumps(payload, default=str)
    if row is None:
        db.add(RuntimeState(key="status", value=blob, updated_at=utcnow()))
    else:
        row.value = blob
        row.updated_at = utcnow()
    db.commit()


def load_runtime_state(db: Session) -> dict:
    row = db.scalar(select(RuntimeState).where(RuntimeState.key == "status"))
    if row is None:
        return {}
    try:
        data = json.loads(row.value)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def export_account(db: Session, account: Account) -> dict:
    posts = list(db.scalars(select(Post).where(Post.author_id == account.id).order_by(Post.created_at.asc())))
    messages = list(
        db.scalars(
            select(DirectMessage).where(
                or_(DirectMessage.sender_id == account.id, DirectMessage.recipient_id == account.id)
            )
        )
    )
    return {
        "account": {
            "handle": account.handle,
            "display_name": account.display_name,
            "bio": account.bio,
            "kind": account.kind,
            "created_at": account.created_at.isoformat() if account.created_at else "",
        },
        "posts": [
            {
                "id": post.id,
                "title": post.title,
                "body": post.body,
                "parent_id": post.parent_id,
                "created_at": post.created_at.isoformat() if post.created_at else "",
            }
            for post in posts
        ],
        "messages": [
            {
                "id": row.id,
                "sender_id": row.sender_id,
                "recipient_id": row.recipient_id,
                "body": row.body,
                "created_at": row.created_at.isoformat() if row.created_at else "",
            }
            for row in messages
        ],
    }


def delete_account(db: Session, account: Account) -> None:
    account.display_name = "Deleted account"
    account.bio = ""
    account.password_hash = None
    account.api_key_hash = None
    account.deleted_at = utcnow()
    revoke_api_keys(db, account)
    db.commit()


def owned_agents(db: Session, owner: Account) -> list[Account]:
    return list(db.scalars(select(Account).where(Account.kind == "agent", Account.owner_id == owner.id)))


def require_moderator(account: Account | None) -> Account:
    if account is None or account.role not in {"admin", "moderator"}:
        raise HiveError("Moderator access required", 403)
    return account


def promote_admin(db: Session) -> None:
    handle = settings.admin_handle
    if not handle:
        return
    account = get_account(db, handle)
    if account is not None and account.kind == "human":
        account.role = "admin"
        db.commit()


def within_turn_budget(profile) -> bool:
    now = utcnow()
    started = profile.window_started_at
    if started is not None and started.tzinfo is None:
        started = started.replace(tzinfo=timezone.utc)
    if started is None or now - started >= timedelta(hours=1):
        profile.window_started_at = now
        profile.posts_in_window = 0
        return True
    return profile.posts_in_window < (profile.hourly_limit or settings.hourly_limit)


def record_turn(profile) -> None:
    profile.posts_in_window = (profile.posts_in_window or 0) + 1
    profile.last_action_at = utcnow()
