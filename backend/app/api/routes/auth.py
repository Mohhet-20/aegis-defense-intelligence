from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

import hashlib

from app.core.config import get_settings
from app.core.demo import guard_demo_account
from app.core.rate_limit import limiter
from app.core.security import (
    AuthenticatedUser,
    create_access_token,
    create_mfa_challenge_token,
    create_refresh_token,
    decode_token,
    get_current_user,
    token_matches_user,
    verify_password,
)
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import (
    AuthSessionResponse,
    PasskeyLoginOptionsRequest,
    PasskeyLoginRequest,
    PasskeyOptionsRequest,
    PasskeyOptionsResponse,
    PasskeyRegisterRequest,
    PasskeyRenameRequest,
    PasskeyResponse,
    ChangePasswordRequest,
    CurrentUserResponse,
    LoginRequest,
    MfaChallengeResponse,
    MfaCodeRequest,
    MfaConfirmedRequest,
    MfaLoginRequest,
    MfaRecoveryCodesResponse,
    MfaSetupRequest,
    MfaSetupResponse,
    MfaStatusResponse,
    RefreshRequest,
    TokenResponse,
)
from app.services import (
    account_notice_service,
    audit_service,
    auth_session_service,
    mfa_service,
    security_policy_service,
    user_service,
    webauthn_service,
)
from app.services.auth_session_service import IssuedRefresh

router = APIRouter(prefix="/auth", tags=["auth"])
settings = get_settings()

# Browser sessions ("cookie mode"): the frontend sends X-Session-Mode: cookie and the
# refresh token travels only in an HttpOnly cookie scoped to the auth endpoints, so page
# scripts (and any injected script) can never read it. The custom header is also the
# CSRF guard for cookie-authenticated refresh: cross-site forms cannot set it, and the
# cookie is SameSite=Strict on top. API clients that omit the header keep receiving
# the refresh token in the response body, as before.
SESSION_MODE_HEADER = "x-session-mode"
REFRESH_COOKIE = "aegis_refresh"
REFRESH_COOKIE_PATH = "/api/v1/auth"


def _cookie_mode(request: Request) -> bool:
    return request.headers.get(SESSION_MODE_HEADER, "").lower() == "cookie"


def _cookie_secure() -> bool:
    if settings.AUTH_COOKIE_SECURE is not None:
        return settings.AUTH_COOKIE_SECURE
    return settings.ENVIRONMENT.lower() == "production"


def _set_refresh_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        REFRESH_COOKIE, token, max_age=settings.REFRESH_TOKEN_EXPIRE_MINUTES * 60, path=REFRESH_COOKIE_PATH,
        httponly=True, secure=_cookie_secure(), samesite="strict",
    )


def _user_agent(request: Optional[Request]) -> Optional[str]:
    return request.headers.get("user-agent") if request is not None else None


def start_session(db: Session, user: User, request: Optional[Request] = None) -> IssuedRefresh:
    """A new sign-in session (flush only; the caller commits with its audit record)."""
    return auth_session_service.start_session(db, user, _user_agent(request))


def _tokens(db: Session, user: User, issued: IssuedRefresh, request: Optional[Request] = None,
            response: Optional[Response] = None) -> TokenResponse:
    """A token pair for `issued`. The organization's two-factor policy is evaluated here, on every
    sign-in and refresh: a user who must enrol gets an enrolment-only access token."""
    tv = user.token_version or 0
    enrol = security_policy_service.enrolment_required(db, user)
    access = create_access_token(user.id, user.role, tv, session_id=issued.session_id, enrolment_only=enrol)
    refresh_token = create_refresh_token(user.id, user.role, tv, session_id=issued.session_id, jti=issued.jti,
                                         expires_at=issued.expires_at)
    if request is not None and response is not None and _cookie_mode(request):
        _set_refresh_cookie(response, refresh_token)
        return TokenResponse(access_token=access, refresh_token=None, mfa_enrolment_required=enrol)
    return TokenResponse(access_token=access, refresh_token=refresh_token, mfa_enrolment_required=enrol)


def _identifier_fingerprint(identifier: str) -> dict:
    """The raw identifier is NOT stored: users sometimes paste a password
    into the username box. A short hash lets an administrator correlate
    repeated attempts without retaining what was typed."""
    return {
        "identifier_sha256_prefix": hashlib.sha256(identifier.strip().lower().encode("utf-8")).hexdigest()[:12],
        "identifier_length": len(identifier),
    }


@router.post("/login", response_model=TokenResponse | MfaChallengeResponse)
@limiter.limit(settings.RATE_LIMIT_AUTH)
def login(payload: LoginRequest, request: Request, response: Response,
          db: Session = Depends(get_db)) -> TokenResponse | MfaChallengeResponse:
    """Password sign-in. With two-factor authentication on, returns an `mfa_required`
    challenge instead of tokens: send its `mfa_token` and a code to /auth/login/mfa."""
    user, reason = user_service.authenticate(db, payload.username_or_email, payload.password)
    request_id = getattr(request.state, "request_id", None)
    if user is None:
        known = user_service.get_by_username_or_email(db, payload.username_or_email)
        audit_service.record(
            db, action="auth.login", actor_user_id=None, organization_id=known.organization_id if known else None,
            target_type="user" if known else None, target_id=known.id if known else None,
            outcome="denied", request_id=request_id,
            context_metadata={**_identifier_fingerprint(payload.username_or_email), "reason": reason},
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=reason)
    if mfa_service.is_enabled(db, user.id):
        token = create_mfa_challenge_token(user.id, user.role, user.token_version or 0)
        return MfaChallengeResponse(mfa_token=token, expires_in=settings.MFA_CHALLENGE_MINUTES * 60,
                                    passkey=webauthn_service.count_for(db, user.id) > 0)
    issued = start_session(db, user, request)
    account_notice_service.on_sign_in(db, user, _user_agent(request), issued.session_id)
    audit_service.record(
        db, action="auth.login", actor_user_id=user.id, organization_id=user.organization_id,
        outcome="success", request_id=request_id, context_metadata={"session_id": issued.session_id},
    )
    db.commit()
    return _tokens(db, user, issued, request, response)


_MFA_FAILED = "Invalid or expired two-factor code"


def _challenge_user(db: Session, mfa_token: str) -> User:
    """The user a sign-in challenge token (issued after the password was accepted) belongs to."""
    claims = decode_token(mfa_token)
    if claims.get("type") != "mfa_challenge":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Expected a two-factor challenge token")
    user = db.get(User, claims.get("sub"))
    if user is None or not user.is_active or not token_matches_user(claims, user):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Sign in again")
    if user_service.is_locked_out(user):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account is temporarily locked due to repeated failed logins")
    return user


def _second_factor_failed(db: Session, user_id: str, request_id: Optional[str], reason: str, detail: str) -> HTTPException:
    """Counts a failed second step toward the same lockout as wrong passwords, audits it, and
    returns the error to raise."""
    db.rollback()
    user = db.get(User, user_id)
    user_service.record_login_failure(db, user)  # commits
    audit_service.record(
        db, action="auth.login", actor_user_id=user.id, organization_id=user.organization_id,
        target_type="user", target_id=user.id, outcome="denied", request_id=request_id,
        context_metadata={"reason": reason},
    )
    db.commit()
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)


def _complete_sign_in(db: Session, user: User, method: str, request: Request, response: Response,
                      request_id: Optional[str]) -> TokenResponse:
    user_service.record_login_success(db, user)  # commits the used step / recovery code too
    issued = start_session(db, user, request)
    remaining = mfa_service.status(db, user.id).recovery_codes_remaining
    account_notice_service.on_sign_in(db, user, _user_agent(request), issued.session_id)
    if method == "recovery_code":
        account_notice_service.recovery_code_used(db, user, remaining)
    audit_service.record(
        db, action="auth.login", actor_user_id=user.id, organization_id=user.organization_id,
        outcome="success", request_id=request_id,
        context_metadata={"session_id": issued.session_id, "mfa": method,
                          **({"recovery_codes_remaining": remaining} if method == "recovery_code" else {})},
    )
    db.commit()
    return _tokens(db, user, issued, request, response)


@router.post("/login/mfa", response_model=TokenResponse)
@limiter.limit(settings.RATE_LIMIT_AUTH)
def login_mfa(payload: MfaLoginRequest, request: Request, response: Response, db: Session = Depends(get_db)) -> TokenResponse:
    """Second sign-in step: a 6-digit authenticator code, or a recovery code (used up).
    Wrong codes count toward the same account lockout as wrong passwords."""
    request_id = getattr(request.state, "request_id", None)
    user = _challenge_user(db, payload.mfa_token)
    try:
        method = mfa_service.verify_code(db, user, payload.code)
    except mfa_service.MfaUnavailable as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Two-factor check is unavailable for this account; ask an administrator to reset it",
        ) from exc
    if method is None:
        raise _second_factor_failed(db, user.id, request_id, "invalid_mfa_code", _MFA_FAILED)
    return _complete_sign_in(db, user, method, request, response, request_id)


def _relying_party(request: Request) -> webauthn_service.RelyingParty:
    try:
        return webauthn_service.relying_party(request.headers.get("origin"))
    except webauthn_service.NotConfigured as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


_PASSKEY_FAILED = "The passkey was not accepted"


@router.post("/login/passkey/options", response_model=PasskeyOptionsResponse)
@limiter.limit(settings.RATE_LIMIT_AUTH)
def login_passkey_options(payload: PasskeyLoginOptionsRequest, request: Request,
                          db: Session = Depends(get_db)) -> PasskeyOptionsResponse:
    """Second sign-in step with a passkey, part 1: a single-use challenge for this account's passkeys."""
    user = _challenge_user(db, payload.mfa_token)
    rp = _relying_party(request)
    try:
        challenge_id, options = webauthn_service.authentication_options(db, user, rp)
    except webauthn_service.PasskeyError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    db.commit()
    return PasskeyOptionsResponse(challenge_id=challenge_id, options=options)


@router.post("/login/passkey", response_model=TokenResponse)
@limiter.limit(settings.RATE_LIMIT_AUTH)
def login_passkey(payload: PasskeyLoginRequest, request: Request, response: Response,
                  db: Session = Depends(get_db)) -> TokenResponse:
    """Second sign-in step with a passkey, part 2: the browser's signed answer. A rejected one
    counts toward the same lockout as a wrong code."""
    request_id = getattr(request.state, "request_id", None)
    user = _challenge_user(db, payload.mfa_token)
    rp = _relying_party(request)
    used = webauthn_service.authenticate(db, user, rp, payload.challenge_id, payload.credential)
    if used is None:
        db.commit()  # the challenge stays used
        raise _second_factor_failed(db, user.id, request_id, "invalid_passkey", _PASSKEY_FAILED)
    return _complete_sign_in(db, user, "passkey", request, response, request_id)


@router.post("/refresh", response_model=TokenResponse)
@limiter.limit(settings.RATE_LIMIT_REFRESH)  # higher than login: called on every full page load
def refresh(request: Request, response: Response, payload: Optional[RefreshRequest] = None, db: Session = Depends(get_db)) -> TokenResponse:
    """Exchanges a refresh token for a new token pair (rotation). Each refresh token works
    once; presenting a used one again revokes its whole session and is audited as
    `auth.refresh_reuse_detected` (RFC 9700 reuse detection). See
    app/services/auth_session_service.py and docs/security/AUTHENTICATION_AND_AUTHORIZATION.md."""
    raw = _presented_refresh_token(request, payload)
    if not raw:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="No refresh token")
    token_payload = decode_token(raw)
    if token_payload.get("type") != "refresh":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Expected a refresh token")
    user = db.get(User, token_payload.get("sub"))
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive")
    if not token_matches_user(token_payload, user):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session has been revoked")
    try:
        issued = auth_session_service.rotate(db, user, token_payload.get("jti"), token_payload.get("sid"))
    except auth_session_service.RefreshRejected as exc:
        if exc.reuse_detected:
            audit_service.record(
                db, action="auth.refresh_reuse_detected", actor_user_id=user.id, organization_id=user.organization_id,
                target_type="auth_session", target_id=exc.session.id if exc.session else None, outcome="denied",
                request_id=getattr(request.state, "request_id", None),
                context_metadata={"session_revoked": True},
            )
            account_notice_service.refresh_token_replayed(db, user, exc.session)
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=exc.detail) from exc
    db.commit()
    return _tokens(db, user, issued, request, response)


def _presented_refresh_token(request: Request, payload: Optional[RefreshRequest]) -> Optional[str]:
    raw = payload.refresh_token if payload and payload.refresh_token else None
    if raw is None and _cookie_mode(request):
        raw = request.cookies.get(REFRESH_COOKIE)
    return raw


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, payload: Optional[RefreshRequest] = None,
           db: Session = Depends(get_db)) -> Response:
    """Ends this session on the server and clears the refresh cookie. The session's refresh
    token and its access tokens stop working at once; other sessions are untouched
    (use /auth/revoke-sessions to end them all). Always 204, even for an unusable token."""
    raw = _presented_refresh_token(request, payload)
    if raw:
        try:
            claims = decode_token(raw)
        except HTTPException:
            claims = {}
        session = None
        if claims.get("type") == "refresh" and claims.get("sid") and claims.get("sub"):
            session = auth_session_service.get_owned(db, str(claims["sid"]), str(claims["sub"]))
        if session is not None and auth_session_service.revoke(db, session, "logout"):
            audit_service.record(
                db, action="auth.logout", actor_user_id=session.user_id, organization_id=session.organization_id,
                target_type="auth_session", target_id=session.id, request_id=getattr(request.state, "request_id", None),
            )
            db.commit()
    response.status_code = status.HTTP_204_NO_CONTENT
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_COOKIE_PATH, httponly=True, secure=_cookie_secure(), samesite="strict")
    return response


@router.post("/change-password", response_model=TokenResponse)
@limiter.limit(settings.RATE_LIMIT_AUTH)
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    response: Response,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Changes the caller's own password. Revokes ALL existing sessions
    (including this one) and returns a fresh token pair for this client."""
    user = db.get(User, current_user.id)
    guard_demo_account(user.username)
    request_id = getattr(request.state, "request_id", None)
    if not verify_password(payload.current_password, user.password_hash):
        audit_service.record(
            db, action="auth.password_change", actor_user_id=user.id, organization_id=user.organization_id,
            target_type="user", target_id=user.id, outcome="denied", request_id=request_id,
            context_metadata={"reason": "current password incorrect"},
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")
    if payload.new_password == payload.current_password:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="New password must differ from the current password")
    try:
        user_service.set_password(db, user, payload.new_password)
    except user_service.PasswordPolicyError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    audit_service.record(
        db, action="auth.password_change", actor_user_id=user.id, organization_id=user.organization_id,
        target_type="user", target_id=user.id, request_id=request_id,
        context_metadata={"sessions_revoked": True},
    )
    account_notice_service.password_changed(db, user, by_admin=False)
    db.refresh(user)
    issued = start_session(db, user, request)
    db.commit()
    return _tokens(db, user, issued, request, response)


@router.post("/revoke-sessions", status_code=status.HTTP_204_NO_CONTENT)
def revoke_my_sessions(
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Signs the caller out everywhere (all issued tokens stop working)."""
    user = db.get(User, current_user.id)
    guard_demo_account(user.username)
    user_service.revoke_sessions(db, user)
    audit_service.record(
        db, action="auth.sessions_revoked", actor_user_id=user.id, organization_id=user.organization_id,
        target_type="user", target_id=user.id, request_id=getattr(request.state, "request_id", None),
        context_metadata={"scope": "self"},
    )
    db.commit()


@router.get("/me", response_model=CurrentUserResponse)
def me(current_user: AuthenticatedUser = Depends(get_current_user), db: Session = Depends(get_db)) -> CurrentUserResponse:
    user = db.get(User, current_user.id)
    out = CurrentUserResponse.model_validate(user)
    out.mfa_enrolment_required = current_user.mfa_enrolment_required
    out.idle_timeout_minutes = max(0, settings.SESSION_IDLE_TIMEOUT_MINUTES)
    return out


def _session_response(session, current_session_id: Optional[str]) -> AuthSessionResponse:
    return AuthSessionResponse(
        id=session.id, created_at=session.created_at, last_used_at=session.last_used_at,
        expires_at=session.expires_at, user_agent=session.user_agent, current=session.id == current_session_id,
    )


@router.get("/sessions", response_model=list[AuthSessionResponse])
def list_my_sessions(
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AuthSessionResponse]:
    """The caller's own active sign-in sessions (one per device or browser), most recent first."""
    user = db.get(User, current_user.id)
    guard_demo_account(user.username)  # shared demo accounts: visitors must not see each other's sessions
    current = current_session_id(request)
    return [_session_response(s, current) for s in auth_session_service.active_sessions(db, user.id)]


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_my_session(
    session_id: str,
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Signs out one of the caller's own sessions (for example a lost device). 404 for anyone else's."""
    user = db.get(User, current_user.id)
    guard_demo_account(user.username)
    session = auth_session_service.get_owned(db, session_id, user.id)
    if session is None or session.revoked_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    auth_session_service.revoke(db, session, "user_revoked")
    audit_service.record(
        db, action="auth.session_revoked", actor_user_id=user.id, organization_id=user.organization_id,
        target_type="auth_session", target_id=session.id, request_id=getattr(request.state, "request_id", None),
        context_metadata={"scope": "single"},
    )
    db.commit()


def current_session_id(request: Request) -> Optional[str]:
    """The `sid` of the bearer token on this request (already verified by get_current_user)."""
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        return None
    try:
        return decode_token(header[7:].strip()).get("sid")
    except HTTPException:
        return None


# --- two-factor authentication (self-service) ---------------------------------------

def _require_password(db: Session, user: User, password: str, request: Request, action: str) -> None:
    if not verify_password(password, user.password_hash):
        audit_service.record(
            db, action=action, actor_user_id=user.id, organization_id=user.organization_id,
            target_type="user", target_id=user.id, outcome="denied",
            request_id=getattr(request.state, "request_id", None), context_metadata={"reason": "current password incorrect"},
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")


def _require_code(db: Session, user: User, code: str, request: Request, action: str) -> str:
    try:
        method = mfa_service.verify_code(db, user, code)
    except mfa_service.MfaUnavailable:
        method = None
    if method is None:
        db.rollback()
        audit_service.record(
            db, action=action, actor_user_id=user.id, organization_id=user.organization_id,
            target_type="user", target_id=user.id, outcome="denied",
            request_id=getattr(request.state, "request_id", None), context_metadata={"reason": "invalid_mfa_code"},
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=_MFA_FAILED)
    return method


def _mfa_user(db: Session, current_user: AuthenticatedUser) -> User:
    user = db.get(User, current_user.id)
    guard_demo_account(user.username)  # shared demo accounts must stay usable by every visitor
    return user


@router.get("/mfa", response_model=MfaStatusResponse)
def mfa_status(current_user: AuthenticatedUser = Depends(get_current_user), db: Session = Depends(get_db)) -> MfaStatusResponse:
    s = mfa_service.status(db, current_user.id)
    return MfaStatusResponse(enabled=s.enabled, pending=s.pending, enabled_at=s.enabled_at,
                             recovery_codes_remaining=s.recovery_codes_remaining,
                             passkeys=webauthn_service.count_for(db, current_user.id))


@router.post("/mfa/setup", response_model=MfaSetupResponse)
@limiter.limit(settings.RATE_LIMIT_AUTH)
def mfa_setup(payload: MfaSetupRequest, request: Request, current_user: AuthenticatedUser = Depends(get_current_user),
              db: Session = Depends(get_db)) -> MfaSetupResponse:
    """Starts enrolment (password required): returns a new secret, shown once. Nothing
    changes for sign-in until /auth/mfa/enable confirms a code from the authenticator."""
    user = _mfa_user(db, current_user)
    _require_password(db, user, payload.current_password, request, "auth.mfa_setup")
    try:
        enrolment = mfa_service.begin_enrolment(db, user)
    except mfa_service.MfaError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    db.commit()
    return MfaSetupResponse(secret=enrolment.secret, otpauth_uri=enrolment.uri)


@router.post("/mfa/enable", response_model=MfaRecoveryCodesResponse)
@limiter.limit(settings.RATE_LIMIT_AUTH)
def mfa_enable(payload: MfaCodeRequest, request: Request, current_user: AuthenticatedUser = Depends(get_current_user),
               db: Session = Depends(get_db)) -> MfaRecoveryCodesResponse:
    """Confirms enrolment with a current code, turns two-factor sign-in on, signs out every
    other session (they began with a password alone) and returns ten recovery codes."""
    user = _mfa_user(db, current_user)
    try:
        codes = mfa_service.confirm_enrolment(db, user, payload.code)
    except mfa_service.MfaError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except mfa_service.MfaUnavailable as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Start the setup again") from exc
    keep = current_session_id(request)
    ended = 0
    for session in auth_session_service.active_sessions(db, user.id):
        if session.id != keep and auth_session_service.revoke(db, session, "mfa_enabled"):
            ended += 1
    audit_service.record(
        db, action="auth.mfa_enabled", actor_user_id=user.id, organization_id=user.organization_id,
        target_type="user", target_id=user.id, request_id=getattr(request.state, "request_id", None),
        context_metadata={"other_sessions_revoked": ended},
    )
    db.commit()
    return MfaRecoveryCodesResponse(recovery_codes=codes)


@router.post("/mfa/disable", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit(settings.RATE_LIMIT_AUTH)
def mfa_disable(payload: MfaConfirmedRequest, request: Request, current_user: AuthenticatedUser = Depends(get_current_user),
                db: Session = Depends(get_db)) -> None:
    """Turns two-factor sign-in off. Needs the password and a current (or recovery) code."""
    user = _mfa_user(db, current_user)
    if not mfa_service.is_enabled(db, user.id):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Two-factor authentication is not on")
    _require_password(db, user, payload.current_password, request, "auth.mfa_disabled")
    _require_code(db, user, payload.code, request, "auth.mfa_disabled")
    mfa_service.disable(db, user.id)
    account_notice_service.mfa_turned_off(db, user, by_admin=False)
    audit_service.record(
        db, action="auth.mfa_disabled", actor_user_id=user.id, organization_id=user.organization_id,
        target_type="user", target_id=user.id, request_id=getattr(request.state, "request_id", None),
        context_metadata={"scope": "self"},
    )
    db.commit()


@router.post("/mfa/recovery-codes", response_model=MfaRecoveryCodesResponse)
@limiter.limit(settings.RATE_LIMIT_AUTH)
def mfa_new_recovery_codes(payload: MfaConfirmedRequest, request: Request,
                           current_user: AuthenticatedUser = Depends(get_current_user),
                           db: Session = Depends(get_db)) -> MfaRecoveryCodesResponse:
    """Replaces all recovery codes (password and a current code required)."""
    user = _mfa_user(db, current_user)
    if not mfa_service.is_enabled(db, user.id):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Two-factor authentication is not on")
    _require_password(db, user, payload.current_password, request, "auth.mfa_recovery_codes_replaced")
    _require_code(db, user, payload.code, request, "auth.mfa_recovery_codes_replaced")
    codes = mfa_service.replace_recovery_codes(db, user.id)
    audit_service.record(
        db, action="auth.mfa_recovery_codes_replaced", actor_user_id=user.id, organization_id=user.organization_id,
        target_type="user", target_id=user.id, request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    return MfaRecoveryCodesResponse(recovery_codes=codes)


# --- Passkeys (WebAuthn) -----------------------------------------------------------


def _passkey_owner(db: Session, current_user: AuthenticatedUser) -> User:
    user = _mfa_user(db, current_user)
    if not mfa_service.is_enabled(db, user.id):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail="Turn on two-factor sign-in with an authenticator app first; a passkey is added alongside it")
    return user


def _audit_passkey(db: Session, user: User, request: Request, action: str, passkey_id: str, name: str) -> None:
    audit_service.record(
        db, action=action, actor_user_id=user.id, organization_id=user.organization_id,
        target_type="passkey", target_id=passkey_id, request_id=getattr(request.state, "request_id", None),
        context_metadata={"name": name},
    )


@router.get("/passkeys", response_model=list[PasskeyResponse])
def list_passkeys(current_user: AuthenticatedUser = Depends(get_current_user), db: Session = Depends(get_db)) -> list:
    return [PasskeyResponse.model_validate(c) for c in webauthn_service.list_for(db, current_user.id)]


@router.post("/passkeys/options", response_model=PasskeyOptionsResponse)
@limiter.limit(settings.RATE_LIMIT_AUTH)
def passkey_registration_options(payload: PasskeyOptionsRequest, request: Request,
                                 current_user: AuthenticatedUser = Depends(get_current_user),
                                 db: Session = Depends(get_db)) -> PasskeyOptionsResponse:
    """Adding a passkey, part 1 (password required): a single-use challenge for the browser."""
    user = _passkey_owner(db, current_user)
    _require_password(db, user, payload.current_password, request, "auth.passkey_added")
    rp = _relying_party(request)
    try:
        challenge_id, options = webauthn_service.registration_options(db, user, rp)
    except webauthn_service.PasskeyError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    db.commit()
    return PasskeyOptionsResponse(challenge_id=challenge_id, options=options)


@router.post("/passkeys", response_model=PasskeyResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit(settings.RATE_LIMIT_AUTH)
def add_passkey(payload: PasskeyRegisterRequest, request: Request,
                current_user: AuthenticatedUser = Depends(get_current_user), db: Session = Depends(get_db)) -> PasskeyResponse:
    """Adding a passkey, part 2: the browser's new credential, checked and stored."""
    user = _passkey_owner(db, current_user)
    rp = _relying_party(request)
    try:
        cred = webauthn_service.register(db, user, rp, payload.challenge_id, payload.credential, payload.name)
    except webauthn_service.PasskeyError as exc:
        db.commit()  # the challenge stays used
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    _audit_passkey(db, user, request, "auth.passkey_added", cred.id, cred.name)
    account_notice_service.passkey_changed(db, user, cred.name, added=True)
    db.commit()
    return PasskeyResponse.model_validate(cred)


@router.patch("/passkeys/{passkey_id}", response_model=PasskeyResponse)
def rename_passkey(passkey_id: str, payload: PasskeyRenameRequest,
                   current_user: AuthenticatedUser = Depends(get_current_user), db: Session = Depends(get_db)) -> PasskeyResponse:
    try:
        cred = webauthn_service.rename(db, current_user.id, passkey_id, payload.name)
    except webauthn_service.PasskeyError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    if cred is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Passkey not found")
    db.commit()
    return PasskeyResponse.model_validate(cred)


@router.post("/passkeys/{passkey_id}/remove", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit(settings.RATE_LIMIT_AUTH)
def remove_passkey(passkey_id: str, payload: PasskeyOptionsRequest, request: Request,
                   current_user: AuthenticatedUser = Depends(get_current_user), db: Session = Depends(get_db)) -> None:
    """Removes one of the caller's passkeys (password required). The authenticator app keeps working."""
    user = _mfa_user(db, current_user)
    if not any(c.id == passkey_id for c in webauthn_service.list_for(db, user.id)):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Passkey not found")
    _require_password(db, user, payload.current_password, request, "auth.passkey_removed")
    cred = webauthn_service.remove(db, user.id, passkey_id)
    _audit_passkey(db, user, request, "auth.passkey_removed", passkey_id, cred.name)
    account_notice_service.passkey_changed(db, user, cred.name, added=False)
    db.commit()
