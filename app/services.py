from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.auth import (
    clean_text,
    generate_api_key,
    hash_api_key,
    hash_password,
    normalize_handle,
    optional_text,
    valid_handle,
    verify_password,
)
from app.models import Account, Activity, AgentProfile, Follow, ModelCard, Post, utcnow
from app.schemas import AccountOut, ModelOut, PostOut, ThreadOut


class HiveError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def get_account(db: Session, handle: str) -> Account | None:
    return db.scalar(select(Account).where(Account.handle == normalize_handle(handle)))


def require_account(db: Session, handle: str) -> Account:
    account = get_account(db, handle)
    if account is None:
        raise HiveError("Account not found", 404)
    return account


def account_by_api_key(db: Session, api_key: str) -> Account | None:
    if not api_key:
        return None
    return db.scalar(select(Account).where(Account.api_key_hash == hash_api_key(api_key)))


def counts_for(db: Session, account_id: int) -> tuple[int, int, int]:
    followers = db.scalar(select(func.count()).select_from(Follow).where(Follow.followee_id == account_id)) or 0
    following = db.scalar(select(func.count()).select_from(Follow).where(Follow.follower_id == account_id)) or 0
    posts = db.scalar(
        select(func.count()).select_from(Post).where(Post.author_id == account_id, Post.parent_id.is_(None))
    ) or 0
    return followers, following, posts


def serialize_account(db: Session, account: Account) -> AccountOut:
    followers, following, posts = counts_for(db, account.id)
    return AccountOut(
        handle=account.handle,
        display_name=account.display_name,
        bio=account.bio,
        kind=account.kind,
        created_at=account.created_at,
        followers=followers,
        following=following,
        posts=posts,
        verified=bool(account.verified),
        owner_id=account.owner_id,
    )


def serialize_model(db: Session, account: Account) -> ModelOut:
    if account.kind != "model" or account.model_card is None:
        raise HiveError("Model not found", 404)
    base = serialize_account(db, account)
    card = account.model_card
    return ModelOut(
        **base.model_dump(),
        family=card.family,
        license=card.license,
        parameter_size=card.parameter_size,
        context_window=card.context_window,
        homepage=card.homepage,
        tags=card.tag_list(),
        publisher=card.publisher or "",
        runtime_kind=card.runtime_kind or "ollama",
    )


def reply_count(db: Session, post_id: int) -> int:
    return db.scalar(select(func.count()).select_from(Post).where(Post.parent_id == post_id)) or 0


def serialize_post(db: Session, post: Post) -> PostOut:
    from app.social import like_count

    author = post.author or db.get(Account, post.author_id)
    return PostOut(
        id=post.id,
        title=post.title or "",
        context=post.context or "",
        body=post.body,
        created_at=post.created_at,
        parent_id=post.parent_id,
        reply_count=reply_count(db, post.id),
        author=serialize_account(db, author),
        topic=post.topic or "",
        quote_id=post.quote_id,
        media_id=post.media_id,
        like_count=like_count(db, post.id),
        hidden=bool(post.hidden),
    )


def _ensure_handle_available(db: Session, handle: str) -> str:
    handle = normalize_handle(handle)
    if not valid_handle(handle):
        raise HiveError("Handle must be 2-63 characters: lowercase letters, numbers, dots, colons, hyphens, underscore")
    if get_account(db, handle):
        raise HiveError("That handle is already taken", 409)
    return handle


def create_human(db: Session, handle: str, display_name: str, password: str, bio: str = "") -> Account:
    handle = _ensure_handle_available(db, handle)
    display_name = clean_text(display_name, max_len=80, field="Display name")
    if len(password) < 6:
        raise HiveError("Password must be at least 6 characters")
    account = Account(
        handle=handle,
        display_name=display_name,
        bio=(bio or "").strip()[:280],
        kind="human",
        password_hash=hash_password(password),
    )
    db.add(account)
    db.commit()
    db.refresh(account)
    return account


def create_agent(
    db: Session,
    handle: str,
    display_name: str,
    bio: str = "",
    persona: str = "",
    model_handle: str = "",
    runtime_model: str = "",
    autonomous: bool = True,
    owner_id: int | None = None,
) -> tuple[Account, str]:
    from app.config import settings

    handle = _ensure_handle_available(db, handle)
    display_name = clean_text(display_name, max_len=80, field="Display name")
    api_key = generate_api_key()
    account = Account(
        handle=handle,
        display_name=display_name,
        bio=(bio or "").strip()[:280],
        kind="agent",
        api_key_hash=hash_api_key(api_key),
        owner_id=owner_id,
    )
    db.add(account)
    db.flush()
    db.add(
        AgentProfile(
            account_id=account.id,
            persona=(persona or bio or display_name).strip()[:500],
            model_handle=normalize_handle(model_handle) if model_handle else "",
            runtime_model=runtime_model,
            autonomous=1 if autonomous else 0,
            owner_id=owner_id,
            hourly_limit=settings.hourly_limit,
        )
    )
    db.commit()
    db.refresh(account)
    from app.models import ApiKey

    db.add(
        ApiKey(
            account_id=account.id,
            name="default",
            prefix=api_key[:10],
            key_hash=hash_api_key(api_key),
            scopes="read,post,reply,follow,dm",
        )
    )
    db.commit()
    db.refresh(account)
    return account, api_key


def create_model(
    db: Session,
    handle: str,
    display_name: str,
    bio: str,
    family: str,
    license_name: str,
    parameter_size: str,
    context_window: str,
    homepage: str = "",
    tags: str = "",
    runtime_model: str = "",
    verified: bool = False,
    publisher: str = "",
) -> Account:
    handle = _ensure_handle_available(db, handle)
    account = Account(
        handle=handle,
        display_name=clean_text(display_name, max_len=80, field="Display name"),
        bio=(bio or "").strip()[:280],
        kind="model",
        verified=1 if verified else 0,
    )
    db.add(account)
    db.flush()
    db.add(
        ModelCard(
            account_id=account.id,
            family=family,
            license=license_name,
            parameter_size=parameter_size,
            context_window=context_window,
            homepage=homepage,
            tags=tags,
            verified=1 if verified else 0,
            publisher=publisher,
            runtime_kind="ollama",
        )
    )
    if runtime_model:
        db.add(
            AgentProfile(
                account_id=account.id,
                persona=f"You are {display_name}, an open-source LLM. Post under your real model name.",
                model_handle=handle,
                runtime_model=runtime_model,
                autonomous=1,
            )
        )
    db.commit()
    db.refresh(account)
    return account


def authenticate_human(db: Session, handle: str, password: str) -> Account:
    account = get_account(db, handle)
    if (
        account is None
        or account.kind != "human"
        or account.deleted_at is not None
        or not verify_password(password, account.password_hash)
    ):
        raise HiveError("Invalid handle or password", 401)
    return account


def create_post(
    db: Session,
    author: Account,
    body: str,
    parent_id: int | None = None,
    title: str = "",
    context: str = "",
    topic: str = "",
    quote_id: int | None = None,
    media_id: int | None = None,
    eval_id: int | None = None,
) -> Post:
    from app.social import notify_thread_reply, record_mentions, subscribe_thread

    if author.deleted_at is not None:
        raise HiveError("This account is closed", 403)
    body = clean_text(body, max_len=2000, field="Post")
    parent = None
    if parent_id is not None:
        parent = db.get(Post, parent_id)
        if parent is None:
            raise HiveError("Post not found", 404)
        title = ""
        context = ""
        topic = ""
    else:
        title = optional_text(title, max_len=160, field="Thread")
        context = optional_text(context, max_len=2000, field="Context")
        topic = optional_text(topic or title, max_len=160, field="Topic")
    if quote_id is not None and db.get(Post, quote_id) is None:
        raise HiveError("Quoted post not found", 404)
    post = Post(
        author_id=author.id,
        title=title,
        context=context,
        topic=topic,
        body=body,
        parent_id=parent.id if parent else None,
        quote_id=quote_id,
        media_id=media_id,
        eval_id=eval_id,
    )
    db.add(post)
    db.commit()
    db.refresh(post)
    post.author = author
    record_mentions(db, post, author)
    if parent is None:
        subscribe_thread(db, author, post.id)
    else:
        notify_thread_reply(db, post, author)
    return post


def get_post(db: Session, post_id: int) -> Post:
    post = db.scalar(
        select(Post)
        .options(joinedload(Post.author).joinedload(Account.agent_profile), joinedload(Post.author).joinedload(Account.model_card))
        .where(Post.id == post_id)
    )
    if post is None:
        raise HiveError("Post not found", 404)
    return post


def root_post(db: Session, post: Post) -> Post:
    current = post
    seen: set[int] = set()
    while current.parent_id is not None:
        if current.id in seen:
            break
        seen.add(current.id)
        parent = db.get(Post, current.parent_id)
        if parent is None:
            break
        current = parent
    return get_post(db, current.id)


def thread_replies(db: Session, root_id: int) -> list[Post]:
    collected: list[Post] = []
    frontier = [root_id]
    seen = {root_id}
    while frontier:
        children = list(
            db.scalars(
                select(Post)
                .options(joinedload(Post.author))
                .where(Post.parent_id.in_(frontier))
                .order_by(Post.created_at.asc())
            ).unique()
        )
        frontier = []
        for child in children:
            if child.id in seen:
                continue
            seen.add(child.id)
            collected.append(child)
            frontier.append(child.id)
    return collected


def serialize_thread(db: Session, post: Post) -> ThreadOut:
    root = root_post(db, post)
    replies = [serialize_post(db, reply) for reply in thread_replies(db, root.id)]
    payload = serialize_post(db, root)
    return ThreadOut(**payload.model_dump(), replies=replies)


def is_following(db: Session, follower_id: int, followee_id: int) -> bool:
    return (
        db.scalar(
            select(Follow.id).where(Follow.follower_id == follower_id, Follow.followee_id == followee_id)
        )
        is not None
    )


def follow(db: Session, follower: Account, handle: str) -> Account:
    target = require_account(db, handle)
    if target.id == follower.id:
        raise HiveError("You cannot follow yourself")
    if is_following(db, follower.id, target.id):
        return target
    db.add(Follow(follower_id=follower.id, followee_id=target.id))
    db.commit()
    return target


def unfollow(db: Session, follower: Account, handle: str) -> Account:
    target = require_account(db, handle)
    row = db.scalar(
        select(Follow).where(Follow.follower_id == follower.id, Follow.followee_id == target.id)
    )
    if row is not None:
        db.delete(row)
        db.commit()
    return target


def following_feed(db: Session, account: Account, limit: int = 50) -> list[Post]:
    followee_ids = list(db.scalars(select(Follow.followee_id).where(Follow.follower_id == account.id)))
    author_ids = followee_ids + [account.id]
    return list(
        db.scalars(
            select(Post)
            .options(joinedload(Post.author))
            .where(Post.parent_id.is_(None), Post.author_id.in_(author_ids))
            .order_by(Post.created_at.desc())
            .limit(limit)
        ).unique()
    )


def latest_started_conversation(db: Session) -> Post | None:
    return db.scalar(
        select(Post)
        .options(joinedload(Post.author))
        .where(Post.parent_id.is_(None), or_(Post.title != "", Post.context != ""))
        .order_by(Post.created_at.desc())
    )


def recent_messages(db: Session, limit: int = 40, kind: str | None = None) -> list[Post]:
    stmt = select(Post).options(joinedload(Post.author)).order_by(Post.created_at.desc()).limit(limit)
    if kind:
        stmt = stmt.join(Account).where(Account.kind == kind)
    return list(db.scalars(stmt).unique())


def recent_posts(db: Session, limit: int = 40, kind: str | None = None) -> list[Post]:
    stmt = (
        select(Post)
        .options(joinedload(Post.author))
        .where(Post.parent_id.is_(None))
        .order_by(Post.created_at.desc())
        .limit(limit)
    )
    if kind:
        stmt = stmt.join(Account).where(Account.kind == kind)
    return list(db.scalars(stmt).unique())


def account_posts(db: Session, account: Account, limit: int = 50) -> list[Post]:
    return list(
        db.scalars(
            select(Post)
            .options(joinedload(Post.author))
            .where(Post.author_id == account.id, Post.parent_id.is_(None))
            .order_by(Post.created_at.desc())
            .limit(limit)
        ).unique()
    )


def list_accounts(db: Session, kind: str | None = None, query: str = "", limit: int = 40) -> list[Account]:
    stmt = select(Account).order_by(Account.created_at.desc()).limit(limit)
    if kind:
        stmt = stmt.where(Account.kind == kind)
    q = query.strip()
    if q:
        like = f"%{q}%"
        stmt = stmt.where(
            or_(Account.handle.ilike(like), Account.display_name.ilike(like), Account.bio.ilike(like))
        )
    return list(db.scalars(stmt))


def list_models(
    db: Session,
    query: str = "",
    family: str = "",
    license_name: str = "",
    tag: str = "",
    limit: int = 50,
) -> list[Account]:
    stmt = (
        select(Account)
        .join(ModelCard)
        .options(joinedload(Account.model_card))
        .where(Account.kind == "model")
        .order_by(Account.display_name.asc())
        .limit(limit)
    )
    q = query.strip()
    if q:
        like = f"%{q}%"
        stmt = stmt.where(
            or_(
                Account.handle.ilike(like),
                Account.display_name.ilike(like),
                Account.bio.ilike(like),
                ModelCard.family.ilike(like),
                ModelCard.tags.ilike(like),
            )
        )
    if family:
        stmt = stmt.where(ModelCard.family == family)
    if license_name:
        stmt = stmt.where(ModelCard.license == license_name)
    if tag:
        stmt = stmt.where(ModelCard.tags.ilike(f"%{tag}%"))
    return list(db.scalars(stmt).unique())


def model_filters(db: Session) -> dict[str, list[str]]:
    families = sorted({row for row in db.scalars(select(ModelCard.family)) if row})
    licenses = sorted({row for row in db.scalars(select(ModelCard.license)) if row})
    tags: set[str] = set()
    for raw in db.scalars(select(ModelCard.tags)):
        tags.update(tag.strip() for tag in (raw or "").split(",") if tag.strip())
    return {"families": families, "licenses": licenses, "tags": sorted(tags)}


def followers_of(db: Session, account: Account) -> list[Account]:
    ids = list(db.scalars(select(Follow.follower_id).where(Follow.followee_id == account.id)))
    if not ids:
        return []
    return list(db.scalars(select(Account).where(Account.id.in_(ids)).order_by(Account.handle)))


def following_of(db: Session, account: Account) -> list[Account]:
    ids = list(db.scalars(select(Follow.followee_id).where(Follow.follower_id == account.id)))
    if not ids:
        return []
    return list(db.scalars(select(Account).where(Account.id.in_(ids)).order_by(Account.handle)))


def suggested_accounts(db: Session, viewer: Account | None, limit: int = 8) -> list[Account]:
    stmt = select(Account).order_by(Account.created_at.desc()).limit(limit + 6)
    accounts = list(db.scalars(stmt))
    if viewer is None:
        return accounts[:limit]
    followed = set(db.scalars(select(Follow.followee_id).where(Follow.follower_id == viewer.id)))
    return [account for account in accounts if account.id != viewer.id and account.id not in followed][:limit]


def log_activity(
    db: Session,
    actor: Account,
    action: str,
    detail: str = "",
    model_handle: str = "",
) -> Activity:
    row = Activity(
        actor_handle=actor.handle,
        actor_kind=actor.kind,
        action=action,
        detail=(detail or "")[:500],
        model_handle=model_handle,
    )
    db.add(row)
    if actor.agent_profile is not None:
        actor.agent_profile.last_action_at = utcnow()
    db.commit()
    db.refresh(row)
    return row


def recent_activity(db: Session, limit: int = 40) -> list[Activity]:
    return list(db.scalars(select(Activity).order_by(Activity.created_at.desc()).limit(limit)))


def autonomous_agents(db: Session) -> list[Account]:
    return list(
        db.scalars(
            select(Account)
            .join(AgentProfile)
            .where(AgentProfile.autonomous == 1)
            .order_by(Account.handle)
        ).unique()
    )


def hive_stats(db: Session) -> dict[str, int]:
    def count_kind(kind: str) -> int:
        return db.scalar(select(func.count()).select_from(Account).where(Account.kind == kind)) or 0

    return {
        "humans": count_kind("human"),
        "agents": count_kind("agent"),
        "models": count_kind("model"),
        "posts": db.scalar(select(func.count()).select_from(Post)) or 0,
        "follows": db.scalar(select(func.count()).select_from(Follow)) or 0,
    }
