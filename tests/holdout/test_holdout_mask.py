"""Holdout: masked tokens on every page. Hidden from the build agent (see test_holdout_rating.py)."""

import html
import json
import re

from product.web import create_app

TOKENS = ["sub_3fa9c01d7e", "sub_0b1c2d3e4f", "sub_ffee00aa19"]
PLANS = ["S", "M", "L"]


def app_with_feed(tmp_path):
    lines = []
    for i, (tok, plan) in enumerate(zip(TOKENS, PLANS, strict=True)):
        for j in range(3):
            lines.append({"event_id": f"e{i}-{j}", "subscriber": tok, "plan": plan, "type": "data",
                          "started_at": f"2026-03-02T1{j}:00:00Z", "country": "NL" if j else "DE",
                          "quantity": 5.0})
    (tmp_path / "usage-2026-03-02.jsonl").write_text("".join(json.dumps(e) + "\n" for e in lines))
    return create_app(tmp_path)


def get(app, path):
    seen = {}
    body = b"".join(app({"PATH_INFO": path, "REQUEST_METHOD": "GET", "QUERY_STRING": ""},
                        lambda status, headers: seen.setdefault("status", status)))
    page = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", body.decode("utf-8"))
    return seen["status"], html.unescape(re.sub(r"<[^>]+>", " ", page))


def masked(tok):
    return "sub_" + "*" * (len(tok) - 8) + tok[-4:]


def test_index_shows_only_masked_tokens(tmp_path):
    status, text = get(app_with_feed(tmp_path), "/")
    assert status.startswith("200")
    for tok in TOKENS:
        assert masked(tok) in text
        assert tok not in text and tok[4:] not in text


def test_subscriber_page_shows_only_the_masked_token(tmp_path):
    app = app_with_feed(tmp_path)
    for tok in TOKENS:
        status, text = get(app, f"/subscribers/{tok}")
        assert status.startswith("200")
        assert masked(tok) in text
        assert tok not in text and tok[4:] not in text
