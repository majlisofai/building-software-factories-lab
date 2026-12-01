"""Offline GitHub REST fake for factory tests and local replay runs."""

from __future__ import annotations

import json
import re
import subprocess
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

REPOSITORY = "example/nimbus-factory"
TOKEN = "fake-token"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, path: Path | None = None, repo: Path | None = None,
                 web_url: str = "https://github.example/example/nimbus-factory"):
        self.path, self.repo, self.lock = path, repo, threading.Lock()
        self.data: dict[str, Any] = {
            "labels": [], "issues": [], "comments": [], "pulls": [], "runs": [],
            "variables": {}, "protections": {}, "web_url": web_url,
        }
        if path and path.exists():
            self.data.update(json.loads(path.read_text()))
        self.requests: list[tuple[str, str]] = []

    def save(self) -> None:
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.data, indent=1))

    def issue(self, number: int) -> dict:
        return next(item for item in self.data["issues"] if item["number"] == number)

    def pr(self, number: int) -> dict:
        return next(item for item in self.data["pulls"] if item["number"] == number)

    def comments(self, number: int) -> list[dict]:
        return [item for item in self.data["comments"] if item["issue_number"] == number]

    def set_pr_state(self, number: int, state: str, comment: str | None = None) -> None:
        pr = self.pr(number)
        pr["state"] = "closed" if state == "merged" else state
        pr["closed_at"] = _now()
        if state == "merged":
            pr["merged_at"] = _now()
        if comment:
            self._comment(number, comment, author="approver")
        self.save()

    def _comment(self, number: int, body: str, author: str = "factory") -> dict:
        item = {"id": len(self.data["comments"]) + 1, "body": body,
                "issue_number": number, "created_at": _now(), "user": {"login": author}}
        self.data["comments"].append(item)
        return item


class Handler(BaseHTTPRequestHandler):
    store: Store

    def log_message(self, *args: Any) -> None:
        pass

    def _send(self, status: int, payload: Any, raw: bytes | None = None) -> None:
        body = raw if raw is not None else json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/octet-stream" if raw is not None else "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict:
        size = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(size) or b"{}")

    def do_GET(self) -> None:
        self._route("GET")

    def do_POST(self) -> None:
        self._route("POST")

    def do_PATCH(self) -> None:
        self._route("PATCH")

    def do_PUT(self) -> None:
        self._route("PUT")

    def _route(self, method: str) -> None:
        if self.headers.get("Authorization") != f"Bearer {TOKEN}":
            return self._send(401, {"message": "Bad credentials"})
        parsed = urlparse(self.path)
        query = {key: values[-1] for key, values in parse_qs(parsed.query).items()}
        match = re.match(r"^/repos/[^/]+/[^/]+(/.*)?$", parsed.path)
        if not match:
            return self._send(404, {"message": "Not Found"})
        sub = match.group(1) or ""
        self.store.requests.append((method, sub))
        body = self._body() if method in ("POST", "PATCH", "PUT") else {}
        with self.store.lock:
            status, payload, raw = self._dispatch(method, sub, query, body)
            self.store.save()
        if raw is not None:
            return self._send(status, None, raw)
        if isinstance(payload, list) and method == "GET":
            page, per = int(query.get("page", 1)), int(query.get("per_page", 30))
            payload = payload[(page - 1) * per:page * per]
        self._send(status, payload)

    @staticmethod
    def _raw_issue(item: dict) -> dict:
        return {**item, "labels": [{"name": name} for name in item["labels"]]}

    def _dispatch(self, method: str, sub: str, query: dict[str, str], body: dict) -> tuple[int, Any, bytes | None]:
        data = self.store.data
        if sub == "" and method == "GET":
            return 200, {"id": 1, "full_name": REPOSITORY, "html_url": data["web_url"],
                         "default_branch": "main"}, None
        if sub == "/labels":
            if method == "POST":
                data["labels"].append({"name": body["name"], "color": body["color"]})
                return 201, data["labels"][-1], None
            return 200, data["labels"], None
        if sub == "/issues":
            if method == "POST":
                number = len(data["issues"]) + 1
                issue = {"number": number, "title": body["title"], "body": body.get("body", ""),
                         "labels": body.get("labels", []), "state": "open", "created_at": _now(),
                         "closed_at": None, "html_url": f"{data['web_url']}/issues/{number}"}
                data["issues"].append(issue)
                return 201, self._raw_issue(issue), None
            wanted = [item for item in query.get("labels", "").split(",") if item]
            state = query.get("state", "open")
            found = [item for item in data["issues"] if (state == "all" or item["state"] == state)
                     and all(label in item["labels"] for label in wanted)]
            return 200, [self._raw_issue(item) for item in found], None
        if match := re.match(r"^/issues/(\d+)$", sub):
            issue = self.store.issue(int(match.group(1)))
            if method == "PATCH":
                issue["labels"] = body.get("labels", issue["labels"])
                if body.get("state"):
                    issue["state"] = body["state"]
                    issue["closed_at"] = _now() if body["state"] == "closed" else None
            return 200, self._raw_issue(issue), None
        if match := re.match(r"^/issues/(\d+)/comments$", sub):
            number = int(match.group(1))
            if method == "POST":
                return 201, self.store._comment(number, body["body"]), None
            return 200, self.store.comments(number), None
        if sub == "/pulls":
            if method == "POST":
                if any(item["head"]["ref"] == body["head"] and item["state"] == "open"
                       for item in data["pulls"]):
                    return 422, {"message": "A pull request already exists"}, None
                number = len(data["issues"]) + len(data["pulls"]) + 1
                pr = {"number": number, "title": body["title"], "body": body.get("body", ""),
                      "head": {"ref": body["head"], "sha": self._head(body["head"])},
                      "base": {"ref": body["base"]}, "state": "open", "created_at": _now(),
                      "merged_at": None, "closed_at": None,
                      "html_url": f"{data['web_url']}/pull/{number}"}
                data["pulls"].append(pr)
                return 201, pr, None
            state = query.get("state", "open")
            head = query.get("head", "").partition(":")[2]
            found = [item for item in data["pulls"] if (state == "all" or item["state"] == state)
                     and (not head or item["head"]["ref"] == head)]
            return 200, found, None
        if match := re.match(r"^/pulls/(\d+)$", sub):
            pr = self.store.pr(int(match.group(1)))
            if method == "PATCH":
                for key in ("title", "body", "state"):
                    if key in body:
                        pr[key] = body[key]
            return 200, pr, None
        if match := re.match(r"^/actions/workflows/([^/]+)/dispatches$", sub):
            run_id = len(data["runs"]) + 1
            run = {"id": run_id, "name": unquote(match.group(1)), "event": "workflow_dispatch",
                   "head_branch": body["ref"], "head_sha": self._head(body["ref"]), "status": "queued",
                   "conclusion": None, "inputs": body.get("inputs", {}),
                   "html_url": f"{data['web_url']}/actions/runs/{run_id}"}
            data["runs"].append(run)
            return 204, None, b""
        if match := re.match(r"^/actions/workflows/([^/]+)/runs$", sub):
            name = unquote(match.group(1))
            runs = [item for item in reversed(data["runs"]) if item["name"] == name]
            if query.get("branch"):
                runs = [item for item in runs if item["head_branch"] == query["branch"]]
            return 200, {"workflow_runs": runs}, None
        if sub == "/actions/runs":
            return 200, {"workflow_runs": list(reversed(data["runs"]))}, None
        if re.match(r"^/actions/runs/\d+/jobs$", sub):
            return 200, {"jobs": []}, None
        if sub == "/actions/variables":
            if method == "POST":
                data["variables"][body["name"]] = body["value"]
                return 201, None, b""
            values = [{"name": key, "value": value} for key, value in data["variables"].items()]
            return 200, {"total_count": len(values), "variables": values}, None
        if match := re.match(r"^/actions/variables/(.+)$", sub):
            name = unquote(match.group(1))
            if name not in data["variables"]:
                return 404, {"message": "Not Found"}, None
            data["variables"][name] = body["value"]
            return 204, None, b""
        if match := re.match(r"^/branches/(.+)/protection$", sub):
            branch = unquote(match.group(1))
            data["protections"][branch] = body
            return 200, body, None
        if match := re.match(r"^/git/matching-refs/heads/(.*)$", sub):
            prefix = unquote(match.group(1))
            names = subprocess.run(["git", "branch", "--list", "--format=%(refname:short)"],
                                   cwd=self.store.repo, capture_output=True, text=True).stdout.split() \
                if self.store.repo else []
            return 200, [{"ref": f"refs/heads/{name}"} for name in names if name.startswith(prefix)], None
        if match := re.match(r"^/contents/(.+)$", sub):
            if not self.store.repo:
                return 404, {"message": "Not Found"}, None
            proc = subprocess.run(["git", "show", f"{query.get('ref', 'HEAD')}:{unquote(match.group(1))}"],
                                  cwd=self.store.repo, capture_output=True)
            if proc.returncode:
                return 404, {"message": "Not Found"}, None
            return 200, None, proc.stdout
        return 404, {"message": f"{method} {sub} not implemented by fake"}, None

    def _head(self, ref: str) -> str:
        if not self.store.repo:
            return "0" * 40
        return subprocess.run(["git", "rev-parse", ref], cwd=self.store.repo,
                              capture_output=True, text=True).stdout.strip() or "0" * 40


def serve(store: Store) -> tuple[str, ThreadingHTTPServer]:
    handler = type("BoundHandler", (Handler,), {"store": store})
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_address[1]}", server
