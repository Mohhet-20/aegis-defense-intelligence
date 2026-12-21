"""Two-factor authentication: TOTP (RFC 6238), recovery codes, the two-step sign-in,
lockout, replay protection, key binding, administrator reset and the demo guard."""
from __future__ import annotations

import base64
import time

import pytest

from app.core.config import get_settings
from app.core.security import _create_token, decode_token
from app.models.audit import AuditRecord
from app.models.mfa import MfaRecoveryCode, UserMfa
from app.models.user import User
from app.services import mfa_service

API = "/api/v1"


def _bearer(token):
    return {"Authorization": f"Bearer {token}"}


def _login(client, password, username="analyst"):
    r = client.post(f"{API}/auth/login", json={"username_or_email": username, "password": password})
    assert r.status_code == 200, r.text
    return r.json()


def _secret_bytes(b32: str) -> bytes:
    return base64.b32decode(b32 + "=" * (-len(b32) % 8))


def _code(b32: str, offset_steps: int = 0) -> str:
    return mfa_service.totp(_secret_bytes(b32), mfa_service.current_step() + offset_steps)


def _enrol(client, password, username="analyst"):
    """Turns MFA on for `username`; returns (access_token, secret_b32, recovery_codes)."""
    access = _login(client, password, username)["access_token"]
    setup = client.post(f"{API}/auth/mfa/setup", json={"current_password": password}, headers=_bearer(access))
    assert setup.status_code == 200, setup.text
    secret = setup.json()["secret"]
    # Use the previous step to enrol, so a later test code for the current step is still fresh.
    enable = client.post(f"{API}/auth/mfa/enable", json={"code": _code(secret, -1)}, headers=_bearer(access))
    assert enable.status_code == 200, enable.text
    return access, secret, enable.json()["recovery_codes"]


# --- the algorithm ------------------------------------------------------------------

@pytest.mark.parametrize("unix_time, expected", [
    # RFC 6238 Appendix B, SHA-1 secret "12345678901234567890", truncated to 6 digits.
    (59, "287082"), (1111111109, "081804"), (1111111111, "050471"),
    (1234567890, "005924"), (2000000000, "279037"), (20000000000, "353130"),
])
def test_totp_matches_rfc6238_vectors(unix_time, expected):
    assert mfa_service.totp(b"12345678901234567890", unix_time // 30) == expected


def test_one_step_of_clock_drift_is_accepted_and_two_are_not():
    secret, now = b"12345678901234567890", 1_700_000_000.0
    step = mfa_service.current_step(now)
    for offset, ok in [(-2, False), (-1, True), (0, True), (1, True), (2, False)]:
        code = mfa_service.totp(secret, step + offset)
        assert (mfa_service._matching_step(secret, code, now) is not None) is ok, offset
    assert mfa_service._matching_step(secret, "12345", now) is None
    assert mfa_service._matching_step(secret, "abcdef", now) is None


def test_provisioning_uri_is_a_standard_otpauth_uri():
    uri = mfa_service.provisioning_uri("JBSWY3DPEHPK3PXP", "ana lyst", "AEGIS")
    assert uri.startswith("otpauth://totp/AEGIS%3Aana%20lyst?")
    assert "secret=JBSWY3DPEHPK3PXP" in uri and "issuer=AEGIS" in uri and "period=30" in uri


def test_secret_ciphertext_is_bound_to_the_user_and_the_key(monkeypatch):
    sealed = mfa_service.encrypt_secret(b"s" * 20, "user-a")
    assert mfa_service.decrypt_secret(sealed, "user-a") == b"s" * 20
    with pytest.raises(mfa_service.MfaUnavailable):
        mfa_service.decrypt_secret(sealed, "user-b")  # copied to another account
    monkeypatch.setattr(get_settings(), "MFA_ENCRYPTION_KEY", "a-different-key-entirely")
    with pytest.raises(mfa_service.MfaUnavailable):
        mfa_service.decrypt_secret(sealed, "user-a")


# --- enrolment ------------------------------------------------------------------------

def test_enrolment_stores_no_plaintext_and_needs_a_valid_code(client, db, seeded_users, test_password):
    access = _login(client, test_password)["access_token"]
    assert client.get(f"{API}/auth/mfa", headers=_bearer(access)).json() == {
        "enabled": False, "pending": False, "enabled_at": None, "recovery_codes_remaining": 0, "passkeys": 0}
    bad_pw = client.post(f"{API}/auth/mfa/setup", json={"current_password": "wrong-password"}, headers=_bearer(access))
    assert bad_pw.status_code == 400
    secret = client.post(f"{API}/auth/mfa/setup", json={"current_password": test_password}, headers=_bearer(access)).json()["secret"]
    row = db.get(UserMfa, seeded_users["analyst"].id)
    assert row.enabled_at is None and secret not in row.secret_ciphertext
    assert client.get(f"{API}/auth/mfa", headers=_bearer(access)).json()["pending"] is True
    # Pending enrolment does not change sign-in yet.
    assert "access_token" in _login(client, test_password)
    wrong = client.post(f"{API}/auth/mfa/enable", json={"code": "000000" if _code(secret) != "000000" else "111111"}, headers=_bearer(access))
    assert wrong.status_code == 400
    ok = client.post(f"{API}/auth/mfa/enable", json={"code": _code(secret)}, headers=_bearer(access))
    assert ok.status_code == 200
    codes = ok.json()["recovery_codes"]
    assert len(codes) == 10 and len(set(codes)) == 10 and all(len(c) == 11 and c[5] == "-" for c in codes)
    stored = db.query(MfaRecoveryCode).filter_by(user_id=seeded_users["analyst"].id).all()
    assert len(stored) == 10 and not {s.code_hash for s in stored} & {c.replace("-", "") for c in codes}
    status = client.get(f"{API}/auth/mfa", headers=_bearer(access)).json()
    assert status["enabled"] is True and status["recovery_codes_remaining"] == 10
    again = client.post(f"{API}/auth/mfa/setup", json={"current_password": test_password}, headers=_bearer(access))
    assert again.status_code == 409


def test_turning_mfa_on_signs_out_other_sessions_but_not_this_one(client, seeded_users, test_password):
    other = _login(client, test_password)["access_token"]
    current, _secret, _codes = _enrol(client, test_password)
    assert client.get(f"{API}/auth/me", headers=_bearer(current)).status_code == 200
    assert client.get(f"{API}/auth/me", headers=_bearer(other)).status_code == 401


# --- two-step sign-in -------------------------------------------------------------------

def test_password_alone_returns_a_challenge_not_tokens(client, seeded_users, test_password):
    _enrol(client, test_password)
    body = _login(client, test_password)
    assert body["mfa_required"] is True and "access_token" not in body
    assert body["expires_in"] == get_settings().MFA_CHALLENGE_MINUTES * 60
    # The challenge is not an access token.
    assert client.get(f"{API}/auth/me", headers=_bearer(body["mfa_token"])).status_code == 401


def test_challenge_plus_code_signs_in_and_each_code_works_once(client, db, seeded_users, test_password):
    _access, secret, _ = _enrol(client, test_password)
    challenge = _login(client, test_password)["mfa_token"]
    code = _code(secret)
    r = client.post(f"{API}/auth/login/mfa", json={"mfa_token": challenge, "code": code})
    assert r.status_code == 200, r.text
    assert client.get(f"{API}/auth/me", headers=_bearer(r.json()["access_token"])).status_code == 200
    replay = client.post(f"{API}/auth/login/mfa", json={"mfa_token": _login(client, test_password)["mfa_token"], "code": code})
    assert replay.status_code == 401
    audit = db.query(AuditRecord).filter_by(action="auth.login", outcome="success", actor_user_id=seeded_users["analyst"].id).all()
    assert any((a.context_metadata or {}).get("mfa") == "totp" for a in audit)


def test_concurrent_use_of_one_code_succeeds_once(tmp_path, org):
    """Real concurrency: 6 threads, separate connections to one SQLite file, the same code."""
    import threading

    from sqlalchemy import create_engine, event
    from sqlalchemy.orm import sessionmaker

    from app.core.security import hash_password
    from app.db.base import Base
    from app.models.organization import Organization

    engine = create_engine(f"sqlite:///{tmp_path / 'mfa.db'}", connect_args={"timeout": 30, "check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _wal(dbapi_conn, _):  # noqa: ANN001
        dbapi_conn.execute("PRAGMA journal_mode=WAL")

    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    with Session() as s:
        s.add(Organization(id=org.id, name=org.name, status="active"))
        user = User(organization_id=org.id, username="racer", email="racer@test.example.com", display_name="Racer",
                    password_hash=hash_password("unused-Passw0rd!"), role="analyst", is_active=True)
        s.add(user)
        s.flush()
        enrolment = mfa_service.begin_enrolment(s, user)
        mfa_service.confirm_enrolment(s, user, _code(enrolment.secret, -1))
        s.commit()
        user_id = user.id
    code = _code(enrolment.secret)
    results: list[str | None] = []
    errors: list[BaseException] = []
    barrier = threading.Barrier(6)

    def worker() -> None:
        try:
            with Session() as s:
                u = s.get(User, user_id)
                barrier.wait()
                results.append(mfa_service.verify_code(s, u, code))
                s.commit()
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    engine.dispose()
    assert not errors, errors
    assert len(results) == 6 and results.count("totp") == 1 and results.count(None) == 5

def test_recovery_code_signs_in_once_in_any_case_or_spacing(client, db, seeded_users, test_password):
    _access, _secret, codes = _enrol(client, test_password)
    typed = " " + codes[0].upper().replace("-", " ") + " "
    r = client.post(f"{API}/auth/login/mfa", json={"mfa_token": _login(client, test_password)["mfa_token"], "code": typed})
    assert r.status_code == 200, r.text
    again = client.post(f"{API}/auth/login/mfa", json={"mfa_token": _login(client, test_password)["mfa_token"], "code": codes[0]})
    assert again.status_code == 401
    status = client.get(f"{API}/auth/mfa", headers=_bearer(r.json()["access_token"])).json()
    assert status["recovery_codes_remaining"] == 9
    rec = db.query(AuditRecord).filter_by(action="auth.login", outcome="success").all()
    assert any((a.context_metadata or {}).get("mfa") == "recovery_code" and a.context_metadata.get("recovery_codes_remaining") == 9 for a in rec)


def test_wrong_codes_lock_the_account_and_a_password_login_does_not_reset_the_count(client, db, seeded_users, test_password):
    _access, secret, _ = _enrol(client, test_password)
    limit = get_settings().MAX_FAILED_LOGIN_ATTEMPTS
    bad = "000000" if _code(secret) not in ("000000",) else "999999"
    for _ in range(limit):
        # A fresh password step before every guess: it must NOT clear the failure counter.
        challenge = _login(client, test_password)["mfa_token"]
        assert client.post(f"{API}/auth/login/mfa", json={"mfa_token": challenge, "code": bad}).status_code == 401
    db.expire_all()
    assert db.get(User, seeded_users["analyst"].id).locked_until is not None
    locked = client.post(f"{API}/auth/login", json={"username_or_email": "analyst", "password": test_password})
    assert locked.status_code == 401 and "locked" in locked.json()["detail"]
    denied = db.query(AuditRecord).filter_by(action="auth.login", outcome="denied").all()
    assert sum((a.context_metadata or {}).get("reason") == "invalid_mfa_code" for a in denied) == limit


def test_challenge_tokens_are_checked(client, seeded_users, test_password):
    _access, secret, _ = _enrol(client, test_password)
    user = seeded_users["analyst"]
    refresh_like = _create_token(user.id, user.role, __import__("datetime").timedelta(minutes=5), "access", 0)
    wrong_type = client.post(f"{API}/auth/login/mfa", json={"mfa_token": refresh_like, "code": _code(secret)})
    assert wrong_type.status_code == 401
    expired = _create_token(user.id, user.role, __import__("datetime").timedelta(seconds=-1), "mfa_challenge", 0)
    assert client.post(f"{API}/auth/login/mfa", json={"mfa_token": expired, "code": _code(secret)}).status_code == 401
    # A challenge minted before "sign out everywhere" (token_version bump) is refused.
    challenge = _login(client, test_password)["mfa_token"]
    assert decode_token(challenge)["type"] == "mfa_challenge"
    first = client.post(f"{API}/auth/login/mfa", json={"mfa_token": challenge, "code": _code(secret)}).json()["access_token"]
    assert client.post(f"{API}/auth/revoke-sessions", headers=_bearer(first)).status_code == 204
    assert client.post(f"{API}/auth/login/mfa", json={"mfa_token": challenge, "code": _code(secret, 1)}).status_code == 401


def test_a_changed_encryption_key_fails_closed_with_guidance(client, seeded_users, test_password, monkeypatch):
    _access, secret, _ = _enrol(client, test_password)
    challenge = _login(client, test_password)["mfa_token"]
    monkeypatch.setattr(get_settings(), "MFA_ENCRYPTION_KEY", "rotated-without-migrating")
    r = client.post(f"{API}/auth/login/mfa", json={"mfa_token": challenge, "code": _code(secret)})
    assert r.status_code == 401 and "administrator" in r.json()["detail"]


# --- turning it off, new recovery codes, administrator reset -------------------------------

def test_disable_needs_password_and_code(client, db, seeded_users, test_password):
    access, secret, _ = _enrol(client, test_password)
    url = f"{API}/auth/mfa/disable"
    assert client.post(url, json={"current_password": "nope-nope", "code": _code(secret)}, headers=_bearer(access)).status_code == 400
    assert client.post(url, json={"current_password": test_password, "code": "12345x"}, headers=_bearer(access)).status_code == 400
    assert client.post(url, json={"current_password": test_password, "code": _code(secret)}, headers=_bearer(access)).status_code == 204
    assert "access_token" in _login(client, test_password)
    assert db.query(MfaRecoveryCode).filter_by(user_id=seeded_users["analyst"].id).count() == 0
    assert db.query(AuditRecord).filter_by(action="auth.mfa_disabled", outcome="success").count() == 1


def test_new_recovery_codes_replace_the_old_ones(client, seeded_users, test_password):
    access, secret, old = _enrol(client, test_password)
    r = client.post(f"{API}/auth/mfa/recovery-codes", json={"current_password": test_password, "code": _code(secret)}, headers=_bearer(access))
    assert r.status_code == 200
    new = r.json()["recovery_codes"]
    assert not set(new) & set(old)
    assert client.post(f"{API}/auth/login/mfa", json={"mfa_token": _login(client, test_password)["mfa_token"], "code": old[1]}).status_code == 401
    assert client.post(f"{API}/auth/login/mfa", json={"mfa_token": _login(client, test_password)["mfa_token"], "code": new[1]}).status_code == 200


def test_administrator_can_reset_mfa_in_their_own_org_only(client, db, seeded_users, test_password, tokens, b_headers):
    _enrol(client, test_password)
    analyst = seeded_users["analyst"]
    assert client.delete(f"{API}/users/{analyst.id}/mfa", headers=b_headers).status_code == 404  # other org
    assert client.delete(f"{API}/users/{analyst.id}/mfa", headers=_bearer(tokens["viewer"])).status_code == 403
    assert client.delete(f"{API}/users/{analyst.id}/mfa", headers=_bearer(tokens["admin"])).status_code == 204
    assert "access_token" in _login(client, test_password)
    assert client.delete(f"{API}/users/{analyst.id}/mfa", headers=_bearer(tokens["admin"])).status_code == 404
    assert db.query(AuditRecord).filter_by(action="user.mfa_reset").count() == 1


def test_shared_demo_accounts_cannot_turn_on_mfa(client, db, org, monkeypatch, test_password):
    from app.core.demo import DEMO_ACCOUNTS
    from app.core.security import hash_password

    monkeypatch.setattr(get_settings(), "DEMO_MODE", True)
    name, role = next(iter(DEMO_ACCOUNTS.items()))
    db.add(User(organization_id=org.id, username=name, email=f"{name}@demo.example.com", display_name=name,
                password_hash=hash_password(test_password), role=role if role != "admin" else "administrator", is_active=True))
    db.commit()
    access = _login(client, test_password, name)["access_token"]
    r = client.post(f"{API}/auth/mfa/setup", json={"current_password": test_password}, headers=_bearer(access))
    assert r.status_code == 403


def test_code_check_does_constant_work_per_window():
    secret, now = b"k" * 20, time.time()
    step = mfa_service.current_step(now)
    assert mfa_service._matching_step(secret, mfa_service.totp(secret, step - 1), now) == step - 1


def test_user_list_shows_who_has_mfa_on(client, seeded_users, test_password, tokens):
    _enrol(client, test_password)
    users = {u["username"]: u for u in client.get(f"{API}/users", headers=_bearer(tokens["admin"])).json()}
    assert users["analyst"]["mfa_enabled"] is True
    assert users["viewer"]["mfa_enabled"] is False


def test_security_config_flags_a_missing_or_short_mfa_key():
    from app.core.config import Settings
    from app.core.security_config import evaluate

    base = {"SECRET_KEY": "x" * 48, "ENVIRONMENT": "production", "CORS_ALLOWED_ORIGINS": "https://aegis.example.org"}
    ids = lambda **kw: {f["id"] for f in evaluate(Settings(**{**base, **kw}))["findings"]}  # noqa: E731
    assert "mfa_key_derived_from_secret_key" in ids()
    assert "mfa_key_short" in ids(MFA_ENCRYPTION_KEY="short")
    assert not {"mfa_key_derived_from_secret_key", "mfa_key_short"} & ids(MFA_ENCRYPTION_KEY="k" * 43)
    assert evaluate(Settings(**base))["secrets_configured"]["mfa_encryption_key_set"] is False
