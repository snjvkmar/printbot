"""Review queue for the pilot: server-rendered pages behind HTTP basic auth.

Set ADMIN_USER and ADMIN_PASSWORD. If either is missing the admin pages are disabled (503)."""
from __future__ import annotations

import json
import os
import secrets

from fastapi import APIRouter, Depends, Form, HTTPException, Request as HttpRequest, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from jinja2 import Environment, FileSystemLoader, select_autoescape
from sqlalchemy import select

from app import gateway
from app.core.render import TEMPLATES_DIR
from app.db import repo
from app.db.models import PENDING_REVIEW, REJECTED, Request, User

REJECT_MESSAGE = "Beklager, jeg kunne ikke lage dette arket: {reason} Prøv gjerne å formulere ønsket på en annen måte."
_basic = HTTPBasic(auto_error=False)
_env = Environment(loader=FileSystemLoader(TEMPLATES_DIR / "admin"), autoescape=select_autoescape(["html"]))


def require_admin(credentials: HTTPBasicCredentials | None = Depends(_basic)) -> None:
    user, password = os.environ.get("ADMIN_USER"), os.environ.get("ADMIN_PASSWORD")
    if not user or not password:
        raise HTTPException(503, "admin is not configured")
    ok = credentials is not None and secrets.compare_digest(
        credentials.username.encode(), user.encode()
    ) & secrets.compare_digest(credentials.password.encode(), password.encode())
    if not ok:
        raise HTTPException(401, headers={"WWW-Authenticate": 'Basic realm="admin"'})


def _pending(session, request_id: str) -> Request:
    req = session.get(Request, request_id)
    if req is None:
        raise HTTPException(404)
    return req


def create_admin_router() -> APIRouter:
    router = APIRouter(prefix="/admin", dependencies=[Depends(require_admin)])

    @router.get("", response_class=HTMLResponse)
    def queue(deps: gateway.Deps = Depends(gateway.get_deps)):
        with deps.session_factory() as session:
            rows = session.scalars(
                select(Request).where(Request.status == PENDING_REVIEW).order_by(Request.created_at)
            ).all()
            items = [{"id": r.id, "created_at": r.created_at, "spec": json.loads(r.spec_json)} for r in rows]
        return _env.get_template("list.html").render(items=items)

    @router.get("/{request_id}", response_class=HTMLResponse)
    def review(request_id: str, deps: gateway.Deps = Depends(gateway.get_deps)):
        with deps.session_factory() as session:
            req = _pending(session, request_id)
            spec = json.dumps(json.loads(req.spec_json), indent=2, ensure_ascii=False)
            context = {"id": req.id, "status": req.status, "spec": spec}
        return _env.get_template("review.html").render(**context)

    @router.get("/{request_id}/pdf")
    def pdf(request_id: str, deps: gateway.Deps = Depends(gateway.get_deps)):
        with deps.session_factory() as session:
            _pending(session, request_id)
        return Response(deps.storage.load(request_id), media_type="application/pdf")

    @router.post("/{request_id}/approve")
    def approve(request_id: str, deps: gateway.Deps = Depends(gateway.get_deps)):
        with deps.session_factory() as session:
            req = _pending(session, request_id)
            if req.status != PENDING_REVIEW:
                raise HTTPException(409, "request is not waiting for review")
            channel = gateway.CHANNELS.get(session.get(User, req.user_id).channel)
        if channel is None:
            raise HTTPException(500, "channel not registered")
        gateway.deliver_request(request_id, channel, deps)
        return RedirectResponse("/admin", status_code=303)

    @router.post("/{request_id}/reject")
    def reject(request_id: str, reason: str = Form(min_length=1, max_length=300), deps: gateway.Deps = Depends(gateway.get_deps)):
        with deps.session_factory() as session:
            req = _pending(session, request_id)
            if req.status != PENDING_REVIEW:
                raise HTTPException(409, "request is not waiting for review")
            channel = gateway.CHANNELS.get(session.get(User, req.user_id).channel)
            to = req.reply_ref
            repo.update_status(session, request_id, REJECTED, clear_reply_ref=True)
            session.commit()
        if channel is not None and to:
            channel.send_text(to, REJECT_MESSAGE.format(reason=reason.strip().rstrip(".") + "."))
        return RedirectResponse("/admin", status_code=303)

    return router
