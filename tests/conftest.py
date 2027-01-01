import os
import uuid

import psycopg
import pytest

ADMIN = "test-admin-path-0123456789-0123456789"


def _server_url():
    if url := os.environ.get("TEST_DATABASE_URL"):
        return url
    import tempfile

    import pixeltable_pgserver

    return pixeltable_pgserver.get_server(tempfile.mkdtemp(prefix="invitation-pg-")).get_uri()


@pytest.fixture(scope="session")
def database_url():
    """A throwaway database on a real PostgreSQL server, so tests never touch real data."""
    server = _server_url()
    name = f"test_{uuid.uuid4().hex}"
    with psycopg.connect(server, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{name}"')
    yield psycopg.conninfo.make_conninfo(server, dbname=name)
    with psycopg.connect(server, autocommit=True) as conn:
        conn.execute(f'DROP DATABASE "{name}" WITH (FORCE)')


@pytest.fixture(scope="session")
def module(database_url):
    os.environ["DATABASE_URL"] = database_url
    os.environ["ADMIN_PATH"] = ADMIN
    os.environ.pop("APP_ENV", None)
    from migrate import migrate

    assert migrate(database_url) == ["001_init.sql"]
    assert migrate(database_url) == []
    import app

    return app


@pytest.fixture(autouse=True)
def _clean(request):
    if "module" in request.fixturenames or "client" in request.fixturenames:
        url = request.getfixturevalue("database_url")
        request.getfixturevalue("module")
        with psycopg.connect(url) as conn:
            conn.execute("TRUNCATE guests, sessions, rate_limits")


@pytest.fixture
def client(module):
    """Call it for a fresh browser, with its own cookies, over https."""
    def make():
        browser = module.app.test_client()
        browser.environ_base["wsgi.url_scheme"] = "https"
        return browser
    return make


@pytest.fixture
def admin(client):
    browser = client()
    assert browser.get(f"/{ADMIN}").status_code == 200
    return browser
