"""Wedding invitation for Prohor & Samia: guest lookup, private invitation, private admin."""

import hashlib
import hmac
import ipaddress
import os
import secrets
from functools import wraps
from pathlib import Path

import psycopg
from flask import (
    Flask,
    Response,
    abort,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
)
from psycopg.errors import UniqueViolation
from psycopg.rows import dict_row
from werkzeug.exceptions import HTTPException

import event
from names import InvalidText, clean_display_name, clean_message, normalize_name

DATABASE_URL = os.environ.get("DATABASE_URL", "")
ADMIN_PATH = os.environ.get("ADMIN_PATH", "").strip("/")
DEVELOPMENT = os.environ.get("APP_ENV") == "development"
SESSION_SECONDS = 12 * 60 * 60

# Only misses count. Mobile carriers put many guests behind one address, so stay generous.
MAX_MISSES = 20
MISS_WINDOW_MINUTES = 10

NOT_FOUND = (
    "Hmm, we couldn't quite find that name. Please try the name or nickname we know you by."
)
TOO_MANY = "That's a few tries in a row. Please wait ten minutes, then try again."

PHOTO = Path(__file__).parent / "private" / "couple.webp"

app = Flask(__name__, static_folder="public/static", static_url_path="/static")
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024
app.json.ensure_ascii = False

if ADMIN_PATH and len(ADMIN_PATH) < 32:
    raise RuntimeError("ADMIN_PATH must be at least 32 characters. See README.md.")


# ---------- database ----------

def db():
    if "db" not in g:
        # prepare_threshold=None keeps this compatible with pooled (PgBouncer) URLs.
        g.db = psycopg.connect(
            DATABASE_URL, autocommit=True, prepare_threshold=None,
            connect_timeout=10, row_factory=dict_row,
        )
    return g.db


@app.teardown_appcontext
def close_db(_error):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


# ---------- sessions ----------

def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8", "replace")).hexdigest()


def start_session(response, cookie: str, guest_id=None):
    token = secrets.token_urlsafe(32)
    db().execute("DELETE FROM sessions WHERE expires_at < now()")
    db().execute(
        "INSERT INTO sessions (token_hash, guest_id, is_admin, expires_at)"
        " VALUES (%s, %s, %s, now() + make_interval(secs => %s))",
        (_hash(token), guest_id, guest_id is None, SESSION_SECONDS),
    )
    response.set_cookie(
        cookie, token, max_age=SESSION_SECONDS, httponly=True,
        secure=not DEVELOPMENT, samesite="Lax" if guest_id else "Strict",
    )
    return response


def current_guest():
    token = request.cookies.get("guest")
    return token and db().execute(
        "SELECT g.display_name, g.personal_message FROM sessions s"
        " JOIN guests g ON g.id = s.guest_id"
        " WHERE s.token_hash = %s AND s.expires_at > now()",
        (_hash(token),),
    ).fetchone()


def is_admin() -> bool:
    token = request.cookies.get("admin")
    return bool(token and db().execute(
        "SELECT 1 FROM sessions WHERE token_hash = %s AND is_admin AND expires_at > now()",
        (_hash(token),),
    ).fetchone())


def guest_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        g.guest = current_guest()
        if not g.guest:
            abort(401)
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not is_admin():
            abort(401)
        return view(*args, **kwargs)
    return wrapped


# ---------- rate limiting ----------

def client_key() -> str:
    """A keyed hash of the caller's address, so raw addresses are never stored."""
    address = request.remote_addr or ""
    if os.environ.get("VERCEL"):  # Vercel sets this header itself and overwrites spoofed values
        address = request.headers.get("X-Real-Ip", address)
    try:
        ip = ipaddress.ip_address(address)
        if ip.version == 6:  # one household usually holds a whole /64
            address = str(ipaddress.ip_network(f"{ip}/64", strict=False))
    except ValueError:
        pass
    return hmac.new(ADMIN_PATH.encode(), address.encode(), hashlib.sha256).hexdigest()


def count_attempt(key: str) -> int:
    """Count first, refund on a match, so parallel requests cannot slip past the limit."""
    db().execute(
        "DELETE FROM rate_limits WHERE window_start < now() - make_interval(mins => %s)",
        (MISS_WINDOW_MINUTES,),
    )
    return db().execute(
        "INSERT INTO rate_limits AS r (key, window_start, misses) VALUES (%s, now(), 1)"
        " ON CONFLICT (key) DO UPDATE SET misses = r.misses + 1 RETURNING misses",
        (key,),
    ).fetchone()["misses"]


# ---------- guest ----------

def body() -> dict:
    data = request.get_json()  # a non-JSON content type is refused, which also blocks form CSRF
    if not isinstance(data, dict):
        abort(400)
    return data


@app.get("/")
def welcome():
    return render_template("welcome.html")


@app.post("/api/guest/lookup")
def lookup():
    name = body().get("name")
    try:
        key = normalize_name(name if isinstance(name, str) else "")
    except InvalidText as error:
        return jsonify(error=str(error)), 400

    caller = client_key()
    if count_attempt(caller) > MAX_MISSES:
        return jsonify(error=TOO_MANY), 429, {"Retry-After": str(MISS_WINDOW_MINUTES * 60)}

    guest = db().execute("SELECT id FROM guests WHERE normalized_name = %s", (key,)).fetchone()
    if guest is None:
        return jsonify(error=NOT_FOUND), 404
    db().execute("UPDATE rate_limits SET misses = misses - 1 WHERE key = %s", (caller,))
    return start_session(jsonify(ok=True), "guest", guest["id"])


@app.get("/invitation")
def invitation():
    if not current_guest():
        return redirect("/")
    return render_template("invitation.html")


@app.get("/api/guest/invitation")
@guest_required
def guest_invitation():
    return jsonify(
        name=g.guest["display_name"],
        message=g.guest["personal_message"],
        calendar_url=event.google_calendar_url(),
    )


@app.get("/api/guest/venue")
@guest_required
def guest_venue():
    return jsonify(name=event.VENUE_NAME, url=event.MAPS_URL)


@app.get("/api/guest/photo")
@guest_required
def guest_photo():
    return send_file(PHOTO, mimetype="image/webp")


@app.get("/api/guest/nikah.ics")
@guest_required
def guest_calendar():
    return Response(
        event.ics_file(), content_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="nikah-prohor-samia.ics"'},
    )


# ---------- admin ----------

GUEST_COLUMNS = "id, display_name, personal_message, created_at, updated_at"


def guest_json(row) -> dict:
    return {**row, "id": str(row["id"]), "created_at": row["created_at"].isoformat(),
            "updated_at": row["updated_at"].isoformat()}


def guest_fields():
    data = body()
    name = clean_display_name(data.get("display_name"))
    return name, normalize_name(name), clean_message(data.get("personal_message"))


def name_taken(key: str):
    row = db().execute(
        "SELECT display_name FROM guests WHERE normalized_name = %s", (key,)
    ).fetchone()
    existing = f"“{row['display_name']}”" if row else "another guest"
    return jsonify(error=(
        f"That name matches {existing}, who is already on the list. Capitals, digits and "
        "punctuation are ignored, so please choose a different one-word nickname."
    )), 409


@app.get("/api/admin/guests")
@admin_required
def list_guests():
    rows = db().execute(f"SELECT {GUEST_COLUMNS} FROM guests ORDER BY created_at DESC, id")
    return jsonify(guests=[guest_json(row) for row in rows])


@app.post("/api/admin/guests")
@admin_required
def add_guest():
    name, key, message = guest_fields()
    try:
        row = db().execute(
            "INSERT INTO guests (display_name, normalized_name, personal_message)"
            f" VALUES (%s, %s, %s) RETURNING {GUEST_COLUMNS}",
            (name, key, message),
        ).fetchone()
    except UniqueViolation:
        return name_taken(key)
    return jsonify(guest=guest_json(row)), 201


@app.patch("/api/admin/guests/<uuid:guest_id>")
@admin_required
def edit_guest(guest_id):
    name, key, message = guest_fields()
    try:
        row = db().execute(
            "UPDATE guests SET display_name = %s, normalized_name = %s, personal_message = %s,"
            f" updated_at = now() WHERE id = %s RETURNING {GUEST_COLUMNS}",
            (name, key, message, guest_id),
        ).fetchone()
    except UniqueViolation:
        return name_taken(key)
    if row is None:
        abort(404)
    return jsonify(guest=guest_json(row))


@app.delete("/api/admin/guests/<uuid:guest_id>")
@admin_required
def delete_guest(guest_id):
    if db().execute("DELETE FROM guests WHERE id = %s", (guest_id,)).rowcount == 0:
        abort(404)
    return "", 204


@app.get("/<path:path>")
def admin_page(path):
    """The only unlisted page. Any other unknown path gets an ordinary 404."""
    if not ADMIN_PATH or not hmac.compare_digest(path.encode(), ADMIN_PATH.encode()):
        abort(404)
    response = app.make_response(render_template("admin.html"))
    return response if is_admin() else start_session(response, "admin")


# ---------- errors and headers ----------

@app.errorhandler(InvalidText)
def invalid_text(error):
    return jsonify(error=str(error)), 400


@app.errorhandler(HTTPException)
def http_error(error):
    if request.path.startswith("/api/"):
        text = {
            401: "Your session has ended. Please open the page again.",
            404: "That could not be found.",
            413: "That is too long.",
        }.get(error.code, "Something went wrong. Please try again.")
        return jsonify(error=text), error.code
    if error.code == 404:
        return render_template("missing.html"), 404
    return error


@app.after_request
def headers(response):
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self';"
        " img-src 'self' data:; connect-src 'self'; form-action 'self'; base-uri 'none';"
        " frame-ancestors 'none'"
    )
    if not DEVELOPMENT:
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    if not request.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store"
    return response


if __name__ == "__main__":
    app.run(port=int(os.environ.get("PORT", "5000")))
