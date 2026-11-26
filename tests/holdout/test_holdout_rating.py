"""Holdout: rating, duplicates, allowance alerts. Hidden from the build agent.

Holdout tests go through the one interface every build keeps: `product.web.create_app(data_dir)` over
usage files in the generator's format. Amounts are accepted as cents (`1904`, `1,904`) or euros
(`19.04`, `19,04`).
"""

import html
import json
import re
from collections import defaultdict

from product.web import create_app


def ev(event_id, sub, plan, quantity, at, type_="data", country="NL"):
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


S = "sub_00000a0011"
UNL = "sub_00000a0022"


def test_duplicates_are_charged_once(tmp_path):
    events = [ev("d", S, "S", 3000.0, "2026-03-02T10:00:00Z"), ev("d", S, "S", 3000.0, "2026-03-02T10:00:00Z"),
              ev("d", S, "S", 3000.0, "2026-03-02T11:00:00Z")]
    text = page_text(tmp_path, events, f"/subscribers/{S}")
    assert amount(text, 1904)  # (3000 - 2048) MB x 2 cents, once
    assert not amount(text, 3808) and not amount(text, 5712)


def test_one_session_past_both_thresholds_records_both_alerts(tmp_path):
    events = [ev("a", S, "S", 100.0, "2026-03-02T10:00:00Z"), ev("b", S, "S", 2000.0, "2026-03-02T12:30:00Z")]
    text = page_text(tmp_path, events, f"/subscribers/{S}")
    assert "ALLOWANCE_80" in text and "ALLOWANCE_100" in text
    assert amount(text, 104)  # 2100 - 2048 = 52 MB x 2 cents


def test_unlimited_is_never_charged_or_alerted(tmp_path):
    events = [ev(f"u{i}", UNL, "UNL", 10000.0, f"2026-03-0{2 + i}T09:00:00Z") for i in range(3)]
    assert "ALLOWANCE_" not in page_text(tmp_path, events, f"/subscribers/{UNL}")


def test_allowance_resets_at_the_utc_month(tmp_path):
    events = [ev("mar", S, "S", 2100.0, "2026-03-31T23:59:59Z"), ev("apr", S, "S", 10.0, "2026-04-01T00:00:00Z")]
    text = page_text(tmp_path, events, f"/subscribers/{S}")
    assert amount(text, 104)       # March: 52 MB over the S allowance
    assert not amount(text, 124)   # April's 10 MB falls in April's fresh allowance
