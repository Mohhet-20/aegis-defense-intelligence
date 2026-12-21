from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.core.security import Role

_VALID_ROLES = {r.value for r in Role}


def _validate_role(value: str) -> str:
    if value not in _VALID_ROLES:
        raise ValueError(f"role must be one of {sorted(_VALID_ROLES)}")
    return value


class LoginRequest(BaseModel):
    username_or_email: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=1, max_length=255)


class TokenResponse(BaseModel):
    access_token: str
    # None for browser (cookie-mode) sessions: the refresh token is then only in an
    # HttpOnly cookie that page scripts cannot read.
    refresh_token: Optional[str] = None
    token_type: str = "bearer"
    # True: the organization requires two-factor sign-in for this role and it is not set up
    # yet. The access token then only reaches the enrolment endpoints.
    mfa_enrolment_required: bool = False


class MfaChallengeResponse(BaseModel):
    """Password accepted, second factor needed: send `mfa_token` with a code to /auth/login/mfa."""
    mfa_required: bool = True
    mfa_token: str
    expires_in: int  # seconds
    # True when the account has a passkey: the browser may offer it before asking for a code.
    passkey: bool = False


class MfaLoginRequest(BaseModel):
    mfa_token: str = Field(min_length=1, max_length=2000)
    # A 6-digit authenticator code, or one of the recovery codes (xxxxx-xxxxx).
    code: str = Field(min_length=6, max_length=32)


class MfaStatusResponse(BaseModel):
    enabled: bool
    pending: bool
    enabled_at: Optional[datetime] = None
    recovery_codes_remaining: int
    passkeys: int = 0


class MfaSetupRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=255)


class MfaSetupResponse(BaseModel):
    """Shown once. `otpauth_uri` is what a QR code encodes; `secret` is for typing in."""
    secret: str
    otpauth_uri: str


class MfaCodeRequest(BaseModel):
    code: str = Field(min_length=6, max_length=32)


class MfaConfirmedRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=255)
    code: str = Field(min_length=6, max_length=32)


class MfaRecoveryCodesResponse(BaseModel):
    """Shown once; each code works for one sign-in. Earlier codes stop working."""
    recovery_codes: list[str]


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=255)
    new_password: str = Field(min_length=1, max_length=255)


class ResetPasswordRequest(BaseModel):
    new_password: str = Field(min_length=1, max_length=255)


class RefreshRequest(BaseModel):
    # Omit in cookie mode (header X-Session-Mode: cookie); required otherwise.
    refresh_token: Optional[str] = None


class AuthSessionResponse(BaseModel):
    """One sign-in session of the caller. No token material."""
    id: str
    created_at: datetime
    last_used_at: datetime
    expires_at: datetime
    user_agent: Optional[str] = None
    current: bool = False


class CurrentUserResponse(BaseModel):
    id: str
    username: str
    email: str
    display_name: str
    role: str
    organization_id: str
    is_active: bool
    last_login_at: Optional[datetime] = None
    mfa_enrolment_required: bool = False
    idle_timeout_minutes: int = 0  # SESSION_IDLE_TIMEOUT_MINUTES; 0 = no idle sign-out

    model_config = {"from_attributes": True}


class UserCreateRequest(BaseModel):
    username: str = Field(min_length=3, max_length=100)
    email: EmailStr
    display_name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=255)
    role: str = Field(default="viewer")

    @field_validator("role")
    @classmethod
    def _check_role(cls, v: str) -> str:
        return _validate_role(v)


class UserUpdateRequest(BaseModel):
    display_name: Optional[str] = Field(default=None, max_length=200)
    role: Optional[str] = None
    is_active: Optional[bool] = None

    @field_validator("role")
    @classmethod
    def _check_role(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        return _validate_role(v)


class UserResponse(BaseModel):
    id: str
    username: str
    email: str
    display_name: str
    role: str
    organization_id: str
    is_active: bool
    last_login_at: Optional[datetime] = None
    created_at: datetime
    # Set by the user list (GET /users); None where it was not looked up.
    mfa_enabled: Optional[bool] = None

    model_config = {"from_attributes": True}


class RoleMfaCoverage(BaseModel):
    role: str
    required: bool
    active_users: int
    enrolled: int


class SecurityPolicyResponse(BaseModel):
    mfa_required_roles: list[str]
    coverage: list[RoleMfaCoverage]


class ReviewPolicy(BaseModel):
    """Separation of duties for analytic products. Read by anyone who can read assessments;
    changed by administrators (`user:manage`)."""
    assessment_publish_requires_second_person: bool


class SecurityPolicyUpdate(BaseModel):
    mfa_required_roles: list[str] = Field(default_factory=list, max_length=8)


# --- Passkeys (WebAuthn) ---------------------------------------------------------

_MAX_CREDENTIAL_JSON = 16_384  # a registration with attestation "none" is well under 2 KB


def _bounded_credential(v: dict) -> dict:
    import json

    if len(json.dumps(v)) > _MAX_CREDENTIAL_JSON:
        raise ValueError("credential is too large")
    return v


class PasskeyResponse(BaseModel):
    model_config = {"from_attributes": True}
    id: str
    name: str
    created_at: datetime
    last_used_at: Optional[datetime] = None
    backed_up: bool


class PasskeyOptionsRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=255)


class PasskeyOptionsResponse(BaseModel):
    """Pass `options` to navigator.credentials.create()/get() (after decoding its base64url
    fields), then send the result back with `challenge_id`. Valid for five minutes, once."""
    challenge_id: str
    options: dict


class PasskeyRegisterRequest(BaseModel):
    challenge_id: str = Field(min_length=1, max_length=36)
    credential: dict
    name: str = Field(min_length=1, max_length=60)

    @field_validator("credential")
    @classmethod
    def _small_enough(cls, v: dict) -> dict:
        return _bounded_credential(v)


class PasskeyRenameRequest(BaseModel):
    name: str = Field(min_length=1, max_length=60)


class PasskeyLoginOptionsRequest(BaseModel):
    mfa_token: str = Field(min_length=1, max_length=2000)


class PasskeyLoginRequest(BaseModel):
    mfa_token: str = Field(min_length=1, max_length=2000)
    challenge_id: str = Field(min_length=1, max_length=36)
    credential: dict

    @field_validator("credential")
    @classmethod
    def _small_enough(cls, v: dict) -> dict:
        return _bounded_credential(v)


class CasePolicy(BaseModel):
    """GET/PUT /organization/case-policy (app/services/case_policy_service.py)."""
    # Default due date, in days from creation (0-365), per priority; null: no default.
    due_days: dict[str, Optional[int]]
    close_requires_tasks_done: bool = False
    close_requires_challenges_answered: bool = False

    @field_validator("due_days")
    @classmethod
    def _days(cls, v: dict) -> dict:
        from app.models.investigation import INVESTIGATION_PRIORITIES

        unknown = set(v) - set(INVESTIGATION_PRIORITIES)
        if unknown:
            raise ValueError(f"unknown priorities {sorted(unknown)}; one of {INVESTIGATION_PRIORITIES}")
        for p, d in v.items():
            if d is not None and not 0 <= d <= 365:
                raise ValueError(f"{p}: days must be between 0 and 365")
        return {p: v.get(p) for p in INVESTIGATION_PRIORITIES}
