"""Refresh-token rotation, reuse detection and per-device sessions (app/services/auth_session_service.py)."""
from __future__ import annotations

import jwt
import pytest

from app.core.config import get_settings
from app.core.security import _create_token, decode_token
from app.models.audit import AuditRecord
from app.models.auth_session import AuthSession, RefreshToken

API = "/api/v1"


def _login(client, password, username="analyst", ua="pytest-browser/1.0"):
    r = client.post(f"{API}/auth/login", json={"username_or_email": username, "password": password}, headers={"User-Agent": ua})
    assert r.status_code == 200, r.text
    return r.json()


def _refresh(client, token):
    return client.post(f"{API}/auth/refresh", json={"refresh_token": token})


def _bearer(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def no_grace(monkeypatch):
    monkeypatch.setattr(get_settings(), "REFRESH_REUSE_GRACE_SECONDS", 0)


def test_tokens_carry_session_and_token_ids(client, seeded_users, test_password):
    t = _login(client, test_password)
    access, refresh = decode_token(t["access_token"]), decode_token(t["refresh_token"])
    assert refresh["sid"] == access["sid"] and refresh["jti"]
    assert "jti" not in access


def test_refresh_rotates_and_a_used_token_is_single_use(client, db, seeded_users, test_password, no_grace):
    t = _login(client, test_password)
    first = _refresh(client, t["refresh_token"])
    assert first.status_code == 200
    second_refresh = first.json()["refresh_token"]
    assert second_refresh != t["refresh_token"]
    assert decode_token(second_refresh)["sid"] == decode_token(t["refresh_token"])["sid"]  # same session
    # the successor keeps working; the original does not
    third = _refresh(client, second_refresh)
    assert third.status_code == 200


def test_reuse_of_a_used_refresh_token_revokes_the_whole_session(client, db, seeded_users, test_password, no_grace):
    t = _login(client, test_password)
    stolen = t["refresh_token"]
    legit = _refresh(client, stolen).json()             # the real client rotates first
    replay = _refresh(client, stolen)                   # an attacker replays the copied token
    assert replay.status_code == 401 and replay.json()["detail"] == "Session has been revoked"
    # Everything in that session is now dead -- including the legitimate client's newer tokens.
    assert _refresh(client, legit["refresh_token"]).status_code == 401
    assert client.get(f"{API}/auth/me", headers=_bearer(legit["access_token"])).status_code == 401
    sid = decode_token(stolen)["sid"]
    db.expire_all()
    session = db.get(AuthSession, sid)
    assert session.revoked_reason == "refresh_token_reuse"
    audit = db.query(AuditRecord).filter_by(action="auth.refresh_reuse_detected", target_id=sid).one()
    assert audit.outcome == "denied"


def test_reuse_within_the_grace_window_is_treated_as_concurrent_tabs(client, seeded_users, test_password, monkeypatch):
    monkeypatch.setattr(get_settings(), "REFRESH_REUSE_GRACE_SECONDS", 30)
    t = _login(client, test_password)
    a = _refresh(client, t["refresh_token"])
    b = _refresh(client, t["refresh_token"])            # second tab, same cookie, a moment later
    assert a.status_code == 200 and b.status_code == 200
    assert a.json()["refresh_token"] != b.json()["refresh_token"]
    for pair in (a.json(), b.json()):
        assert client.get(f"{API}/auth/me", headers=_bearer(pair["access_token"])).status_code == 200


def test_reuse_detection_does_not_touch_other_sessions(client, seeded_users, test_password, no_grace):
    laptop, phone = _login(client, test_password, ua="laptop"), _login(client, test_password, ua="phone")
    _refresh(client, laptop["refresh_token"])
    assert _refresh(client, laptop["refresh_token"]).status_code == 401  # laptop session revoked
    assert client.get(f"{API}/auth/me", headers=_bearer(phone["access_token"])).status_code == 200
    assert _refresh(client, phone["refresh_token"]).status_code == 200


def test_refresh_tokens_from_before_rotation_are_refused(client, seeded_users, test_password):
    user = seeded_users["analyst"]
    legacy = _create_token(user.id, user.role, __import__("datetime").timedelta(minutes=5), "refresh", user.token_version or 0)
    r = _refresh(client, legacy)
    assert r.status_code == 401 and "sign in again" in r.json()["detail"]


def test_a_forged_jti_or_someone_elses_session_is_refused(client, db, seeded_users, test_password):
    mine = decode_token(_login(client, test_password, "analyst")["refresh_token"])
    theirs = decode_token(_login(client, test_password, "viewer")["refresh_token"])
    user = seeded_users["analyst"]
    from datetime import timedelta
    forged = _create_token(user.id, user.role, timedelta(minutes=5), "refresh", user.token_version or 0,
                           {"sid": theirs["sid"], "jti": theirs["jti"]})
    assert _refresh(client, forged).status_code == 401
    unknown = _create_token(user.id, user.role, timedelta(minutes=5), "refresh", user.token_version or 0,
                            {"sid": mine["sid"], "jti": "00000000-0000-0000-0000-000000000000"})
    assert _refresh(client, unknown).status_code == 401


def test_logout_ends_the_session_on_the_server(client, db, seeded_users, test_password):
    keep, leave = _login(client, test_password), _login(client, test_password)
    r = client.post(f"{API}/auth/logout", json={"refresh_token": leave["refresh_token"]})
    assert r.status_code == 204
    assert _refresh(client, leave["refresh_token"]).status_code == 401
    assert client.get(f"{API}/auth/me", headers=_bearer(leave["access_token"])).status_code == 401
    assert client.get(f"{API}/auth/me", headers=_bearer(keep["access_token"])).status_code == 200
    assert db.query(AuditRecord).filter_by(action="auth.logout").count() == 1
    # logging out twice, or with garbage, is still a quiet 204
    assert client.post(f"{API}/auth/logout", json={"refresh_token": leave["refresh_token"]}).status_code == 204
    assert client.post(f"{API}/auth/logout", json={"refresh_token": "not-a-token"}).status_code == 204
    assert client.post(f"{API}/auth/logout").status_code == 204


def test_cookie_mode_rotates_the_cookie_and_logout_revokes_it(client, seeded_users, test_password):
    cookie_mode = {"X-Session-Mode": "cookie"}
    r = client.post(f"{API}/auth/login", json={"username_or_email": "analyst", "password": test_password}, headers=cookie_mode)
    assert r.json()["refresh_token"] is None
    first_cookie = client.cookies.get("aegis_refresh")
    r = client.post(f"{API}/auth/refresh", headers=cookie_mode)
    assert r.status_code == 200 and r.json()["refresh_token"] is None
    assert client.cookies.get("aegis_refresh") != first_cookie
    access = r.json()["access_token"]
    assert client.post(f"{API}/auth/logout", headers=cookie_mode).status_code == 204
    assert client.get(f"{API}/auth/me", headers=_bearer(access)).status_code == 401


def test_list_and_revoke_own_sessions(client, db, seeded_users, test_password):
    laptop = _login(client, test_password, ua="Mozilla/5.0 laptop")
    phone = _login(client, test_password, ua="Mozilla/5.0 phone")
    listed = client.get(f"{API}/auth/sessions", headers=_bearer(laptop["access_token"]))
    assert listed.status_code == 200
    body = listed.json()
    assert len(body) == 2
    assert {s["user_agent"] for s in body} == {"Mozilla/5.0 laptop", "Mozilla/5.0 phone"}
    assert [s["current"] for s in body if s["user_agent"].endswith("laptop")] == [True]
    assert all("token" not in k for s in body for k in s)            # no token material

    phone_sid = decode_token(phone["access_token"])["sid"]
    r = client.delete(f"{API}/auth/sessions/{phone_sid}", headers=_bearer(laptop["access_token"]))
    assert r.status_code == 204
    assert client.get(f"{API}/auth/me", headers=_bearer(phone["access_token"])).status_code == 401
    assert _refresh(client, phone["refresh_token"]).status_code == 401
    assert len(client.get(f"{API}/auth/sessions", headers=_bearer(laptop["access_token"])).json()) == 1
    assert client.delete(f"{API}/auth/sessions/{phone_sid}", headers=_bearer(laptop["access_token"])).status_code == 404


def test_sessions_of_other_users_are_invisible_and_cannot_be_revoked(client, seeded_users, test_password):
    analyst = _login(client, test_password, "analyst")
    admin = _login(client, test_password, "admin")
    admin_sid = decode_token(admin["access_token"])["sid"]
    assert all(s["id"] != admin_sid for s in client.get(f"{API}/auth/sessions", headers=_bearer(analyst["access_token"])).json())
    assert client.delete(f"{API}/auth/sessions/{admin_sid}", headers=_bearer(analyst["access_token"])).status_code == 404
    assert client.get(f"{API}/auth/me", headers=_bearer(admin["access_token"])).status_code == 200


def test_password_change_marks_every_old_session_revoked(client, db, seeded_users, test_password):
    old = _login(client, test_password)
    other = _login(client, test_password)
    r = client.post(f"{API}/auth/change-password", headers=_bearer(old["access_token"]),
                    json={"current_password": test_password, "new_password": "An0ther-Long-Passw0rd!"})  # pragma: allowlist secret (test-only password)
    assert r.status_code == 200, r.text
    fresh = r.json()
    sessions = client.get(f"{API}/auth/sessions", headers=_bearer(fresh["access_token"])).json()
    assert [s["current"] for s in sessions] == [True]               # only the new session is live
    assert client.get(f"{API}/auth/me", headers=_bearer(other["access_token"])).status_code == 401


def test_revoke_sessions_everywhere_marks_sessions_revoked(client, db, seeded_users, test_password):
    a, b = _login(client, test_password), _login(client, test_password)
    assert client.post(f"{API}/auth/revoke-sessions", headers=_bearer(a["access_token"])).status_code == 204
    db.expire_all()
    rows = db.query(AuthSession).filter_by(user_id=seeded_users["analyst"].id).all()
    assert rows and all(s.revoked_reason == "all_sessions_revoked" for s in rows)
    assert _refresh(client, b["refresh_token"]).status_code == 401


def test_expired_session_refuses_refresh_and_old_rows_are_purged(client, db, seeded_users, test_password):
    from datetime import datetime, timedelta, timezone
    t = _login(client, test_password)
    sid = decode_token(t["refresh_token"])["sid"]
    db.query(AuthSession).filter_by(id=sid).update({"expires_at": datetime.now(timezone.utc) - timedelta(days=2)})
    db.commit()
    assert _refresh(client, t["refresh_token"]).status_code == 401
    assert client.get(f"{API}/auth/me", headers=_bearer(t["access_token"])).status_code == 401
    _login(client, test_password)                                     # the next sign-in purges it
    db.expire_all()
    assert db.get(AuthSession, sid) is None
    assert db.query(RefreshToken).filter_by(session_id=sid).count() == 0


def test_demo_accounts_cannot_list_or_revoke_shared_sessions(client, seeded_users, test_password, monkeypatch):
    t = _login(client, test_password)
    monkeypatch.setattr(get_settings(), "DEMO_MODE", True)
    assert client.get(f"{API}/auth/sessions", headers=_bearer(t["access_token"])).status_code == 403
    sid = decode_token(t["access_token"])["sid"]
    assert client.delete(f"{API}/auth/sessions/{sid}", headers=_bearer(t["access_token"])).status_code == 403


def test_refresh_token_signature_is_still_required(client, seeded_users, test_password):
    claims = decode_token(_login(client, test_password)["refresh_token"])
    tampered = jwt.encode({**claims, "sub": seeded_users["admin"].id}, "not-the-key", algorithm="HS256")
    assert _refresh(client, tampered).status_code == 401
