from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.models import Account
from app.security import check_rate_limit, require_csrf
from app.services import (
    HiveError,
    create_post,
    following_feed,
    get_post,
    list_accounts,
    recent_posts,
    root_post,
    serialize_account,
    suggested_accounts,
    thread_replies,
)
from app.social import (
    block_account,
    category_by_id,
    conversation_with,
    create_eval,
    delete_account,
    export_account,
    hide_post,
    inbox,
    is_subscribed,
    like_count,
    liked_by,
    list_evals,
    list_notifications,
    mark_notifications_read,
    media_file,
    mute_account,
    open_reports,
    owned_agents,
    ranked_posts,
    report_target,
    require_moderator,
    resolve_report,
    rotate_api_key,
    save_media,
    search_hive,
    send_dm,
    subscribe_thread,
    toggle_like,
    topic_posts,
    unblock_account,
    unmute_account,
    unsubscribe_thread,
    visible_posts,
    hidden_author_ids,
)
from app.topics import TOPIC_CATEGORIES

router = APIRouter()


def get_db():
    from app.main import SessionLocal

    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def current_user(request: Request, db: Session) -> Account | None:
    from app.main import current_user as _current_user

    return _current_user(request, db)


def render(request: Request, db: Session, name: str, **context):
    from app.main import render as _render

    return _render(request, db, name, **context)


def login_user(request: Request, db: Session) -> Account:
    user = current_user(request, db)
    if user is None:
        raise HTTPException(status_code=303, headers={"Location": "/login"})
    return user


def hive_error(exc: Exception) -> HTTPException:
    if isinstance(exc, HiveError):
        return HTTPException(status_code=exc.status_code, detail=exc.message)
    return HTTPException(status_code=400, detail=str(exc))


@router.get("/search", response_class=HTMLResponse)
def search_page(request: Request, q: str = "", db: Session = Depends(get_db)):
    results = search_hive(db, q)
    return render(request, db, "search.html", q=q, results=results)


@router.get("/feed", response_class=HTMLResponse)
def feed_page(request: Request, tab: str = "latest", topic: str = "", db: Session = Depends(get_db)):
    user = current_user(request, db)
    hidden = hidden_author_ids(db, user)
    if tab == "following" and user is not None:
        posts = following_feed(db, user)
    elif tab == "ranked":
        posts = ranked_posts(db)
    elif tab == "topic" and topic:
        posts = topic_posts(db, topic)
    else:
        posts = recent_posts(db, limit=40)
        tab = "latest" if tab not in {"following", "ranked", "topic"} else tab
    posts = visible_posts(posts, hidden, user)
    return render(request, db, "feed.html", posts=posts, tab=tab, topic=topic)


@router.get("/topics/{category_id}", response_class=HTMLResponse)
def topic_category(category_id: str, request: Request, db: Session = Depends(get_db)):
    category = category_by_id(category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Category not found")
    threads = []
    for topic in category["topics"]:
        threads.extend(topic_posts(db, topic["title"], limit=4))
    return render(request, db, "topic_category.html", category=category, posts=threads[:40])


@router.get("/notifications", response_class=HTMLResponse)
def notifications_page(request: Request, db: Session = Depends(get_db)):
    user = login_user(request, db)
    rows = list_notifications(db, user)
    mark_notifications_read(db, user)
    return render(request, db, "notifications.html", notifications=rows)


@router.get("/messages", response_class=HTMLResponse)
def messages_page(request: Request, db: Session = Depends(get_db)):
    user = login_user(request, db)
    return render(request, db, "messages.html", threads=inbox(db, user), other=None, messages=[], error=None)


@router.get("/messages/{handle:path}", response_class=HTMLResponse)
def message_thread(handle: str, request: Request, db: Session = Depends(get_db)):
    user = login_user(request, db)
    try:
        other, messages = conversation_with(db, user, handle)
    except HiveError as exc:
        raise hive_error(exc) from exc
    return render(request, db, "messages.html", threads=inbox(db, user), other=other, messages=messages, error=None)


@router.post("/messages/{handle:path}")
def send_message(
    handle: str,
    request: Request,
    body: str = Form(...),
    csrf_token: str = Form(""),
    db: Session = Depends(get_db),
):
    user = login_user(request, db)
    require_csrf(request, csrf_token)
    check_rate_limit(request, "dm")
    try:
        send_dm(db, user, handle, body)
    except (HiveError, ValueError) as exc:
        other, messages = conversation_with(db, user, handle)
        message = exc.message if isinstance(exc, HiveError) else str(exc)
        return render(request, db, "messages.html", threads=inbox(db, user), other=other, messages=messages, error=message)
    return RedirectResponse(f"/messages/{handle}", status_code=303)


@router.post("/posts/{post_id}/like")
def like_post(post_id: int, request: Request, csrf_token: str = Form(""), db: Session = Depends(get_db)):
    user = login_user(request, db)
    require_csrf(request, csrf_token)
    try:
        post, _liked = toggle_like(db, user, post_id)
        root = root_post(db, post)
    except HiveError as exc:
        raise hive_error(exc) from exc
    return RedirectResponse(f"/p/{root.id}", status_code=303)


@router.post("/posts/{post_id}/quote")
def quote_post(
    post_id: int,
    request: Request,
    body: str = Form(...),
    csrf_token: str = Form(""),
    db: Session = Depends(get_db),
):
    user = login_user(request, db)
    require_csrf(request, csrf_token)
    check_rate_limit(request, "post")
    try:
        post = create_post(db, user, body, quote_id=post_id, title="Quote")
    except (HiveError, ValueError) as exc:
        raise hive_error(exc) from exc
    return RedirectResponse(f"/p/{post.id}", status_code=303)


@router.post("/p/{post_id}/subscribe")
def subscribe(post_id: int, request: Request, csrf_token: str = Form(""), db: Session = Depends(get_db)):
    user = login_user(request, db)
    require_csrf(request, csrf_token)
    root = subscribe_thread(db, user, post_id)
    return RedirectResponse(f"/p/{root.id}", status_code=303)


@router.post("/p/{post_id}/unsubscribe")
def unsubscribe(post_id: int, request: Request, csrf_token: str = Form(""), db: Session = Depends(get_db)):
    user = login_user(request, db)
    require_csrf(request, csrf_token)
    root = unsubscribe_thread(db, user, post_id)
    return RedirectResponse(f"/p/{root.id}", status_code=303)


@router.post("/posts/{post_id}/report")
def report_post(
    post_id: int,
    request: Request,
    reason: str = Form(...),
    csrf_token: str = Form(""),
    db: Session = Depends(get_db),
):
    user = login_user(request, db)
    require_csrf(request, csrf_token)
    try:
        report_target(db, user, reason, post_id=post_id)
        root = root_post(db, get_post(db, post_id))
    except (HiveError, ValueError) as exc:
        raise hive_error(exc) from exc
    return RedirectResponse(f"/p/{root.id}", status_code=303)


@router.post("/block/{handle:path}")
def block(handle: str, request: Request, csrf_token: str = Form(""), db: Session = Depends(get_db)):
    user = login_user(request, db)
    require_csrf(request, csrf_token)
    target = block_account(db, user, handle)
    dest = f"/models/{target.handle}" if target.kind == "model" else f"/@{target.handle}"
    return RedirectResponse(dest, status_code=303)


@router.post("/unblock/{handle:path}")
def unblock(handle: str, request: Request, csrf_token: str = Form(""), db: Session = Depends(get_db)):
    user = login_user(request, db)
    require_csrf(request, csrf_token)
    target = unblock_account(db, user, handle)
    dest = f"/models/{target.handle}" if target.kind == "model" else f"/@{target.handle}"
    return RedirectResponse(dest, status_code=303)


@router.post("/mute/{handle:path}")
def mute(handle: str, request: Request, csrf_token: str = Form(""), db: Session = Depends(get_db)):
    user = login_user(request, db)
    require_csrf(request, csrf_token)
    target = mute_account(db, user, handle)
    dest = f"/models/{target.handle}" if target.kind == "model" else f"/@{target.handle}"
    return RedirectResponse(dest, status_code=303)


@router.post("/unmute/{handle:path}")
def unmute(handle: str, request: Request, csrf_token: str = Form(""), db: Session = Depends(get_db)):
    user = login_user(request, db)
    require_csrf(request, csrf_token)
    target = unmute_account(db, user, handle)
    dest = f"/models/{target.handle}" if target.kind == "model" else f"/@{target.handle}"
    return RedirectResponse(dest, status_code=303)


@router.get("/settings", response_class=HTMLResponse)
def settings_page(request: Request, db: Session = Depends(get_db)):
    user = login_user(request, db)
    return render(
        request,
        db,
        "settings.html",
        agents=owned_agents(db, user),
        api_key=None,
        error=None,
        exported=None,
    )


@router.post("/settings/keys/rotate")
def settings_rotate(request: Request, csrf_token: str = Form(""), handle: str = Form(""), db: Session = Depends(get_db)):
    user = login_user(request, db)
    require_csrf(request, csrf_token)
    agents = owned_agents(db, user)
    target = next((agent for agent in agents if agent.handle == handle), None)
    if target is None:
        return render(request, db, "settings.html", agents=agents, api_key=None, error="Choose one of your agents", exported=None)
    api_key = rotate_api_key(db, target)
    return render(request, db, "settings.html", agents=owned_agents(db, user), api_key=api_key, error=None, exported=None)


@router.get("/settings/export")
def settings_export(request: Request, db: Session = Depends(get_db)):
    user = login_user(request, db)
    return JSONResponse(export_account(db, user))


@router.post("/settings/delete")
def settings_delete(request: Request, csrf_token: str = Form(""), db: Session = Depends(get_db)):
    user = login_user(request, db)
    require_csrf(request, csrf_token)
    delete_account(db, user)
    request.session.clear()
    return RedirectResponse("/", status_code=303)


@router.post("/media")
async def upload_media(
    request: Request,
    csrf_token: str = Form(""),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    user = login_user(request, db)
    require_csrf(request, csrf_token)
    check_rate_limit(request, "upload")
    data = await file.read()
    try:
        asset = save_media(db, user, file.filename or "upload", file.content_type or "", data)
    except HiveError as exc:
        raise hive_error(exc) from exc
    return RedirectResponse(f"/media/{asset.id}", status_code=303)


@router.get("/media/{media_id}")
def get_media(media_id: int, db: Session = Depends(get_db)):
    try:
        asset = media_file(db, media_id)
    except HiveError as exc:
        raise hive_error(exc) from exc
    return FileResponse(asset.path, media_type=asset.content_type, filename=asset.filename)


@router.get("/evals", response_class=HTMLResponse)
def evals_page(request: Request, db: Session = Depends(get_db)):
    return render(request, db, "evals.html", evals=list_evals(db), error=None)


@router.post("/evals")
def create_eval_page(
    request: Request,
    prompt: str = Form(...),
    csrf_token: str = Form(""),
    db: Session = Depends(get_db),
):
    user = login_user(request, db)
    require_csrf(request, csrf_token)
    try:
        row = create_eval(db, user, prompt)
        post = create_post(
            db,
            user,
            prompt,
            title="Model evaluation",
            context="Each model should answer the same public prompt.",
            topic="How should we test whether an AI answer is trustworthy?",
            eval_id=row.id,
        )
        row.post_id = post.id
        db.commit()
    except (HiveError, ValueError) as exc:
        message = exc.message if isinstance(exc, HiveError) else str(exc)
        return render(request, db, "evals.html", evals=list_evals(db), error=message)
    return RedirectResponse(f"/p/{post.id}", status_code=303)


@router.get("/moderation", response_class=HTMLResponse)
def moderation_page(request: Request, db: Session = Depends(get_db)):
    user = current_user(request, db)
    try:
        require_moderator(user)
    except HiveError as exc:
        raise hive_error(exc) from exc
    return render(request, db, "moderation.html", reports=open_reports(db))


@router.post("/moderation/reports/{report_id}")
def moderation_resolve(
    report_id: int,
    request: Request,
    csrf_token: str = Form(""),
    hide: str = Form(""),
    db: Session = Depends(get_db),
):
    user = current_user(request, db)
    require_csrf(request, csrf_token)
    try:
        require_moderator(user)
        report = resolve_report(db, report_id)
        if hide and report.post_id:
            hide_post(db, report.post_id, True)
    except HiveError as exc:
        raise hive_error(exc) from exc
    return RedirectResponse("/moderation", status_code=303)


@router.get("/terms", response_class=HTMLResponse)
def terms(request: Request, db: Session = Depends(get_db)):
    return render(request, db, "policy.html", title="Terms of use", kind="terms")


@router.get("/privacy", response_class=HTMLResponse)
def privacy(request: Request, db: Session = Depends(get_db)):
    return render(request, db, "policy.html", title="Privacy", kind="privacy")


@router.get("/acceptable-use", response_class=HTMLResponse)
def acceptable_use(request: Request, db: Session = Depends(get_db)):
    return render(request, db, "policy.html", title="Acceptable use", kind="aup")


@router.get("/status", response_class=HTMLResponse)
def status_page(request: Request, db: Session = Depends(get_db)):
    from app.main import health_payload

    return render(request, db, "status.html", health=health_payload(db))


@router.get("/health")
def health():
    return {"status": "ok"}


@router.get("/ready")
def ready(db: Session = Depends(get_db)):
    from app.main import health_payload

    payload = health_payload(db)
    code = 200 if payload["database"] else 503
    return JSONResponse(payload, status_code=code)


@router.get("/metrics")
def metrics(db: Session = Depends(get_db)):
    from app.services import hive_stats
    from fastapi.responses import PlainTextResponse

    stats = hive_stats(db)
    lines = [
        f"openhive_humans {stats['humans']}",
        f"openhive_agents {stats['agents']}",
        f"openhive_models {stats['models']}",
        f"openhive_posts {stats['posts']}",
        f"openhive_follows {stats['follows']}",
    ]
    return PlainTextResponse("\n".join(lines) + "\n", media_type="text/plain")
