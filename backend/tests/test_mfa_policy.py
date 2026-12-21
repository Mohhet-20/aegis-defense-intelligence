"""Organization two-factor policy: roles that must use two-factor sign-in, the
enrolment-only session it produces, and the guards around changing it."""
from __future__ import annotations

from app.core.config import get_settings
from app.core.security import decode_token
from app.models.audit import AuditRecord
from app.models.organization import Organization
from app.services import security_policy_service
from tests.test_mfa import API, _bearer, _code, _enrol, _login

POLICY = f"{API}/organization/security-policy"


def _require(db, org, *roles):
    org.mfa_required_roles = ",".join(roles)
    db.commit()


def test_policy_is_empty_by_default_and_tokens_are_unrestricted(client, db, seeded_users, test_password):
    body = _login(client, test_password)
    assert body["mfa_enrolment_required"] is False
    assert "enrol" not in decode_token(body["access_token"])
    assert client.get(f"{API}/events", headers=_bearer(body["access_token"])).status_code == 200


def test_required_role_without_mfa_gets_an_enrolment_only_session(client, db, org, seeded_users, test_password):
    _require(db, org, "analyst")
    body = _login(client, test_password)
    assert body["mfa_enrolment_required"] is True
    token = body["access_token"]
    assert decode_token(token)["enrol"] is True
    # Everything except enrolment is closed, with a machine-readable marker for the client.
    denied = client.get(f"{API}/events", headers=_bearer(token))
    assert denied.status_code == 403 and denied.headers["X-Aegis-Mfa-Enrolment"] == "required"
    assert client.get(f"{API}/dashboard/summary", headers=_bearer(token)).status_code == 403
    assert client.post(f"{API}/auth/change-password", headers=_bearer(token),
                       json={"current_password": test_password, "new_password": "Another-Pass-2026!"}).status_code == 403
    me = client.get(f"{API}/auth/me", headers=_bearer(token))
    assert me.status_code == 200 and me.json()["mfa_enrolment_required"] is True
    assert client.get(f"{API}/auth/mfa", headers=_bearer(token)).status_code == 200
    # Other roles are unaffected.
    assert _login(client, test_password, "investigator")["mfa_enrolment_required"] is False


def test_enrolling_then_refreshing_lifts_the_restriction(client, db, org, seeded_users, test_password):
    _require(db, org, "analyst")
    body = _login(client, test_password)
    token, refresh = body["access_token"], body["refresh_token"]
    secret = client.post(f"{API}/auth/mfa/setup", json={"current_password": test_password}, headers=_bearer(token)).json()["secret"]
    assert client.post(f"{API}/auth/mfa/enable", json={"code": _code(secret)}, headers=_bearer(token)).status_code == 200
    fresh = client.post(f"{API}/auth/refresh", json={"refresh_token": refresh})
    assert fresh.status_code == 200 and fresh.json()["mfa_enrolment_required"] is False
    assert client.get(f"{API}/events", headers=_bearer(fresh.json()["access_token"])).status_code == 200
    # From now on the role's sign-in is the normal two-step one.
    assert _login(client, test_password)["mfa_required"] is True


def test_a_policy_change_reaches_existing_sessions_at_their_next_refresh(client, db, org, seeded_users, test_password):
    body = _login(client, test_password)
    assert client.get(f"{API}/events", headers=_bearer(body["access_token"])).status_code == 200
    _require(db, org, "analyst")
    fresh = client.post(f"{API}/auth/refresh", json={"refresh_token": body["refresh_token"]}).json()
    assert fresh["mfa_enrolment_required"] is True
    assert client.get(f"{API}/events", headers=_bearer(fresh["access_token"])).status_code == 403


def test_users_who_already_use_mfa_are_not_restricted(client, db, org, seeded_users, test_password):
    _enrol(client, test_password)
    _require(db, org, "analyst")
    challenge = _login(client, test_password)
    assert challenge["mfa_required"] is True


def test_shared_demo_accounts_are_exempt(client, db, org, seeded_users, test_password, monkeypatch):
    monkeypatch.setattr(get_settings(), "DEMO_MODE", True)
    _require(db, org, "analyst")
    assert _login(client, test_password)["mfa_enrolment_required"] is False


def test_administrators_set_the_policy_and_it_is_audited(client, db, org, seeded_users, test_password):
    admin_token, _secret, _codes = _enrol(client, test_password, "admin")
    r = client.put(POLICY, json={"mfa_required_roles": ["viewer", "administrator"]}, headers=_bearer(admin_token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["mfa_required_roles"] == ["administrator", "viewer"]  # stored in role order, not request order
    by_role = {c["role"]: c for c in body["coverage"]}
    assert by_role["administrator"] == {"role": "administrator", "required": True, "active_users": 1, "enrolled": 1}
    assert by_role["viewer"] == {"role": "viewer", "required": True, "active_users": 1, "enrolled": 0}
    assert by_role["analyst"]["required"] is False
    db.refresh(org)
    assert org.mfa_required_roles == "administrator,viewer"
    audit = db.query(AuditRecord).filter_by(action="org.security_policy_updated").one()
    assert audit.context_metadata["mfa_required_roles"] == {"before": [], "after": ["administrator", "viewer"]}
    # Saving the same policy again changes nothing and is not audited twice.
    client.put(POLICY, json={"mfa_required_roles": ["administrator", "viewer"]}, headers=_bearer(admin_token))
    assert db.query(AuditRecord).filter_by(action="org.security_policy_updated").count() == 1
    assert client.get(POLICY, headers=_bearer(admin_token)).json()["mfa_required_roles"] == ["administrator", "viewer"]


def test_an_administrator_without_mfa_cannot_require_it_of_their_own_role(client, db, org, seeded_users, test_password):
    token = _login(client, test_password, "admin")["access_token"]
    r = client.put(POLICY, json={"mfa_required_roles": ["administrator"]}, headers=_bearer(token))
    assert r.status_code == 409
    db.refresh(org)
    assert org.mfa_required_roles == ""
    # Requiring it of other roles is fine.
    assert client.put(POLICY, json={"mfa_required_roles": ["analyst"]}, headers=_bearer(token)).status_code == 200


def test_unknown_roles_are_rejected(client, db, org, seeded_users, test_password):
    token = _login(client, test_password, "admin")["access_token"]
    r = client.put(POLICY, json={"mfa_required_roles": ["superuser"]}, headers=_bearer(token))
    assert r.status_code == 422 and "superuser" in r.text


def test_only_user_managers_can_read_or_change_the_policy(client, seeded_users, test_password):
    token = _login(client, test_password, "analyst")["access_token"]
    assert client.get(POLICY, headers=_bearer(token)).status_code == 403
    assert client.put(POLICY, json={"mfa_required_roles": []}, headers=_bearer(token)).status_code == 403


def test_policy_is_per_organization(db, org, seeded_users):
    other = Organization(name="Other org")
    db.add(other)
    db.commit()
    security_policy_service.set_required_roles(db, other.id, ["analyst"])
    db.commit()
    assert security_policy_service.required_roles(db, org.id) == []
    assert security_policy_service.enrolment_required(db, seeded_users["analyst"]) is False


def test_every_enrolment_endpoint_still_exists_as_a_route():
    """A renamed handler would silently drop out of the allowlist and strand enrolling users."""
    from app.api.routes import auth

    for dotted in security_policy_service.ENROLMENT_ENDPOINTS:
        module, name = dotted.rsplit(".", 1)
        assert module == auth.__name__ and callable(getattr(auth, name, None)), dotted
        handler = getattr(auth, name)
        assert any(getattr(r, "endpoint", None) is handler for r in auth.router.routes), dotted
