"""Holdout: the daily roaming cap. Hidden from the build agent (see test_holdout_rating.py)."""

import html
import json
import re
from collections import defaultdict

from product.web import create_app


def ev(event_id, sub, plan, quantity, at, country, type_="data"):
    return {"event_id": event_id, "subscriber": sub, "plan": plan, "type": type_, "started_at": at,
            "country": country, "quantity": quantity}


def page_text(tmp_path, events, path):
    by_day = defaultdict(list)
    for e in events:
        by_day[e["started_at"][:10]].append(e)
    for day, items in by_day.items():
        (tmp_path / f"usage-{day}.jsonl").write_text("".join(json.dumps(e) + "\n" for e in items))
    seen = {}
    body = b"".join(create_app(tmp_path)({"PATH_INFO": path, "REQUEST_METHOD": "GET", "QUERY_STRING": ""},
                                          lambda status, headers: seen.setdefault("status", status)))
    assert seen["status"].startswith("200"), (path, seen["status"])
    page = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", body.decode("utf-8"))
    return html.unescape(re.sub(r"<[^>]+>", " ", page))


def amount(text, cents):
    forms = {str(cents), f"{cents:,}", f"{cents / 100:.2f}", f"{cents / 100:.2f}".replace(".", ",")}
    return any(re.search(rf"(?<![\d.,]){re.escape(f)}(?![\d])", text) for f in forms)


M = "sub_00000b0011"


def test_cap_per_utc_day_alerts_each_day_and_spares_the_bundle(tmp_path):
    events = [
        ev("h", M, "M", 100.0, "2026-03-02T07:00:00Z", "NL"),        # in bundle: free
        ev("a", M, "M", 10.0, "2026-03-02T08:00:00Z", "BE"),         # 250
        ev("b", M, "M", 10.0, "2026-03-02T09:00:00Z", "BE"),         # 250: reaches the cap
        ev("c", M, "M", 1.0, "2026-03-02T10:00:00Z", "BE"),          # 0
        ev("d", M, "M", 30.0, "2026-03-02T23:59:59Z", "BE"),         # 0
        ev("e", M, "M", 30.0, "2026-03-03T00:00:00Z", "BE"),         # 750 capped to 500: a new UTC day
    ]
    text = page_text(tmp_path, events, f"/subscribers/{M}")
    assert text.count("ROAMING_CAP") >= 2
    assert amount(text, 1000)                  # two capped days
    assert not amount(text, 1025) and not amount(text, 1525) and not amount(text, 2525)
    assert "ALLOWANCE_" not in text            # roaming never draws the bundle


def test_voice_abroad_is_not_roaming_data(tmp_path):
    events = [ev("v", M, "M", 600.0, "2026-03-02T08:00:00Z", "FR", "voice"),
              ev("s", M, "M", 1.0, "2026-03-02T08:05:00Z", "FR", "sms")]
    assert "ROAMING_CAP" not in page_text(tmp_path, events, f"/subscribers/{M}")
