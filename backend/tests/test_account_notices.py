"""Account-security notices: a sign-in from a browser the account has not used, recovery-code
sign-in, password change and reset, two-factor turned off, administrator sign-out and a replayed
refresh token each leave the user an in-app notification that links to My Account."""
from __future__ import annotations

import base64

import pytest

from app.core.config import get_settings
from app.models.watchlist import Notification
from app.services import mfa_service
from app.services.account_notice_service import describe_device

API = "/api/v1"
CHROME_WIN = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0 Safari/537.36"
CHROME_WIN_NEWER = CHROME_WIN.replace("Chrome/141.0", "Chrome/142.0")
FIREFOX_MAC = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14.5; rv:133.0) Gecko/20100101 Firefox/133.0"


def _login(client, password, ua=CHROME_WIN, username="analyst"):
    r = client.post(f"{API}/auth/login", json={"username_or_email": username, "password": password},
                    headers={"User-Agent": ua})
    assert r.status_code == 200, r.text
    return r.json()


def _notices(db, user, kind_prefix="security_"):
    db.expire_all()
    return [n for n in db.query(Notification).filter_by(user_id=user.id).order_by(Notification.created_at)
            if n.kind.startswith(kind_prefix)]


def _bearer(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.parametrize("ua,expected", [
    (CHROME_WIN, "Chrome on Windows"),
    ("Mozilla/5.0 (Windows NT 10.0) AppleWebKit/537.36 Chrome/141.0 Safari/537.36 Edg/141.0", "Edge on Windows"),
    (FIREFOX_MAC, "Firefox on macOS"),
    ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Version/18.0 Mobile Safari/604.1", "Safari on iOS"),
    ("Mozilla/5.0 (Linux; Android 15) AppleWebKit/537.36 Chrome/141.0 Mobile Safari/537.36", "Chrome on Android"),
    ("curl/8.9", "a client that did not identify itself"),
    (None, "a client that did not identify itself"),
])
def test_device_description(ua, expected):
    assert describe_device(ua) == expected


def test_new_browser_raises_a_notice_and_a_known_one_does_not(client, db, seeded_users, test_password):
    user = seeded_users["analyst"]
    _login(client, test_password)                              # first sign-in on record: nothing to compare
    assert _notices(db, user) == []
    _login(client, test_password, CHROME_WIN_NEWER)            # browser updated: same family, no alarm
    assert _notices(db, user) == []
    _login(client, test_password, FIREFOX_MAC)
    notes = _notices(db, user)
    assert [n.title for n in notes] == ["New sign-in to your account"]
    assert notes[0].kind == "security_new_sign_in" and notes[0].link == "/account"
    assert notes[0].body.startswith("From Firefox on macOS.")
    _login(client, test_password, FIREFOX_MAC)                 # now known
    assert len(_notices(db, user)) == 1


def test_a_failed_sign_in_leaves_no_notice(client, db, seeded_users, test_password):
    user = seeded_users["analyst"]
    _login(client, test_password)
    r = client.post(f"{API}/auth/login", json={"username_or_email": "analyst", "password": "wrong-password-1A!"},
                    headers={"User-Agent": FIREFOX_MAC})
    assert r.status_code == 401
    assert _notices(db, user) == []


def test_recovery_code_sign_in_says_how_many_are_left(client, db, seeded_users, test_password):
    user = seeded_users["analyst"]
    access = _login(client, test_password)["access_token"]
    secret = client.post(f"{API}/auth/mfa/setup", json={"current_password": test_password}, headers=_bearer(access)).json()["secret"]
    raw = base64.b32decode(secret + "=" * (-len(secret) % 8))
    enable = client.post(f"{API}/auth/mfa/enable", json={"code": mfa_service.totp(raw, mfa_service.current_step() - 1)},
                         headers=_bearer(access))
    codes = enable.json()["recovery_codes"]
    challenge = _login(client, test_password)["mfa_token"]
    r = client.post(f"{API}/auth/login/mfa", json={"mfa_token": challenge, "code": codes[0]}, headers={"User-Agent": CHROME_WIN})
    assert r.status_code == 200, r.text
    notes = _notices(db, user, "security_recovery")
    assert [n.title for n in notes] == ["A recovery code was used to sign in"]
    assert notes[0].body.startswith(f"{len(codes) - 1} recovery codes left.")


def test_password_change_and_admin_actions(client, db, seeded_users, tokens, auth_header, test_password):
    analyst = seeded_users["analyst"]
    t = _login(client, test_password)
    r = client.post(f"{API}/auth/change-password", headers=_bearer(t["access_token"]),
                    json={"current_password": test_password, "new_password": "Another-Strong-Pass-42"})
    assert r.status_code == 200, r.text
    assert client.post(f"{API}/users/{analyst.id}/reset-password", headers=auth_header(tokens, "admin"),
                       json={"new_password": "Admin-Chosen-Pass-77"}).status_code == 204
    assert client.post(f"{API}/users/{analyst.id}/revoke-sessions", headers=auth_header(tokens, "admin")).status_code == 204
    assert [n.title for n in _notices(db, analyst)] == [
        "New sign-in to your account",  # the tokens fixture signed in first, from the test client
        "Your password was changed",
        "An administrator reset your password",
        "An administrator signed you out everywhere",
    ]


def test_a_refused_password_change_leaves_no_notice(client, db, seeded_users, test_password):
    t = _login(client, test_password)
    r = client.post(f"{API}/auth/change-password", headers=_bearer(t["access_token"]),
                    json={"current_password": "not-the-password-1A!", "new_password": "Another-Strong-Pass-42"})
    assert r.status_code == 400
    assert _notices(db, seeded_users["analyst"]) == []


def test_replayed_refresh_token_is_reported(client, db, seeded_users, test_password, monkeypatch):
    monkeypatch.setattr(get_settings(), "REFRESH_REUSE_GRACE_SECONDS", 0)
    t = _login(client, test_password, FIREFOX_MAC)
    stolen = t["refresh_token"]
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": stolen}).status_code == 200
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": stolen}).status_code == 401
    notes = _notices(db, seeded_users["analyst"], "security_token_reuse")
    assert len(notes) == 1 and "session on Firefox on macOS" in notes[0].body


def test_notices_are_private_and_show_in_the_bell(client, db, seeded_users, tokens, auth_header, test_password):
    _login(client, test_password, FIREFOX_MAC)  # the tokens fixture signed in first, from the test client
    mine = client.get(f"{API}/notifications", headers=auth_header(tokens, "analyst")).json()
    assert [n["title"] for n in mine] == ["New sign-in to your account"]
    assert client.get(f"{API}/notifications", headers=auth_header(tokens, "viewer")).json() == []


def test_demo_accounts_get_no_notices(client, db, seeded_users, test_password, monkeypatch):
    from app.services import account_notice_service
    monkeypatch.setattr(account_notice_service, "is_protected_demo_account", lambda username: username == "analyst")
    _login(client, test_password)
    _login(client, test_password, FIREFOX_MAC)
    assert _notices(db, seeded_users["analyst"]) == []
