from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, EmailStr, Field, StringConstraints, field_validator

from app.schemas.common import Name, ORMModel, Password, Phone


def _normalize_email(value: str) -> str:
    return value.strip().lower()


# 6-digit code from the confirmation email (POST /api/auth/send-code/).
EmailCode = Annotated[str, Field(pattern=r"^\d{6}$")]


class SendCodeRequest(BaseModel):
    email: EmailStr

    _email = field_validator("email")(_normalize_email)


class CustomerRegister(BaseModel):
    email: EmailStr
    code: EmailCode
    password: Password
    full_name: Name
    phone: Phone | None = None
    address: str | None = None

    _email = field_validator("email")(_normalize_email)


class StaffLogin(BaseModel):
    email: str
    password: str
    # Random secret the app made on its first start (base64url of 32 bytes) and the phone model for the Admin.
    device_secret: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{43}$")]
    device_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class RefreshRequest(BaseModel):
    refresh_token: str


class UserOut(ORMModel):
    id: int
    email: str
    full_name: str
    phone: str | None
    role: str
    status: str
    requested_role: str | None
    created_at: datetime
    approved_at: datetime | None
    employee_id: int | None = None
    employee_code: str | None = None
    manager_id: int | None = None
    customer_id: int | None = None
    customer_code: str | None = None
    # Admins only: the password must be changed before this moment (then only /me and /password work).
    password_expires_at: datetime | None = None
    telegram_linked_at: datetime | None = None  # staff: own Telegram for sign in codes (the chat id is not shown)

    @classmethod
    def from_user(cls, user) -> "UserOut":
        out = cls.model_validate(user)
        if user.employee:
            out.employee_id = user.employee.id
            out.employee_code = user.employee.code
            out.manager_id = user.employee.manager_id
        if user.customer:
            out.customer_id = user.customer.id
            out.customer_code = user.customer.code
        from app.services.user_service import password_expires_at  # avoid an import cycle

        out.password_expires_at = password_expires_at(user)
        return out


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserOut



class AdminLogin(BaseModel):
    """Admin on the website, step 1: the password. Step 2 is the email code (POST /api/auth/2fa/verify/)."""

    email: str
    password: str


ChallengeToken = Annotated[str, StringConstraints(min_length=20, max_length=100)]


class TwoFactorRequired(BaseModel):
    """The password was right; now the code from the corporate mailbox is needed."""

    two_factor_required: Literal[True] = True
    challenge_token: ChallengeToken
    sent_to: str  # masked: c***@corp.kz, or "Telegram"
    sent_via: Literal["email", "telegram"] = "email"
    code_seconds: int  # how long the current code still works
    resend_seconds: int  # how soon "Send again" works (less than 60 when a sign in continues the last one)
    expires_at: datetime  # end of this whole sign in


class TwoFactorVerify(BaseModel):
    challenge_token: ChallengeToken
    code: EmailCode


class TwoFactorResend(BaseModel):
    challenge_token: ChallengeToken


class ChangePassword(BaseModel):
    old_password: str
    new_password: Password


# ---- Website sign in approved on the phone ----
class WebLoginStarted(BaseModel):
    request_token: ChallengeToken
    number: int  # show it in the browser; the person taps the same number on the phone
    expires_at: datetime
    seconds: int  # how long the phone has to answer; the browser counts down from its own clock
    phone_available: bool  # False: an Admin without an approving phone goes straight to the email code
    role: str


class WebLoginToken(BaseModel):
    request_token: ChallengeToken


class WebLoginState(BaseModel):
    status: Literal["PENDING", "APPROVED"]
    tokens: TokenPair | None = None


class PendingWebLogin(BaseModel):
    id: int
    created_at: datetime
    expires_at: datetime
    ip: str | None
    user_agent: str | None
    choices: list[int]


class WebLoginDecision(BaseModel):
    number: Annotated[int, Field(ge=10, le=99)]
