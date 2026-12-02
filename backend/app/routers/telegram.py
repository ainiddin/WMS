"""Telegram for staff: link your own chat (after a full sign in), and the bot's webhook."""

import hmac
import logging
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from app.core.config import settings
from app.core.deps import DB, ClientIP, require_role
from app.models import Role, User
from app.services import telegram_link_service, telegram_service

log = logging.getLogger("keyfive")
router = APIRouter(tags=["telegram"])
Staff = Annotated[User, Depends(require_role(Role.ADMIN, Role.MANAGER))]


class TelegramStatus(BaseModel):
    linked: bool
    linked_at: datetime | None
    bot_username: str


class TelegramLinkCodeOut(BaseModel):
    """Shown once: the code and the bot link that sends it (t.me/<bot>?start=<code>)."""

    code: str
    link: str
    expires_at: datetime


def _status(user: User) -> TelegramStatus:
    return TelegramStatus(linked=user.telegram_chat_id is not None, linked_at=user.telegram_linked_at,
                          bot_username=settings.TG_BOT_USERNAME)


@router.get("/api/me/telegram/", response_model=TelegramStatus)
def my_telegram(user: Staff):
    return _status(user)


@router.post("/api/me/telegram/link-code/", response_model=TelegramLinkCodeOut, status_code=status.HTTP_201_CREATED)
def new_link_code(db: DB, user: Staff, ip: ClientIP):
    if not telegram_service.bot_configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "The Telegram bot is not set up")
    code, row = telegram_link_service.create_code(db, user, ip)
    db.commit()
    return TelegramLinkCodeOut(code=code, link=telegram_link_service.deep_link(code), expires_at=row.expires_at)


@router.delete("/api/me/telegram/", response_model=TelegramStatus)
def disconnect_my_telegram(db: DB, user: Staff, ip: ClientIP):
    telegram_link_service.unlink(db, user, user, ip)
    db.commit()
    return _status(user)


@router.post("/api/telegram/webhook/", include_in_schema=False)
async def telegram_webhook(request: Request, db: DB,
                           secret: Annotated[str | None, Header(alias="X-Telegram-Bot-Api-Secret-Token")] = None):
    """Telegram calls this for every message to the bot; the secret header proves it is Telegram."""
    if not settings.TG_WEBHOOK_SECRET or not hmac.compare_digest(secret or "", settings.TG_WEBHOOK_SECRET):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Forbidden")
    update = await request.json()
    await run_in_threadpool(handle_update, db, update)
    return {"ok": True}


def handle_update(db, update: dict) -> None:
    """One update (webhook or polling): link if it carries a valid code, answer in the chat. Never raises."""
    message = (update or {}).get("message") or {}
    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    if not isinstance(chat_id, int):
        return
    reply = telegram_link_service.handle_message(db, chat_id, str(chat.get("type") or ""), message.get("text"))
    db.commit()
    if reply:
        try:
            telegram_service.send_to_chat(chat_id, reply)
        except telegram_service.TelegramError as exc:
            log.warning("Telegram reply not sent: %s", exc)
