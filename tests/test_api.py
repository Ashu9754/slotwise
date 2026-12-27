import csv
import io

import pytest

from app.ai.llm import FakeLLM
from app.models import Guest, Membership

CREDENTIALS = {"email": "desk@lotus.test", "password": "correct horse battery",
               "org_id": 1}


def test_sign_in_and_use_the_token(client):
    token = client.post("/api/sessions", json=CREDENTIALS).json()["token"]
    answer = client.get("/api/guests",
                        headers={"Authorization": f"Bearer {token}"})
    assert answer.status_code == 200


@pytest.mark.parametrize("change", [
    {"password": "wrong"}, {"email": "nobody@lotus.test"}, {"org_id": 2}])
def test_every_failed_sign_in_looks_the_same(client, change):
    answer = client.post("/api/sessions", json=CREDENTIALS | change)
    assert answer.status_code == 401
    assert answer.json()["error"]["message"] == "Email or password is incorrect."


# region: matrix-test
OWNER, DESK, HOST = 1, 2, 3
GUEST = {"name": "New", "phone": "+12025550150"}
SLOT = {"name": "SQL", "starts_on": "2027-02-01", "capacity": 10, "price_paise": 0}


@pytest.mark.parametrize("method, path, body, allowed", [
    ("GET", "/api/guests", None, {OWNER, DESK, HOST}),
    ("POST", "/api/guests", GUEST, {OWNER, DESK}),
    ("GET", "/api/guests.csv", None, {OWNER}),
    ("POST", "/api/slots", SLOT, {OWNER}),
    ("GET", "/api/audit", None, {OWNER}),
])
@pytest.mark.parametrize("user", [OWNER, DESK, HOST])
def test_permission_matrix(client, as_user, method, path, body, allowed, user):
    answer = client.request(method, path, json=body, headers=as_user(user))
    assert (answer.status_code < 400) == (user in allowed)
    if user not in allowed:
        assert answer.status_code == 403
# endregion


def test_removed_member_loses_access_at_once(client, session, as_user):
    headers = as_user(2)
    assert client.get("/api/guests", headers=headers).status_code == 200
    session.query(Membership).filter_by(user_id=2).delete()
    session.commit()
    assert client.get("/api/guests", headers=headers).status_code == 401


@pytest.mark.parametrize("header", ["", "Bearer", "Bearer x", "Bearer 1.1.9.é"])
def test_bad_tokens_are_401(client, header):
    answer = client.get("/api/guests",
                        headers={"Authorization": header.encode("utf-8")})
    assert answer.status_code == 401


# region: paging-test
def test_paging_visits_every_guest_once(client, session, as_user):
    session.add_all(Guest(org_id=1, name=f"S{i}", phone=f"+120255501{i + 20:02}")
                    for i in range(60))
    session.commit()
    seen, cursor = [], None
    while True:
        params = {"limit": 7} | ({"cursor": cursor} if cursor else {})
        data = client.get("/api/guests", params=params,
                          headers=as_user(2)).json()
        seen += [item["id"] for item in data["items"]]
        cursor = data["next_cursor"]
        if cursor is None:
            break
    assert len(seen) == len(set(seen)) == 63
# endregion


def test_bad_cursor_is_a_clean_422(client, as_user):
    answer = client.get("/api/guests?cursor=junk", headers=as_user(2))
    assert answer.status_code == 422


def test_unknown_fields_are_rejected(client, as_user):
    answer = client.post("/api/guests", json=GUEST | {"org_id": 2},
                         headers=as_user(2))
    assert answer.status_code == 422


def test_csv_cannot_carry_a_formula(client, session, as_user):
    session.add(Guest(org_id=1, name='=HYPERLINK("http://evil")',
                        phone="+12025550152"))
    session.commit()
    text = client.get("/api/guests.csv", headers=as_user(1)).text
    names = [row["name"] for row in csv.DictReader(io.StringIO(text))]
    assert '\'=HYPERLINK("http://evil")' in names
    assert "Kabir Shah" not in names  # belongs to the other business


def test_whole_journey(client, as_user):
    desk, host, owner = as_user(2), as_user(3), as_user(1)
    seat = client.post("/api/slots/1/bookings", json={"guest_id": 1},
                       headers=desk).json()["id"]
    paid = client.post(f"/api/bookings/{seat}/payments",
                       json={"amount_paise": 500_000, "method": "upi"},
                       headers=desk | {"Idempotency-Key": "journey-1"})
    assert paid.status_code == 201
    for day in range(4, 10):
        status = "arrived" if day < 6 else "missed"
        marked = client.put("/api/slots/1/visits", headers=host, json={
            "held_on": f"2027-01-{day:02}", "marks": {seat: status}})
        assert marked.json() == {"saved": 1}
    risk = client.get("/api/guests/missing", headers=host).json()
    assert risk == [{"guest_id": 1, "name": "Asha Verma", "rate": 0.33,
                     "held": 6}]
    actions = [row["action"] for row in
               client.get("/api/audit", headers=owner).json()]
    assert actions.count("visits.recorded") == 6
    assert "payment.recorded" in actions


def test_unexpected_errors_reveal_nothing(app, client, as_user, monkeypatch):
    def explode(*_args, **_kwargs):
        raise RuntimeError("password=hunter2")
    monkeypatch.setattr("app.routes.visits.missing_regulars", explode)
    answer = client.get("/api/guests/missing", headers=as_user(1))
    assert answer.status_code == 500
    assert "hunter2" not in answer.text
    assert answer.json()["error"]["request_id"] != "unknown"


def test_health(client):
    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/readyz").json() == {"status": "ready"}


def test_follow_up_with_and_without_the_model(app, client, as_user):
    seat = client.post("/api/slots/1/bookings", json={"guest_id": 1},
                       headers=as_user(2)).json()["id"]
    path = f"/api/bookings/{seat}/follow-up"
    assert client.post(path, headers=as_user(3)).status_code == 422  # no visits
    client.put("/api/slots/1/visits", headers=as_user(3),
               json={"held_on": "2027-01-04", "marks": {seat: "late"}})

    switched_off = client.post(path, headers=as_user(3)).json()
    assert switched_off["source"] == "template"
    assert switched_off["text"].startswith("Hello Asha, you came to 1 of")

    app.state.llm = FakeLLM(['{"text": "Hello Asha.", "needs_call": false}'])
    assert client.post(path, headers=as_user(3)).json()["source"] == "model"
    assert "Verma" not in app.state.llm.calls[0]["prompt"]
    assert "+1202" not in app.state.llm.calls[0]["prompt"]
    assert client.post(path, headers=as_user(4, org_id=2)).status_code == 404


def test_cookie_works_from_our_own_page_only(client):
    client.post("/api/sessions", json=CREDENTIALS)  # the client keeps the cookie
    assert client.get("/api/guests").status_code == 200
    ours = client.post("/api/guests", json=GUEST,
                       headers={"Origin": "http://testserver"})
    assert ours.status_code == 201
    for origin in ("https://evil.example", "null", ""):
        forged = client.post("/api/guests", json=GUEST | {"phone": "+12025550151"},
                             headers={"Origin": origin})
        assert forged.status_code == 403


def test_roster_shows_only_our_active_guests(client, as_user):
    client.post("/api/slots/1/bookings", json={"guest_id": 1},
                headers=as_user(2))
    names = [r["name"] for r in
             client.get("/api/slots/1/roster", headers=as_user(3)).json()]
    assert names == ["Asha Verma"]
    foreign = client.get("/api/slots/1/roster", headers=as_user(4, org_id=2))
    assert foreign.json() == []
    assert [b["name"] for b in
            client.get("/api/slots", headers=as_user(3)).json()] == ["Evening Yoga"]


def test_pages_are_served(client):
    assert "<title>Slotwise</title>" in client.get("/").text
