"""Apply migrations/*.sql once each. Safe to run repeatedly and concurrently."""

import os
import sys
from pathlib import Path

import psycopg


def migrate(url: str) -> list[str]:
    applied = []
    with psycopg.connect(url, prepare_threshold=None) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(20270122)")
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name text PRIMARY KEY)")
        done = {row[0] for row in conn.execute("SELECT name FROM schema_migrations")}
        for path in sorted((Path(__file__).parent / "migrations").glob("*.sql")):
            if path.name not in done:
                conn.execute(path.read_text(encoding="utf-8"))
                conn.execute("INSERT INTO schema_migrations VALUES (%s)", (path.name,))
                applied.append(path.name)
    return applied


if __name__ == "__main__":
    database_url = os.environ.get("DATABASE_URL_UNPOOLED") or os.environ.get("DATABASE_URL")
    if not database_url:
        sys.exit("DATABASE_URL is not set. Add it to the environment, then run this again.")
    print("Applied:", ", ".join(migrate(database_url)) or "nothing new")
