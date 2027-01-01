# Prohor & Samia: Nikah invitation

A guest types the name the couple knows them by and opens a personal invitation.
The couple manages guests and messages from a private page.

Flask, PostgreSQL, and plain HTML, CSS and JavaScript with no frontend build step.

| Path | Purpose |
| --- | --- |
| `app.py` | Routes, sessions, rate limiting, security headers |
| `names.py` | The one name-normalization function, used for admin writes and guest lookups |
| `event.py` | Date, venue, Google Calendar link and `.ics` file |
| `migrations/`, `migrate.py` | Database schema; safe to run repeatedly |
| `templates/`, `public/static/` | Pages, styles, scripts, fonts |
| `private/couple.webp` | Couple photo, served only to guests who have opened their invitation |

## Environment variables

| Name | Required | Value |
| --- | --- | --- |
| `DATABASE_URL` | yes | PostgreSQL connection string (Neon's pooled string works) |
| `ADMIN_PATH` | yes | Secret admin path, 32+ characters |
| `DATABASE_URL_UNPOOLED` | no | Used for migrations when present |
| `APP_ENV` | local only | `development` allows cookies over http. Never set it in production |

Generate `ADMIN_PATH` with `python -c "import secrets; print(secrets.token_urlsafe(32))"`.

## Run locally (PowerShell, Python 3.12+)

```powershell
python -m venv .venv
.venv\Scripts\pip install -e ".[dev]"

# Any PostgreSQL works. This starts a private one in .pgdata and prints its URL:
.venv\Scripts\python -c "import pixeltable_pgserver as p; print(p.get_server('.pgdata', cleanup_mode=None).get_uri())"

$env:DATABASE_URL = "the URL printed above"
$env:ADMIN_PATH = "a long random value"
$env:APP_ENV = "development"
.venv\Scripts\python migrate.py
.venv\Scripts\python app.py      # http://localhost:5000
```

## Checks

```powershell
.venv\Scripts\python -m ruff check .
.venv\Scripts\python -m pytest
```

Tests create and drop their own database. Browser tests use installed Chrome; set
`BROWSER_CHANNEL=msedge` to use Edge. Set `TEST_DATABASE_URL` to use an existing server.

## Deploy (Vercel + Neon)

1. In Neon, create a project in the Singapore region and copy its pooled connection string.
2. In Vercel, import this repository.
3. Before the first deploy, add `DATABASE_URL` and `ADMIN_PATH` as environment variables.
4. Deploy. The build runs `migrate.py`, then publishes the site.

The guest page is the site's root. The admin page is `https://YOUR-DOMAIN/ADMIN_PATH`.

## Things to know

- **The admin URL is the key.** Anyone who has it can manage guests. Visiting it starts a 12-hour
  secure session. The path also appears in the hosting account's own request logs, so keep that
  account private. To revoke the URL, change `ADMIN_PATH`, redeploy, and run `DELETE FROM sessions`.
- **Names.** Unicode NFKC, case-folded, letters and combining marks only. `PROHOR`, ` prohor `,
  `Pro-hor` and `Prohor123` all match `Prohor`. Two guests whose names reduce to the same letters
  are refused, never overwritten.
- **Guest access.** A name can be used any number of times. Each visit lasts 12 hours, then the
  guest types their name again. A name is not a password: anyone who guesses one sees that note.
- **Rate limit.** 20 wrong names per network address in 10 minutes. Correct names do not count.
- **Time.** No start time is confirmed, so the countdown counts days in Asia/Dhaka and calendar
  entries are all-day.
- **Colours.** The client's five colours are used as soft tints on ivory, with a deep brown for
  text. All of them are set as variables at the top of `public/static/site.css`.

Fonts are Playfair Display, with Tiro Bangla for Bengali script, under the SIL Open Font License (see `public/static/fonts`).
