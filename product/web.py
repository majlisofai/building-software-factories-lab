"""Web view of the usage-rating service (skeleton: the factory's agents fill it in).

    python -m product.web --port 8000 --data data/usage

Routes:
    /healthz                 "ok": the evidence job waits for this before taking screenshots
    /                        index page
    /subscribers/<token>     one subscriber's page (404 until a story builds it)

Standard library only (wsgiref). `create_app(data_dir)` returns the WSGI app, so tests can call
it without a server.
"""

from __future__ import annotations

import argparse
import html
from collections.abc import Callable, Iterable
from pathlib import Path
from wsgiref.simple_server import make_server

Response = tuple[str, str, str]  # status, content type, body
StartResponse = Callable[[str, list[tuple[str, str]]], object]

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{title}</title>
<style>body{{font-family:system-ui,sans-serif;margin:2rem;max-width:60rem}}
table{{border-collapse:collapse}}td,th{{border:1px solid #ccc;padding:.3rem .6rem;text-align:left}}
</style></head><body><h1>{title}</h1>{body}</body></html>
"""


def page(title: str, body: str) -> str:
    return PAGE.format(title=html.escape(title), body=body)


def create_app(data_dir: Path) -> Callable[[dict, StartResponse], Iterable[bytes]]:
    data_dir = Path(data_dir)

    def route(path: str) -> Response:
        if path == "/healthz":
            return "200 OK", "text/plain", "ok"
        if path == "/":
            files = sorted(data_dir.glob("usage-*.jsonl"))
            body = (f"<p>Nimbus Mobile usage-rating service. {len(files)} day file(s) of usage in "
                    f"<code>{html.escape(str(data_dir))}</code>.</p><p>Nothing is rated yet.</p>")
            return "200 OK", "text/html", page("Nimbus usage rating", body)
        return "404 Not Found", "text/html", page("Not found", f"<p>{html.escape(path)}</p>")

    def app(environ: dict, start_response: StartResponse) -> Iterable[bytes]:
        status, ctype, body = route(environ.get("PATH_INFO", "/"))
        start_response(status, [("Content-Type", f"{ctype}; charset=utf-8")])
        return [body.encode("utf-8")]

    return app


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m product.web")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--data", type=Path, default=Path("data/usage"))
    args = p.parse_args(argv)
    with make_server(args.host, args.port, create_app(args.data)) as server:
        print(f"serving on http://{args.host}:{args.port}/ (data {args.data})", flush=True)
        server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
