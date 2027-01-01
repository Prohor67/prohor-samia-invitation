from urllib.parse import parse_qs, urlsplit

import event


def test_google_calendar_url():
    parts = urlsplit(event.google_calendar_url())
    query = {k: v[0] for k, v in parse_qs(parts.query, strict_parsing=True).items()}
    assert parts.netloc == "calendar.google.com"
    assert query["action"] == "TEMPLATE"
    assert query["text"] == "Nikah — Prohor & Samia"
    assert query["dates"] == "20270122/20270123"  # all-day, no invented time
    assert query["location"] == event.MAPS_URL
    assert query["ctz"] == "Asia/Dhaka"
    for expected in ("After Jummah", "22 January 2027", event.MAPS_URL):
        assert expected in query["details"]


def test_ics_file():
    raw = event.ics_file()
    lines = raw.split("\r\n")
    assert "\n" not in raw.replace("\r\n", "")
    assert all(len(line.encode()) <= 75 for line in lines)
    unfolded = raw.replace("\r\n ", "")
    assert "DTSTART;VALUE=DATE:20270122\r\n" in unfolded
    assert "DTEND;VALUE=DATE:20270123\r\n" in unfolded
    assert "SUMMARY:Nikah — Prohor & Samia\r\n" in unfolded
    assert "Time: After Jummah\\n" in unfolded
    assert f"LOCATION:{event.MAPS_URL}\r\n" in unfolded


def test_nikah_day_is_a_friday():
    assert event.DAY.strftime("%A") == "Friday"
