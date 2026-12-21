"""Passkeys (WebAuthn) as a second sign-in factor, checked end to end with a software
authenticator that produces real P-256 signatures, so the server-side verification (origin, RP ID,
challenge, signature, counter) runs exactly as it does for a browser."""
from __future__ import annotations

import base64
import hashlib
import json
import os

import cbor2
import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

from app.core.config import get_settings
from app.models.audit import AuditRecord
from app.models.watchlist import Notification
from app.models.webauthn import WebAuthnCredential
from app.services import mfa_service, webauthn_service

API = "/api/v1"
ORIGIN = "http://localhost:5173"


def b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def unb64u(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


class SoftAuthenticator:
    """Just enough of a FIDO2 authenticator: one P-256 credential, attestation "none"."""

    def __init__(self, rp_id: str = "localhost", origin: str = ORIGIN):
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.cred_id = os.urandom(32)
        self.rp_id, self.origin, self.count = rp_id, origin, 0

    def _cose(self) -> bytes:
        n = self.key.public_key().public_numbers()
        return cbor2.dumps({1: 2, 3: -7, -1: 1, -2: n.x.to_bytes(32, "big"), -3: n.y.to_bytes(32, "big")})

    def _client_data(self, kind: str, challenge: str, origin: str | None) -> bytes:
        return json.dumps({"type": kind, "challenge": challenge, "origin": origin or self.origin,
                           "crossOrigin": False}).encode()

    def create(self, options: dict, origin: str | None = None) -> dict:
        assert options["rp"]["id"] == self.rp_id
        auth_data = (hashlib.sha256(self.rp_id.encode()).digest() + bytes([0x45]) + self.count.to_bytes(4, "big")
                     + bytes(16) + len(self.cred_id).to_bytes(2, "big") + self.cred_id + self._cose())
        att = cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": auth_data})
        return {"id": b64u(self.cred_id), "rawId": b64u(self.cred_id), "type": "public-key",
                "response": {"clientDataJSON": b64u(self._client_data("webauthn.create", options["challenge"], origin)),
                             "attestationObject": b64u(att), "transports": ["internal"]},
                "clientExtensionResults": {}}

    def get(self, options: dict, origin: str | None = None, count: int | None = None) -> dict:
        self.count = self.count + 1 if count is None else count
        auth_data = hashlib.sha256(self.rp_id.encode()).digest() + bytes([0x05]) + self.count.to_bytes(4, "big")
        client = self._client_data("webauthn.get", options["challenge"], origin)
        sig = self.key.sign(auth_data + hashlib.sha256(client).digest(), ec.ECDSA(hashes.SHA256()))
        return {"id": b64u(self.cred_id), "rawId": b64u(self.cred_id), "type": "public-key",
                "response": {"clientDataJSON": b64u(client), "authenticatorData": b64u(auth_data),
                             "signature": b64u(sig), "userHandle": None},
                "clientExtensionResults": {}}


H = {"Origin": ORIGIN}


def _bearer(token):
    return {"Authorization": f"Bearer {token}", **H}


def _login(client, password, username="analyst"):
    r = client.post(f"{API}/auth/login", json={"username_or_email": username, "password": password}, headers=H)
    assert r.status_code == 200, r.text
    return r.json()


def _enable_totp(client, password, username="analyst"):
    access = _login(client, password, username)["access_token"]
    secret = client.post(f"{API}/auth/mfa/setup", json={"current_password": password}, headers=_bearer(access)).json()["secret"]
    raw = base64.b32decode(secret + "=" * (-len(secret) % 8))
    r = client.post(f"{API}/auth/mfa/enable", json={"code": mfa_service.totp(raw, mfa_service.current_step() - 1)},
                    headers=_bearer(access))
    assert r.status_code == 200, r.text
    return access, raw


def _add_passkey(client, access, password, auth, name="Laptop"):
    o = client.post(f"{API}/auth/passkeys/options", json={"current_password": password}, headers=_bearer(access))
    assert o.status_code == 200, o.text
    body = o.json()
    r = client.post(f"{API}/auth/passkeys", headers=_bearer(access),
                    json={"challenge_id": body["challenge_id"], "credential": auth.create(body["options"]), "name": name})
    return r


def _passkey_sign_in(client, password, auth, username="analyst", **get_kwargs):
    challenge = _login(client, password, username)
    assert challenge["mfa_required"] and challenge["passkey"] is True
    o = client.post(f"{API}/auth/login/passkey/options", json={"mfa_token": challenge["mfa_token"]}, headers=H).json()
    cred = auth.get(o["options"], **get_kwargs)
    r = client.post(f"{API}/auth/login/passkey", headers=H,
                    json={"mfa_token": challenge["mfa_token"], "challenge_id": o["challenge_id"], "credential": cred})
    return r, challenge["mfa_token"], o["challenge_id"], cred


def test_a_passkey_needs_the_authenticator_app_first(client, seeded_users, test_password):
    access = _login(client, test_password)["access_token"]
    r = client.post(f"{API}/auth/passkeys/options", json={"current_password": test_password}, headers=_bearer(access))
    assert r.status_code == 409 and "authenticator app first" in r.json()["detail"]


def test_add_a_passkey_and_sign_in_with_it(client, db, seeded_users, test_password):
    access, _ = _enable_totp(client, test_password)
    auth = SoftAuthenticator()
    r = _add_passkey(client, access, test_password, auth)
    assert r.status_code == 201, r.text
    assert r.json()["name"] == "Laptop" and r.json()["last_used_at"] is None
    assert client.get(f"{API}/auth/mfa", headers=_bearer(access)).json()["passkeys"] == 1

    r, *_ = _passkey_sign_in(client, test_password, auth)
    assert r.status_code == 200, r.text
    me = client.get(f"{API}/auth/me", headers=_bearer(r.json()["access_token"]))
    assert me.status_code == 200 and me.json()["username"] == "analyst"

    db.expire_all()
    stored = db.query(WebAuthnCredential).one()
    assert stored.sign_count == 1 and stored.last_used_at is not None
    login = db.query(AuditRecord).filter_by(action="auth.login", outcome="success").order_by(AuditRecord.created_at.desc()).first()
    assert login.context_metadata["mfa"] == "passkey"
    assert db.query(AuditRecord).filter_by(action="auth.passkey_added").count() == 1
    notes = [n.title for n in db.query(Notification).filter_by(user_id=seeded_users["analyst"].id)]
    assert "A passkey was added to your account" in notes


def test_the_authenticator_code_still_works_alongside(client, seeded_users, test_password):
    access, raw = _enable_totp(client, test_password)
    _add_passkey(client, access, test_password, SoftAuthenticator())
    challenge = _login(client, test_password)
    r = client.post(f"{API}/auth/login/mfa", headers=H,
                    json={"mfa_token": challenge["mfa_token"], "code": mfa_service.totp(raw, mfa_service.current_step())})
    assert r.status_code == 200, r.text


def test_a_replayed_answer_is_refused_and_counts_as_a_failure(client, db, seeded_users, test_password):
    access, _ = _enable_totp(client, test_password)
    auth = SoftAuthenticator()
    _add_passkey(client, access, test_password, auth)
    ok, mfa_token, challenge_id, cred = _passkey_sign_in(client, test_password, auth)
    assert ok.status_code == 200
    again = client.post(f"{API}/auth/login/passkey", headers=H,
                        json={"mfa_token": mfa_token, "challenge_id": challenge_id, "credential": cred})
    assert again.status_code == 401 and again.json()["detail"] == "The passkey was not accepted"
    db.expire_all()
    assert seeded_users["analyst"].failed_login_attempts == 1
    denied = db.query(AuditRecord).filter_by(action="auth.login", outcome="denied").all()
    assert [d.context_metadata["reason"] for d in denied] == ["invalid_passkey"]


@pytest.mark.parametrize("tamper", ["origin", "counter", "other_key"])
def test_forged_or_cloned_answers_are_refused(client, seeded_users, test_password, tamper):
    access, _ = _enable_totp(client, test_password)
    auth = SoftAuthenticator()
    _add_passkey(client, access, test_password, auth)
    assert _passkey_sign_in(client, test_password, auth, count=5)[0].status_code == 200
    if tamper == "origin":
        r = _passkey_sign_in(client, test_password, auth, origin="https://phishing.example")[0]
    elif tamper == "counter":  # a counter going backwards means a cloned authenticator
        r = _passkey_sign_in(client, test_password, auth, count=3)[0]
    else:  # same credential id, signed with a different private key
        auth.key = ec.generate_private_key(ec.SECP256R1())
        r = _passkey_sign_in(client, test_password, auth)[0]
    assert r.status_code == 401


def test_someone_elses_passkey_does_not_sign_you_in(client, seeded_users, test_password):
    access_a, _ = _enable_totp(client, test_password, "analyst")
    access_b, _ = _enable_totp(client, test_password, "investigator")
    auth_a, auth_b = SoftAuthenticator(), SoftAuthenticator()
    _add_passkey(client, access_a, test_password, auth_a)
    _add_passkey(client, access_b, test_password, auth_b)
    # The investigator's passkey answering the analyst's challenge.
    challenge = _login(client, test_password, "analyst")
    o = client.post(f"{API}/auth/login/passkey/options", json={"mfa_token": challenge["mfa_token"]}, headers=H).json()
    r = client.post(f"{API}/auth/login/passkey", headers=H, json={
        "mfa_token": challenge["mfa_token"], "challenge_id": o["challenge_id"], "credential": auth_b.get(o["options"])})
    assert r.status_code == 401
    # Nor can one person rename or remove another's passkey.
    theirs = client.get(f"{API}/auth/passkeys", headers=_bearer(access_b)).json()[0]["id"]
    assert client.patch(f"{API}/auth/passkeys/{theirs}", json={"name": "x"}, headers=_bearer(access_a)).status_code == 404
    assert client.post(f"{API}/auth/passkeys/{theirs}/remove", json={"current_password": test_password},
                       headers=_bearer(access_a)).status_code == 404


def test_registration_checks_origin_challenge_and_duplicates(client, seeded_users, test_password):
    access, _ = _enable_totp(client, test_password)
    auth = SoftAuthenticator()
    o = client.post(f"{API}/auth/passkeys/options", json={"current_password": test_password}, headers=_bearer(access)).json()
    wrong_origin = client.post(f"{API}/auth/passkeys", headers=_bearer(access), json={
        "challenge_id": o["challenge_id"], "credential": auth.create(o["options"], origin="https://evil.example"), "name": "x"})
    assert wrong_origin.status_code == 400
    reused = client.post(f"{API}/auth/passkeys", headers=_bearer(access), json={
        "challenge_id": o["challenge_id"], "credential": auth.create(o["options"]), "name": "x"})
    assert reused.status_code == 400 and "expired" in reused.json()["detail"]
    assert _add_passkey(client, access, test_password, auth).status_code == 201
    assert _add_passkey(client, access, test_password, auth).status_code == 400  # same authenticator twice
    wrong_pw = client.post(f"{API}/auth/passkeys/options", json={"current_password": "nope-nope-1A!"}, headers=_bearer(access))
    assert wrong_pw.status_code == 400


def test_rename_and_remove(client, db, seeded_users, test_password):
    access, _ = _enable_totp(client, test_password)
    pk = _add_passkey(client, access, test_password, SoftAuthenticator()).json()
    r = client.patch(f"{API}/auth/passkeys/{pk['id']}", json={"name": "  Work   laptop "}, headers=_bearer(access))
    assert r.json()["name"] == "Work laptop"
    bad = client.post(f"{API}/auth/passkeys/{pk['id']}/remove", json={"current_password": "wrong-pass-1A!"}, headers=_bearer(access))
    assert bad.status_code == 400
    ok = client.post(f"{API}/auth/passkeys/{pk['id']}/remove", json={"current_password": test_password}, headers=_bearer(access))
    assert ok.status_code == 204
    assert client.get(f"{API}/auth/passkeys", headers=_bearer(access)).json() == []
    assert _login(client, test_password)["passkey"] is False
    assert db.query(AuditRecord).filter_by(action="auth.passkey_removed", outcome="success").count() == 1
    assert db.query(AuditRecord).filter_by(action="auth.passkey_removed", outcome="denied").count() == 1


def test_turning_two_factor_off_removes_passkeys(client, db, seeded_users, tokens, auth_header, test_password):
    access, _ = _enable_totp(client, test_password)
    _add_passkey(client, access, test_password, SoftAuthenticator())
    analyst = seeded_users["analyst"]
    assert client.delete(f"{API}/users/{analyst.id}/mfa", headers=auth_header(tokens, "admin")).status_code == 204
    db.expire_all()
    assert db.query(WebAuthnCredential).count() == 0


def test_at_most_ten_passkeys(client, seeded_users, test_password):
    access, _ = _enable_totp(client, test_password)
    for i in range(webauthn_service.MAX_PASSKEYS_PER_USER):
        assert _add_passkey(client, access, test_password, SoftAuthenticator(), name=f"Key {i}").status_code == 201
    r = client.post(f"{API}/auth/passkeys/options", json={"current_password": test_password}, headers=_bearer(access))
    assert r.status_code == 409 and "at most 10" in r.json()["detail"]


def test_relying_party_rules(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "WEBAUTHN_RP_ID", "")
    assert webauthn_service.relying_party("http://localhost:5173").id == "localhost"
    with pytest.raises(webauthn_service.NotConfigured, match="IP address"):
        webauthn_service.relying_party("http://127.0.0.1:8000")
    with pytest.raises(webauthn_service.NotConfigured):
        webauthn_service.relying_party(None)
    monkeypatch.setattr(s, "ENVIRONMENT", "production")
    with pytest.raises(webauthn_service.NotConfigured, match="WEBAUTHN_RP_ID"):
        webauthn_service.relying_party("https://aegis.example.org")
    monkeypatch.setattr(s, "WEBAUTHN_RP_ID", "aegis.example.org")
    rp = webauthn_service.relying_party("https://phishing.example")  # the Origin header is ignored once configured
    assert rp.id == "aegis.example.org" and rp.origins == ("https://aegis.example.org",)
    monkeypatch.setattr(s, "WEBAUTHN_ORIGINS", "https://aegis.example.org, https://ops.aegis.example.org/")
    assert webauthn_service.relying_party(None).origins == ("https://aegis.example.org", "https://ops.aegis.example.org")
