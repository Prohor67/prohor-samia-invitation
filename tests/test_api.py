import psycopg
import pytest
from conftest import ADMIN


def add(admin, name="Prohor", message="Hello"):
    return admin.post("/api/admin/guests",
                      json={"display_name": name, "personal_message": message})


def look_up(browser, name):
    return browser.post("/api/guest/lookup", json={"name": name})


# ---------- admin ----------

def test_crud(admin):
    created = add(admin, " ShuVo ", "Line one\n\nLine two")
    assert created.status_code == 201
    guest = created.json["guest"]
    assert guest["display_name"] == "ShuVo"
    assert guest["personal_message"] == "Line one\n\nLine two"

    edited = admin.patch(f"/api/admin/guests/{guest['id']}",
                         json={"display_name": "Shuvo", "personal_message": "New"})
    assert edited.json["guest"]["personal_message"] == "New"
    assert [g["display_name"] for g in admin.get("/api/admin/guests").json["guests"]] == ["Shuvo"]

    assert admin.delete(f"/api/admin/guests/{guest['id']}").status_code == 204
    assert admin.delete(f"/api/admin/guests/{guest['id']}").status_code == 404
    assert admin.get("/api/admin/guests").json["guests"] == []


@pytest.mark.parametrize("name", ["prohor", "PROHOR", "Pro-hor", "Prohor2"])
def test_collisions_are_blocked_without_overwriting(admin, name):
    add(admin, "Prohor", "Original")
    clash = add(admin, name, "Other")
    assert clash.status_code == 409
    assert "Prohor" in clash.json["error"]
    guests = admin.get("/api/admin/guests").json["guests"]
    assert [g["personal_message"] for g in guests] == ["Original"]


def test_edit_cannot_collide(admin):
    add(admin, "Prohor")
    other = add(admin, "Samia").json["guest"]
    clash = admin.patch(f"/api/admin/guests/{other['id']}",
                        json={"display_name": "PROHOR", "personal_message": "x"})
    assert clash.status_code == 409


@pytest.mark.parametrize("data", [
    {}, [], {"display_name": "A B", "personal_message": "x"},
    {"display_name": "123", "personal_message": "x"},
    {"display_name": "Mina", "personal_message": "  "},
    {"display_name": 5, "personal_message": "x"},
    {"display_name": "Mina", "personal_message": "x" * 5001},
])
def test_bad_input_is_refused(admin, data):
    assert admin.post("/api/admin/guests", json=data).status_code == 400


def test_awkward_characters_do_not_crash(admin):
    raw = r'{"display_name": "Mi\u0000na", "personal_message": "a\u0000b\ud800"}'
    reply = admin.post("/api/admin/guests", data=raw, content_type="application/json")
    assert reply.json["guest"]["personal_message"] == "ab"


CALLS = [("get", "/api/admin/guests"), ("post", "/api/admin/guests"),
         ("patch", "/api/admin/guests/{id}"), ("delete", "/api/admin/guests/{id}")]


@pytest.mark.parametrize("method, path", CALLS)
def test_admin_api_needs_an_admin_session(admin, client, method, path):
    guest = add(admin).json["guest"]
    stranger, forged, ordinary_guest = client(), client(), client()
    forged.set_cookie("admin", "guess", secure=True)
    look_up(ordinary_guest, "Prohor")
    ordinary_guest.set_cookie("admin", ordinary_guest.get_cookie("guest").value, secure=True)
    for browser in (stranger, forged, ordinary_guest):
        response = getattr(browser, method)(
            path.format(id=guest["id"]), json={"display_name": "X", "personal_message": "Y"})
        assert response.status_code == 401
        assert "Prohor" not in response.text
    assert len(admin.get("/api/admin/guests").json["guests"]) == 1


def test_admin_cookie_and_page(client):
    browser = client()
    page = browser.get(f"/{ADMIN}")
    cookie = page.headers["Set-Cookie"]
    for flag in ("HttpOnly", "Secure", "SameSite=Strict"):
        assert flag in cookie
    assert ADMIN not in page.text
    assert ADMIN not in cookie
    assert page.headers["X-Robots-Tag"] == "noindex, nofollow"
    assert page.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("path", ["/admin", f"/{ADMIN[:-1]}", f"/{ADMIN}x", f"/{ADMIN.upper()}",
                                  "/é"])
def test_wrong_admin_paths_are_plain_404s(client, path):
    response = client().get(path)
    assert response.status_code == 404
    assert "Set-Cookie" not in response.headers


def test_expired_session_is_refused(admin, database_url):
    with psycopg.connect(database_url) as conn:
        conn.execute("UPDATE sessions SET expires_at = now() - interval '1 second'")
    assert admin.get("/api/admin/guests").status_code == 401


# ---------- guest ----------

@pytest.mark.parametrize("typed", ["Prohor", "PROHOR", " prohor ", "Pro-hor", "Prohor123"])
def test_lookup_matches(admin, client, typed):
    add(admin, "Prohor", "For you")
    browser = client()
    found = look_up(browser, typed)
    assert found.status_code == 200
    assert found.json == {"ok": True}
    for flag in ("HttpOnly", "Secure", "SameSite=Lax"):
        assert flag in found.headers["Set-Cookie"]
    invitation = browser.get("/api/guest/invitation")
    assert invitation.json["name"] == "Prohor"
    assert invitation.json["message"] == "For you"
    assert set(invitation.json) == {"name", "message", "calendar_url"}
    assert invitation.headers["Cache-Control"] == "no-store"


def test_failed_lookups_are_identical_and_reveal_nothing(admin, client):
    add(admin, "Prohor")
    replies = [look_up(client(), name) for name in ("Proho", "Prohorr", "Zzz", "' OR 1=1 --")]
    assert {(r.status_code, r.text) for r in replies} == {(404, replies[0].text)}
    assert "Set-Cookie" not in replies[0].headers
    assert set(replies[0].json) == {"error"}
    assert "Prohor" not in replies[0].text


@pytest.mark.parametrize("name", ["", "123", "!?", None, 7, ["Prohor"], "x" * 61])
def test_unusable_names(client, name):
    assert look_up(client(), name).status_code == 400


def test_lookup_accepts_json_only(client):
    assert client().post("/api/guest/lookup", data={"name": "Prohor"}).status_code == 415


def test_guest_cannot_reach_another_guest(admin, client):
    add(admin, "Prohor", "Message one")
    other = add(admin, "Samia", "Message two").json["guest"]
    browser = client()
    look_up(browser, "Prohor")
    for query in (f"?id={other['id']}", "?name=Samia", f"?guest_id={other['id']}"):
        reply = browser.get(f"/api/guest/invitation{query}", headers={"X-Guest-Id": other["id"]})
        assert reply.json["message"] == "Message one"
        assert "Message two" not in reply.text
    browser.set_cookie("guest", other["id"], secure=True)
    assert browser.get("/api/guest/invitation").status_code == 401


def test_private_routes_need_a_guest_session(client):
    for path in ("invitation", "venue", "photo", "nikah.ics"):
        assert client().get(f"/api/guest/{path}").status_code == 401
    assert client().get("/invitation").headers["Location"] == "/"


def test_guest_extras(admin, client):
    add(admin)
    browser = client()
    look_up(browser, "Prohor")
    page = browser.get("/invitation").text
    assert "Grand Hall" not in page
    assert "maps.app" not in page
    assert browser.get("/api/guest/venue").json["url"].startswith("https://maps.app.goo.gl/")
    assert browser.get("/api/guest/photo").mimetype == "image/webp"
    assert browser.get("/api/guest/nikah.ics").mimetype == "text/calendar"


def test_guests_can_come_back(admin, client):
    add(admin)
    for _ in range(3):
        browser = client()
        assert look_up(browser, "Prohor").status_code == 200
        assert browser.get("/api/guest/invitation").status_code == 200


def test_deleting_a_guest_ends_their_access(admin, client):
    guest = add(admin).json["guest"]
    browser = client()
    look_up(browser, "Prohor")
    admin.delete(f"/api/admin/guests/{guest['id']}")
    assert browser.get("/api/guest/invitation").status_code == 401


def test_rate_limit_counts_only_misses(admin, client, module, database_url):
    add(admin)
    for _ in range(module.MAX_MISSES + 5):
        assert look_up(client(), "Prohor").status_code == 200
    for _ in range(module.MAX_MISSES):
        assert look_up(client(), "Nobody").status_code == 404
    blocked = look_up(client(), "Nobody")
    assert blocked.status_code == 429
    assert blocked.headers["Retry-After"] == "600"
    # Once blocked, a real name looks the same as a wrong one.
    assert look_up(client(), "Prohor").text == blocked.text
    with psycopg.connect(database_url) as conn:
        conn.execute("UPDATE rate_limits SET window_start = now() - interval '11 minutes'")
    assert look_up(client(), "Prohor").status_code == 200
