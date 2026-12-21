"""Saved views: personal named filter sets for the investigations list."""
from __future__ import annotations

from app.services.saved_view_service import MAX_PER_PAGE

API = "/api/v1"


def _save(client, h, name="Urgent open", query="?status=open&priority=urgent", page="investigations"):
    return client.post(f"{API}/saved-views", json={"page": page, "name": name, "query": query}, headers=h)


def test_save_list_and_delete(client, tokens, auth_header):
    h = auth_header(tokens, "viewer")  # personal, so viewers may keep views too
    r = _save(client, h)
    assert r.status_code == 201, r.text
    view = r.json()
    assert view["query"] == "priority=urgent&status=open"  # normalised: sorted, no '?'
    assert [v["name"] for v in client.get(f"{API}/saved-views?page=investigations", headers=h).json()] == ["Urgent open"]
    assert client.delete(f"{API}/saved-views/{view['id']}", headers=h).status_code == 204
    assert client.get(f"{API}/saved-views?page=investigations", headers=h).json() == []


def test_same_name_replaces_the_view(client, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    a = _save(client, h).json()
    b = _save(client, h, name="urgent  OPEN", query="show=following").json()
    assert a["id"] == b["id"] and b["query"] == "show=following" and b["name"] == "urgent OPEN"
    assert len(client.get(f"{API}/saved-views?page=investigations", headers=h).json()) == 1


def test_views_are_private(client, tokens, auth_header):
    mine = _save(client, auth_header(tokens, "analyst")).json()
    other = auth_header(tokens, "investigator")
    assert client.get(f"{API}/saved-views?page=investigations", headers=other).json() == []
    assert client.delete(f"{API}/saved-views/{mine['id']}", headers=other).status_code == 404


def test_only_known_pages_and_filters(client, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    assert _save(client, h, query="status=open&evil=1").status_code == 422
    assert _save(client, h, page="events").status_code == 422
    assert _save(client, h, name="   ").status_code == 422
    assert _save(client, h, query="q=" + "x" * 201).status_code == 422
    assert client.get(f"{API}/saved-views?page=nope", headers=h).status_code == 422
    assert _save(client, h, name="Everything", query="").json()["query"] == ""


def test_limit_per_page(client, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    for i in range(MAX_PER_PAGE):
        assert _save(client, h, name=f"v{i}").status_code == 201
    assert _save(client, h, name="one more").status_code == 409
    assert _save(client, h, name="v3", query="status=closed").status_code == 201  # replacing is still allowed


def test_requires_sign_in(client):
    assert client.get(f"{API}/saved-views?page=investigations").status_code == 401
