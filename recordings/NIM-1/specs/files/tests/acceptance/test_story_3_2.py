"""Acceptance for story 3.2: the index and subscriber pages served by the web view (R8).

Goes through `product.web.create_app(data_dir)` as a WSGI app, over the sample feed in
`data/usage/`. The index lists every subscriber masked (keep `sub_` and the last 4 characters,
star the rest) with its number of rated events and its total refused events, linking to a
subscriber page that shows the rated usage, the alerts and the bill. The raw token appears only
in the page address, never on screen.
"""

import html
import json
import re
from collections import defaultdict
from pathlib import Path

from product.web import create_app

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "usage"
PLANS = ("S", "M", "L", "UNL")


def get(app, path):
    seen = {}
    body = b"".join(app({"PATH_INFO": path, "REQUEST_METHOD": "GET", "QUERY_STRING": ""},
                        lambda status, headers: seen.setdefault("status", status)))
    return seen["status"], body.decode("utf-8")


def strip_tags(markup):
    page = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", markup)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page)))


def rows(body):
    """The text of each table row or list item, either of which may hold one subscriber."""
    found = re.findall(r"(?is)<tr[^>]*>.*?</tr>", body) + re.findall(r"(?is)<li[^>]*>.*?</li>", body)
    return [strip_tags(row) for row in found]


def masked(token):
    return "sub_" + "*" * (len(token) - 8) + token[-4:]


def amount(text, cents):
    """A money amount as whole cents or euros, so the page may render either."""
    forms = {str(cents), f"{cents:,}", f"{cents / 100:.2f}", f"{cents / 100:.2f}".replace(".", ",")}
    return any(re.search(rf"(?<![\d.,]){re.escape(f)}(?![\d])", text) for f in forms)


def load_feed_events():
    events = []
    for path in sorted(DATA_DIR.glob("usage-*.jsonl")):
        events.extend(json.loads(line) for line in path.read_text().splitlines() if line.strip())
    return events


def expected_counts():
    """Rated and refused event counts per subscriber, from the feed's own rules."""
    rated, refused = defaultdict(int), defaultdict(int)
    seen = set()
    for e in load_feed_events():
        if e["event_id"] in seen or e["plan"] not in PLANS or e["quantity"] < 0:
            refused[e["subscriber"]] += 1
        else:
            rated[e["subscriber"]] += 1
        seen.add(e["event_id"])
    return rated, refused


def test_healthz():
    assert get(create_app(DATA_DIR), "/healthz") == ("200 OK", "ok")


def test_the_index_lists_every_subscriber_masked_with_counts():
    status, body = get(create_app(DATA_DIR), "/")
    assert status == "200 OK"
    text = strip_tags(body)
    rated, refused = expected_counts()
    subscribers = set(rated) | set(refused)
    assert len(subscribers) == 500
    by_token = defaultdict(list)
    for row in rows(body):
        for token in subscribers:
            if masked(token) in row:
                by_token[token].append(row)
    for token in sorted(subscribers):
        assert masked(token) in text  # masked on screen
        assert token not in text and token[4:] not in text  # the raw token is never on screen
        assert f"subscribers/{token}" in body  # each entry links to the subscriber page
        numbers = [[int(n) for n in re.findall(r"\d+", row)] for row in by_token[token]]
        assert numbers, token
        assert any(rated[token] in row and refused[token] in row for row in numbers), (
            token, rated[token], refused[token])


def test_the_heavy_roamers_page():
    token = "sub_eb75b27455"
    status, body = get(create_app(DATA_DIR), f"/subscribers/{token}")
    assert status == "200 OK"
    text = strip_tags(body)
    assert "sub_******7455" in text
    assert token not in text and token[4:] not in text  # the raw token is only in the address
    assert text.count("ROAMING_CAP") >= 3  # one alert on each of 03-02, 03-03 and 03-04
    assert "2026-03" in text  # the bill for the month present
    assert amount(text, 1500)  # rated usage after the cap: 500 cents per roaming day, total 1500
    for uncapped in (8403, 46504, 55419, 55420):  # uncapped roaming would have shown these
        assert not amount(text, uncapped)


def test_a_subscribers_page_shows_its_allowance_alerts():
    token = "sub_8b2e326567"
    status, body = get(create_app(DATA_DIR), f"/subscribers/{token}")
    assert status == "200 OK"
    text = strip_tags(body)
    assert "ALLOWANCE_80" in text
    assert "ALLOWANCE_100" not in text
    assert masked(token) in text
    assert token not in text and token[4:] not in text
