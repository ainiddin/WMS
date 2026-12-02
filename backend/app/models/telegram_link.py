from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base
from app.models.common import created_at_column
from app.models.user import User


class TelegramLinkCode(Base):
    """A one-time code that links a staff account to the Telegram chat that sends it to the bot.

    Made only for a signed-in Admin or Manager (the second factor is already passed), so a stolen password alone
    cannot point the sign in codes to a stranger's Telegram. Only the SHA-256 of the code is stored.
    """

    __tablename__ = "telegram_link_codes"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at_column()

    user: Mapped[User] = relationship()
