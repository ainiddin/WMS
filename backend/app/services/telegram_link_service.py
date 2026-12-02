"""Staff link their own Telegram to their account; then their sign in codes go to that chat.

Rules (agreed):
- only an Admin or a Manager, and only after a full sign in (the second factor is already passed): a stolen
  password alone cannot point the codes to a stranger's Telegram;
- a one-time code of 8 letters/digits, valid TG_LINK_CODE_MINUTES, stored as SHA-256; the person opens
  t.me/<bot>?start=<code> (or sends "/link <code>"), and the chat that sent it is linked;
- an account has at most one Telegram (disconnect first to change it); one Telegram may serve several accounts;
- at most TG_LINK_CODES_MAX codes per account and TG_LINK_WRONG_MAX wrong codes per chat in a window;
- the person or an Admin disconnects it; every step is in the audit log.
"""

import hashlib
import re
import secrets
from datetime import timedelta

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core import rate_limit
from app.core.config import settings
from app.models import AuditAction, Role, TelegramLinkCode, User, UserStatus
from app.models.common import utcnow
from app.services import audit_service

ROLES = (Role.ADMIN, Role.MANAGER)
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I: easy to read and type
CODE_LENGTH = 8
_COMMAND = re.compile(r"^/(?:start|link)(?:@\w+)?(?:\s+(\S+))?\s*$", re.IGNORECASE)

HELP = ("This is the KeyFive WMS bot. To connect your staff account, open the KeyFive website, go to "
        "Telegram in your panel and press Connect Telegram.")


def _hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def deep_link(code: str) -> str:
    return f"https://t.me/{settings.TG_BOT_USERNAME}?start={code}"


def _check_staff(user: User) -> None:
    if user.role not in ROLES:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only Admins and Managers connect Telegram")


def create_code(db: Session, user: User, ip: str | None) -> tuple[str, TelegramLinkCode]:
    """A new link code for the signed-in user. Earlier unused codes stop working. Caller commits."""
    _check_staff(user)
    if user.telegram_chat_id is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Telegram is already connected. Disconnect it first.")
    if settings.RATE_LIMIT_ENABLED:
        wait = rate_limit.telegram_link_codes_by_user.retry_after(str(user.id))
        if wait:
            raise rate_limit._too_many(wait, "Too many link codes.")
    now = utcnow()
    db.execute(update(TelegramLinkCode)
               .where(TelegramLinkCode.user_id == user.id, TelegramLinkCode.used_at.is_(None))
               .values(used_at=now))
    code = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))
    row = TelegramLinkCode(user_id=user.id, code_hash=_hash(code),
                           expires_at=now + timedelta(minutes=settings.TG_LINK_CODE_MINUTES))
    db.add(row)
    db.flush()
    if settings.RATE_LIMIT_ENABLED:
        rate_limit.telegram_link_codes_by_user.hit(str(user.id))
    audit_service.log(db, AuditAction.TELEGRAM_LINK_CODE, user, user, ip)
    return code, row


def parse_code(text: str | None) -> str | None:
    """The code from "/start CODE", "/link CODE" or a bare code; None if the message has none."""
    text = (text or "").strip()
    m = _COMMAND.match(text)
    candidate = m.group(1) if m else (text if " " not in text else None)
    if not candidate:
        return None
    candidate = candidate.upper()
    return candidate if len(candidate) == CODE_LENGTH and all(c in ALPHABET for c in candidate) else None


def handle_message(db: Session, chat_id: int, chat_type: str, text: str | None) -> str | None:
    """A message to the bot. Returns the reply to send (None = stay silent). Caller commits."""
    if chat_type != "private":
        return None  # groups and channels are ignored: a link is personal
    chat_key = str(chat_id)
    if settings.RATE_LIMIT_ENABLED:
        wait = rate_limit.telegram_wrong_codes_by_chat.retry_after(chat_key)
        if wait:
            return f"Too many wrong codes. Try again in {max(1, wait // 60)} min."
    code = parse_code(text)
    if code is None:
        if (text or "").strip().lower().startswith(("/start", "/link")) and len((text or "").split()) > 1:
            return _wrong(chat_key)  # a command with something that cannot be a code
        return HELP
    row = db.scalars(select(TelegramLinkCode).where(TelegramLinkCode.code_hash == _hash(code))
                     .with_for_update()).one_or_none()
    now = utcnow()
    if row is None or row.used_at is not None or row.expires_at <= now:
        return _wrong(chat_key)
    user = row.user
    if user.status != UserStatus.ACTIVE or user.role not in ROLES:
        return _wrong(chat_key)
    row.used_at = now
    if user.telegram_chat_id is not None:  # linked meanwhile from another code
        return "This account already has a Telegram. Disconnect it on the website first."
    user.telegram_chat_id = chat_id
    user.telegram_linked_at = now
    rate_limit.telegram_wrong_codes_by_chat.reset(chat_key)
    audit_service.log(db, AuditAction.TELEGRAM_LINKED, user, user, None, chat_id=chat_id)
    return (f"Telegram is connected to the KeyFive account {user.email}. Your sign in codes will come here.\n\n"
            "If this was not you, tell the Admin at once.")


def _wrong(chat_key: str) -> str:
    if settings.RATE_LIMIT_ENABLED:
        rate_limit.telegram_wrong_codes_by_chat.hit(chat_key)
    return "This code is not valid or has expired. Make a new one on the KeyFive website."


def unlink(db: Session, user: User, by: User, ip: str | None) -> User:
    """The person themselves, or an Admin for anyone. Caller commits."""
    if user.telegram_chat_id is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Telegram is not connected")
    user.telegram_chat_id = None
    user.telegram_linked_at = None
    audit_service.log(db, AuditAction.TELEGRAM_UNLINKED, by, user, ip)
    return user
