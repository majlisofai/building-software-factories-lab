"""Acceptance: 3.1 Subscriber web page (R9), on generated sample data."""

import json
import re

from generator.__main__ import main as generate
from product.web import create_app


def get(app, path):
    seen = {}
    body = b"".join(app({"PATH_INFO": path}, lambda status, headers: seen.update(status=status)))
    return seen["status"], body.decode()


def test_index_and_subscriber_page(tmp_path):
    out = tmp_path / "usage"
    generate(["--seed", "42", "--days", "3", "--out", str(out)])
    app = create_app(out)
    status, index = get(app, "/")
    assert status == "200 OK" and "rejected" in index
    tokens = re.findall(r'href="/subscribers/(sub_[0-9a-f]+)"', index)
    assert len(tokens) > 100
    assert tokens[0] not in re.sub(r'href="[^"]*"', "", index)  # link text is masked
    status, body = get(app, f"/subscribers/{tokens[0]}")
    assert status == "200 OK" and "2026-03" in body and "Total" in body
    truth = json.loads((out / "ground-truth.json").read_text())
    assert sum(truth["anomaly_counts"].values()) > 0
