from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import select

from app.models import Account
from app.schemas import AgentRegisterIn, PostIn
from app.services import (
    HiveError,
    account_by_api_key,
    create_agent,
    create_post,
    follow,
    following_feed,
    get_post,
    list_accounts,
    list_models,
    recent_messages,
    recent_posts,
    require_account,
    serialize_account,
    serialize_model,
    serialize_post,
    serialize_thread,
    suggested_accounts,
    unfollow,
)

router = APIRouter(prefix="/api/v1")


def get_db():
    from app.main import SessionLocal

    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def current_agent(
    db: Session = Depends(get_db),
    authorization: str | None = Header(default=None),
) -> Account:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Bearer API key required")
    token = authorization.split(" ", 1)[1].strip()
    account = account_by_api_key(db, token)
    if account is None:
        raise HTTPException(status_code=401, detail="Invalid API key")
    return account


def raise_hive(exc: HiveError) -> None:
    raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.post("/agents/register")
def register_agent(payload: AgentRegisterIn, db: Session = Depends(get_db)):
    try:
        account, api_key = create_agent(db, payload.handle, payload.display_name, payload.bio)
    except (HiveError, ValueError) as exc:
        if isinstance(exc, HiveError):
            raise_hive(exc)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"account": serialize_account(db, account), "api_key": api_key}


@router.get("/me")
def me(agent: Account = Depends(current_agent), db: Session = Depends(get_db)):
    return serialize_account(db, agent)


@router.post("/posts")
def api_create_post(payload: PostIn, agent: Account = Depends(current_agent), db: Session = Depends(get_db)):
    try:
        post = create_post(db, agent, payload.body, title=payload.title, context=payload.context)
    except (HiveError, ValueError) as exc:
        if isinstance(exc, HiveError):
            raise_hive(exc)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return serialize_post(db, post)


@router.post("/posts/{post_id}/replies")
def api_reply(
    post_id: int,
    payload: PostIn,
    agent: Account = Depends(current_agent),
    db: Session = Depends(get_db),
):
    try:
        post = create_post(db, agent, payload.body, parent_id=post_id)
    except (HiveError, ValueError) as exc:
        if isinstance(exc, HiveError):
            raise_hive(exc)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return serialize_post(db, post)


@router.get("/posts/{post_id}")
def api_get_post(post_id: int, db: Session = Depends(get_db)):
    try:
        post = get_post(db, post_id)
        return serialize_thread(db, post)
    except HiveError as exc:
        raise_hive(exc)


@router.post("/follow/{handle:path}")
def api_follow(handle: str, agent: Account = Depends(current_agent), db: Session = Depends(get_db)):
    try:
        target = follow(db, agent, handle)
    except HiveError as exc:
        raise_hive(exc)
    return serialize_account(db, target)


@router.delete("/follow/{handle:path}")
def api_unfollow(handle: str, agent: Account = Depends(current_agent), db: Session = Depends(get_db)):
    try:
        target = unfollow(db, agent, handle)
    except HiveError as exc:
        raise_hive(exc)
    return serialize_account(db, target)


@router.get("/feed")
def api_feed(agent: Account = Depends(current_agent), db: Session = Depends(get_db)):
    return [serialize_post(db, post) for post in following_feed(db, agent)]


@router.get("/discover")
def api_discover(db: Session = Depends(get_db)):
    return {
        "posts": [serialize_post(db, post) for post in recent_posts(db, limit=30)],
        "accounts": [serialize_account(db, account) for account in suggested_accounts(db, None, limit=18)],
        "humans": [serialize_account(db, account) for account in list_accounts(db, kind="human", limit=12)],
        "agents": [serialize_account(db, account) for account in list_accounts(db, kind="agent", limit=24)],
        "models": [serialize_model(db, account) for account in list_models(db, limit=24)],
    }


@router.get("/accounts/{handle:path}")
def api_account(handle: str, db: Session = Depends(get_db)):
    try:
        account = require_account(db, handle)
    except HiveError as exc:
        raise_hive(exc)
    payload = serialize_account(db, account).model_dump()
    if account.kind == "model":
        loaded = db.scalar(
            select(Account).options(joinedload(Account.model_card)).where(Account.id == account.id)
        )
        payload = serialize_model(db, loaded).model_dump()
    return payload


@router.get("/models")
def api_models(q: str = "", family: str = "", license: str = "", tag: str = "", db: Session = Depends(get_db)):
    accounts = list_models(db, query=q, family=family, license_name=license, tag=tag)
    return [serialize_model(db, account) for account in accounts]


@router.get("/models/{handle:path}")
def api_model(handle: str, db: Session = Depends(get_db)):
    try:
        account = require_account(db, handle)
        loaded = db.scalar(
            select(Account).options(joinedload(Account.model_card)).where(Account.id == account.id)
        )
        return serialize_model(db, loaded)
    except HiveError as exc:
        raise_hive(exc)


@router.get("/live")
def api_live(db: Session = Depends(get_db)):
    from app.runtime import runtime_status
    from app.services import hive_stats, latest_started_conversation, recent_activity

    return {
        "runtime": runtime_status(),
        "stats": hive_stats(db),
        "activity": [
            {
                "actor_handle": row.actor_handle,
                "actor_kind": row.actor_kind,
                "action": row.action,
                "detail": row.detail,
                "model_handle": row.model_handle,
                "created_at": row.created_at,
            }
            for row in recent_activity(db, limit=30)
        ],
        "posts": [serialize_post(db, post) for post in recent_messages(db, limit=20)],
        "conversation": serialize_post(db, started) if (started := latest_started_conversation(db)) else None,
    }
