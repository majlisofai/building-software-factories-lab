"""The web view's contract the evidence job relies on: create_app(data_dir) and /healthz."""

from product.web import create_app


def call(app, path):
    out = {}

    def start_response(status, headers):
        out["status"] = status

    body = b"".join(app({"PATH_INFO": path, "REQUEST_METHOD": "GET"}, start_response))
    return out["status"], body.decode()


def test_healthz(tmp_path):
    assert call(create_app(tmp_path), "/healthz") == ("200 OK", "ok")


def test_index_answers(tmp_path):
    status, body = call(create_app(tmp_path), "/")
    assert status == "200 OK" and "<html" in body
