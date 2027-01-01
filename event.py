"""Confirmed event facts and calendar links. No exact time is known, so events are all-day."""

from datetime import date, timedelta
from urllib.parse import urlencode

TITLE = "Nikah — Prohor & Samia"
DAY = date(2027, 1, 22)
TIMEZONE = "Asia/Dhaka"
VENUE_NAME = "The Grand Hall Restaurant & Convention"
MAPS_URL = "https://maps.app.goo.gl/7W8vJc3yP7oB63Rq5"
DESCRIPTION = (
    "A personal invitation to the Nikah of Prohor & Samia.\n\n"
    "Date: 22 January 2027\n"
    "Time: After Jummah\n"
    f"Venue: {MAPS_URL}"
)

_START = DAY.strftime("%Y%m%d")
_END = (DAY + timedelta(days=1)).strftime("%Y%m%d")  # all-day end dates are exclusive


def google_calendar_url() -> str:
    return "https://calendar.google.com/calendar/render?" + urlencode({
        "action": "TEMPLATE",
        "text": TITLE,
        "dates": f"{_START}/{_END}",
        "details": DESCRIPTION,
        "location": MAPS_URL,
        "ctz": TIMEZONE,
    })


def _escape(text: str) -> str:
    return (text.replace("\\", "\\\\").replace(";", "\\;")
            .replace(",", "\\,").replace("\n", "\\n"))


def _fold(line: str) -> str:
    """RFC 5545: lines are at most 75 octets; continuations start with a space."""
    parts, current = [], ""
    for char in line:
        if len((current + char).encode()) > 74:
            parts.append(current)
            current = ""
        current += char
    return "\r\n ".join([*parts, current])


def ics_file() -> str:
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Prohor and Samia//Nikah Invitation//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-TIMEZONE:{TIMEZONE}",
        "BEGIN:VEVENT",
        "UID:nikah-20270122@prohor-samia",
        "DTSTAMP:20270101T000000Z",
        f"DTSTART;VALUE=DATE:{_START}",
        f"DTEND;VALUE=DATE:{_END}",
        f"SUMMARY:{_escape(TITLE)}",
        f"DESCRIPTION:{_escape(DESCRIPTION)}",
        f"LOCATION:{_escape(MAPS_URL)}",
        f"URL:{MAPS_URL}",
        "TRANSP:TRANSPARENT",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "\r\n".join(map(_fold, lines)) + "\r\n"
