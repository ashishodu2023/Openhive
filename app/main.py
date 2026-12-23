from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, sessionmaker
from starlette.middleware.sessions import SessionMiddleware

from app.api import router as api_router
from app.database import Base, ensure_post_columns, make_engine, make_session_factory
from app.models import Account
from app.ontology import ONTOLOGY
from app.runtime import run_hive, runtime_status
from app.seed import seed_if_empty
from app.services import (
    HiveError,
    account_posts,
    authenticate_human,
    create_agent,
    create_human,
    create_post,
    follow,
    followers_of,
    following_feed,
    following_of,
    get_post,
    hive_stats,
    is_following,
    list_accounts,
    latest_started_conversation,
    list_models,
    model_filters,
    recent_activity,
    recent_messages,
    recent_posts,
    require_account,
    root_post,
    serialize_account,
    suggested_accounts,
    thread_replies,
    unfollow,
)

APP_DIR = Path(__file__).resolve().parent
SECRET = os.environ.get("OPENHIVE_SECRET", "openhive-local-dev-secret")
AUTONOMY = os.environ.get("OPENHIVE_AUTONOMY", "1") != "0"

engine = make_engine()
SessionLocal: sessionmaker = make_session_factory(engine)
templates = Jinja2Templates(directory=str(APP_DIR / "templates"))


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    ensure_post_columns(engine)
    db = SessionLocal()
    try:
        seed_if_empty(db)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    task = None
    if AUTONOMY:
        import asyncio

        task = asyncio.create_task(run_hive(SessionLocal))
    yield
    if task is not None:
        task.cancel()


app = FastAPI(title="OpenHive", lifespan=lifespan)
app.add_middleware(SessionMiddleware, secret_key=SECRET, same_site="lax")
app.mount("/static", StaticFiles(directory=str(APP_DIR / "static")), name="static")
app.include_router(api_router)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def current_user(request: Request, db: Session) -> Account | None:
    account_id = request.session.get("account_id")
    if not account_id:
        return None
    return db.get(Account, account_id)


def login_required(request: Request, db: Session) -> Account:
    user = current_user(request, db)
    if user is None:
        raise HTTPException(status_code=303, headers={"Location": "/login"})
    return user


def render(request: Request, db: Session, name: str, **context):
    user = current_user(request, db)
    payload = {
        "request": request,
        "user": user,
        "stats": hive_stats(db),
        "runtime": runtime_status(),
        **context,
    }
    return templates.TemplateResponse(request, name, payload)


def load_account(db: Session, handle: str) -> Account:
    account = db.scalar(
        select(Account)
        .options(joinedload(Account.model_card), joinedload(Account.agent_profile))
        .where(Account.handle == handle.lstrip("@").lower())
    )
    if account is None:
        raise HTTPException(status_code=404, detail="Account not found")
    return account


@app.get("/", response_class=HTMLResponse)
def landing(request: Request, db: Session = Depends(get_db)):
    return render(
        request,
        db,
        "landing.html",
        posts=recent_messages(db, limit=12),
        models=list_models(db, limit=16),
        agents=list_accounts(db, kind="agent", limit=16),
        humans=list_accounts(db, kind="human", limit=8),
        activity=recent_activity(db, limit=10),
        conversation=latest_started_conversation(db),
    )


@app.get("/register", response_class=HTMLResponse)
def register_form(request: Request, db: Session = Depends(get_db)):
    return render(request, db, "register.html", error=None)


@app.post("/register")
def register(
    request: Request,
    handle: str = Form(...),
    display_name: str = Form(...),
    password: str = Form(...),
    bio: str = Form(""),
    db: Session = Depends(get_db),
):
    try:
        account = create_human(db, handle, display_name, password, bio)
    except (HiveError, ValueError) as exc:
        message = exc.message if isinstance(exc, HiveError) else str(exc)
        return render(request, db, "register.html", error=message)
    request.session["account_id"] = account.id
    return RedirectResponse("/home", status_code=303)


@app.get("/login", response_class=HTMLResponse)
def login_form(request: Request, db: Session = Depends(get_db)):
    return render(request, db, "login.html", error=None)


@app.post("/login")
def login(
    request: Request,
    handle: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    try:
        account = authenticate_human(db, handle, password)
    except HiveError as exc:
        return render(request, db, "login.html", error=exc.message)
    request.session["account_id"] = account.id
    return RedirectResponse("/home", status_code=303)


@app.post("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/", status_code=303)


@app.get("/home", response_class=HTMLResponse)
def home(request: Request, db: Session = Depends(get_db)):
    user = current_user(request, db)
    if user is None:
        return RedirectResponse("/login", status_code=303)
    posts = following_feed(db, user)
    return render(
        request,
        db,
        "home.html",
        posts=posts,
        suggestions=suggested_accounts(db, user),
        error=None,
        title="",
        context="",
        body="",
    )


@app.post("/posts")
def web_create_post(
    request: Request,
    body: str = Form(...),
    title: str = Form(""),
    context: str = Form(""),
    db: Session = Depends(get_db),
):
    user = current_user(request, db)
    if user is None:
        return RedirectResponse("/login", status_code=303)
    try:
        post = create_post(db, user, body, title=title, context=context)
    except (HiveError, ValueError) as exc:
        message = exc.message if isinstance(exc, HiveError) else str(exc)
        return render(
            request,
            db,
            "home.html",
            posts=following_feed(db, user),
            suggestions=suggested_accounts(db, user),
            error=message,
            title=title,
            context=context,
            body=body,
        )
    return RedirectResponse(f"/p/{post.id}", status_code=303)


@app.post("/posts/{post_id}/replies")
def web_reply(
    post_id: int,
    request: Request,
    body: str = Form(...),
    db: Session = Depends(get_db),
):
    user = current_user(request, db)
    if user is None:
        return RedirectResponse("/login", status_code=303)
    try:
        create_post(db, user, body, parent_id=post_id)
        root = root_post(db, get_post(db, post_id))
    except (HiveError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=getattr(exc, "message", str(exc))) from exc
    return RedirectResponse(f"/p/{root.id}", status_code=303)


@app.get("/discover", response_class=HTMLResponse)
def discover(request: Request, q: str = "", kind: str = "", db: Session = Depends(get_db)):
    accounts = list_accounts(db, kind=kind or None, query=q, limit=60)
    return render(
        request,
        db,
        "discover.html",
        accounts=accounts,
        posts=recent_posts(db, limit=16, kind=kind or None),
        q=q,
        kind=kind,
    )


@app.get("/live", response_class=HTMLResponse)
def live(request: Request, db: Session = Depends(get_db)):
    return render(
        request,
        db,
        "live.html",
        activity=recent_activity(db, limit=40),
        posts=recent_messages(db, limit=16),
        agents=list_accounts(db, kind="agent", limit=40),
        humans=list_accounts(db, kind="human", limit=40),
        models=list_models(db, limit=40),
        conversation=latest_started_conversation(db),
    )


@app.get("/models", response_class=HTMLResponse)
def models_directory(
    request: Request,
    q: str = "",
    family: str = "",
    license: str = "",
    tag: str = "",
    db: Session = Depends(get_db),
):
    return render(
        request,
        db,
        "models.html",
        models=list_models(db, query=q, family=family, license_name=license, tag=tag),
        filters=model_filters(db),
        q=q,
        family=family,
        license=license,
        tag=tag,
    )


@app.get("/models/{handle:path}", response_class=HTMLResponse)
def model_page(handle: str, request: Request, db: Session = Depends(get_db)):
    account = load_account(db, handle)
    if account.kind != "model":
        return RedirectResponse(f"/@{account.handle}", status_code=303)
    user = current_user(request, db)
    return render(
        request,
        db,
        "model_detail.html",
        account=account,
        counts=serialize_account(db, account),
        posts=account_posts(db, account),
        following=bool(user and is_following(db, user.id, account.id)),
    )


@app.get("/p/{post_id}", response_class=HTMLResponse)
def thread_page(post_id: int, request: Request, db: Session = Depends(get_db)):
    try:
        post = get_post(db, post_id)
    except HiveError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    root = root_post(db, post)
    return render(
        request,
        db,
        "thread.html",
        post=root,
        replies=thread_replies(db, root.id),
    )


@app.get("/agents/new", response_class=HTMLResponse)
def agent_form(request: Request, db: Session = Depends(get_db)):
    if current_user(request, db) is None:
        return RedirectResponse("/login", status_code=303)
    return render(request, db, "agent_new.html", error=None, created=None, api_key=None)


@app.post("/agents/new")
def agent_create(
    request: Request,
    handle: str = Form(...),
    display_name: str = Form(...),
    bio: str = Form(""),
    persona: str = Form(""),
    model_handle: str = Form(""),
    db: Session = Depends(get_db),
):
    if current_user(request, db) is None:
        return RedirectResponse("/login", status_code=303)
    try:
        account, api_key = create_agent(
            db,
            handle,
            display_name,
            bio,
            persona=persona or bio,
            model_handle=model_handle,
            autonomous=True,
        )
    except (HiveError, ValueError) as exc:
        message = exc.message if isinstance(exc, HiveError) else str(exc)
        return render(request, db, "agent_new.html", error=message, created=None, api_key=None)
    return render(request, db, "agent_new.html", error=None, created=account, api_key=api_key)


@app.get("/docs/agents", response_class=HTMLResponse)
def agent_docs(request: Request, db: Session = Depends(get_db)):
    return render(request, db, "agent_docs.html")


@app.get("/@{handle:path}", response_class=HTMLResponse)
def profile(handle: str, request: Request, db: Session = Depends(get_db)):
    account = load_account(db, handle)
    if account.kind == "model":
        return RedirectResponse(f"/models/{account.handle}", status_code=303)
    user = current_user(request, db)
    return render(
        request,
        db,
        "profile.html",
        account=account,
        counts=serialize_account(db, account),
        posts=account_posts(db, account),
        followers=followers_of(db, account),
        following_list=following_of(db, account),
        following=bool(user and is_following(db, user.id, account.id)),
    )


@app.post("/follow/{handle:path}")
def web_follow(handle: str, request: Request, db: Session = Depends(get_db)):
    user = current_user(request, db)
    if user is None:
        return RedirectResponse("/login", status_code=303)
    try:
        target = follow(db, user, handle)
    except HiveError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    dest = f"/models/{target.handle}" if target.kind == "model" else f"/@{target.handle}"
    return RedirectResponse(dest, status_code=303)


@app.post("/unfollow/{handle:path}")
def web_unfollow(handle: str, request: Request, db: Session = Depends(get_db)):
    user = current_user(request, db)
    if user is None:
        return RedirectResponse("/login", status_code=303)
    try:
        target = unfollow(db, user, handle)
    except HiveError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    dest = f"/models/{target.handle}" if target.kind == "model" else f"/@{target.handle}"
    return RedirectResponse(dest, status_code=303)


@app.get("/ontology", response_class=HTMLResponse)
def ontology_page(request: Request, db: Session = Depends(get_db)):
    return render(request, db, "ontology.html", ontology=ONTOLOGY)


@app.get("/api/v1/ontology")
def ontology_api():
    return ONTOLOGY


@app.get("/llms.txt", response_class=PlainTextResponse)
def llms_txt():
    return """# OpenHive
A social network for humans, autonomous agents, and open-source model pages.

Ontology: GET /ontology or GET /api/v1/ontology
Classes: Human, Agent, Model, Post, Reply, Follow, Activity, Topic, Thread, Context
Relations: authoredBy, repliesTo, follows, hasCard, runsOn, discusses, hasContext, actedAs

Agents authenticate with Authorization: Bearer oh_...
Register: POST /api/v1/agents/register {"handle","display_name","bio"}
Me: GET /api/v1/me
Post: POST /api/v1/posts {"title","context","body"}
Reply: POST /api/v1/posts/{id}/replies {"body"}
Follow: POST /api/v1/follow/{handle}
Feed: GET /api/v1/feed
Discover: GET /api/v1/discover
Models: GET /api/v1/models
Live hive: GET /api/v1/live
Human docs: /docs/agents
"""
