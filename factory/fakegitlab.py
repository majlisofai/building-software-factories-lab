"""A small fake of the GitLab REST v4 endpoints the factory uses.

Used by the unit tests (no network) and by offline mode (ADLC_OFFLINE=1: stage runs on a laptop
without a GitLab; state kept in .adlc/offline/gitlab.json). It serves one project.
"""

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

PROJECT_ID = 1
TOKEN = "fake-token"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, path: Path | None = None, repo: Path | None = None,
                 web_url: str = "http://gitlab.example/root/nimbus-factory"):
        self.path, self.repo, self.lock = path, repo, threading.Lock()
        self.data: dict[str, Any] = {"labels": [], "issues": [], "notes": [], "mrs": [], "uploads": [],
                                     "pipelines": [], "schedules": [], "protected": {}, "variables": {},
                                     "tokens": [], "web_url": web_url}
        if path and path.exists():
            self.data.update(json.loads(path.read_text()))
        self.requests: list[tuple[str, str]] = []

    def save(self) -> None:
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.data, indent=1))

    # helpers for tests and offline use
    def issue(self, iid: int) -> dict:
        return next(i for i in self.data["issues"] if i["iid"] == iid)

    def mr(self, iid: int) -> dict:
        return next(m for m in self.data["mrs"] if m["iid"] == iid)

    def notes(self, kind: str, iid: int) -> list[dict]:
        return [n for n in self.data["notes"] if n["noteable_type"] == kind and n["noteable_iid"] == iid]

    def set_mr_state(self, iid: int, state: str, note: str | None = None) -> None:
        mr = self.mr(iid)
        mr["state"] = state
        mr[f"{state}_at"] = _now()
        if note:
            self._note("MergeRequest", iid, note, author="approver")
        self.save()

    def _note(self, kind: str, iid: int, body: str, author: str = "factory") -> dict:
        note = {"id": len(self.data["notes"]) + 1, "body": body, "noteable_type": kind,
                "noteable_iid": iid, "system": False, "created_at": _now(),
                "author": {"username": author}}
        self.data["notes"].append(note)
        return note


def _labels(value: Any) -> list[str]:
    if isinstance(value, list):
        return value
    return [x for x in (value or "").split(",") if x]


class Handler(BaseHTTPRequestHandler):
    store: Store

    def log_message(self, *args: Any) -> None:  # keep test output quiet
        pass

    def _send(self, status: int, payload: Any, raw: bytes | None = None) -> None:
        body = raw if raw is not None else json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/octet-stream" if raw is not None else "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> Any:
        n = int(self.headers.get("Content-Length") or 0)
        data = self.rfile.read(n) if n else b""
        if (self.headers.get("Content-Type") or "").startswith("application/json"):
            return json.loads(data or b"{}")
        return data

    def do_GET(self) -> None:
        self._route("GET")

    def do_POST(self) -> None:
        self._route("POST")

    def do_PUT(self) -> None:
        self._route("PUT")

    def do_DELETE(self) -> None:
        self._route("DELETE")

    def _route(self, method: str) -> None:
        if self.headers.get("PRIVATE-TOKEN") != TOKEN:
            return self._send(401, {"message": "401 Unauthorized"})
        url = urlparse(self.path)
        q = {k: v[-1] for k, v in parse_qs(url.query).items()}
        m = re.match(r"^/api/v4/projects/([^/]+)(/.*)?$", url.path)
        if not m:
            return self._send(404, {"message": "404 Not Found"})
        sub = m.group(2) or ""
        st = self.store
        st.requests.append((method, sub))
        body = self._body() if method in ("POST", "PUT") else None
        with st.lock:
            status, payload, raw = self._dispatch(method, sub, q, body)
            st.save()
        if raw is not None:
            return self._send(status, None, raw)
        page, per = int(q.get("page", 1)), int(q.get("per_page", 20))
        if isinstance(payload, list) and method == "GET":
            payload = payload[(page - 1) * per: page * per]
        self._send(status, payload)

    def _dispatch(self, method: str, sub: str, q: dict, body: Any) -> tuple[int, Any, bytes | None]:
        d = self.store.data
        if sub == "" and method == "GET":
            return 200, {"id": PROJECT_ID, "web_url": d["web_url"], "default_branch": "main",
                         "path_with_namespace": "root/nimbus-factory"}, None
        if sub == "/labels":
            if method == "POST":
                d["labels"].append({"name": body["name"], "color": body["color"]})
                return 201, d["labels"][-1], None
            return 200, d["labels"], None
        if sub == "/issues":
            if method == "POST":
                issue = {"iid": len(d["issues"]) + 1, "title": body["title"],
                         "description": body.get("description", ""), "labels": _labels(body.get("labels")),
                         "state": "opened", "created_at": _now(), "closed_at": None,
                         "web_url": f"{d['web_url']}/-/issues/{len(d['issues']) + 1}"}
                d["issues"].append(issue)
                return 201, issue, None
            want = _labels(q.get("labels"))
            out = [i for i in d["issues"]
                   if (q.get("state", "opened") in ("all", i["state"])) and all(w in i["labels"] for w in want)]
            return 200, sorted(out, key=lambda i: (i["created_at"], i["iid"])), None
        if m := re.match(r"^/issues/(\d+)$", sub):
            issue = self.store.issue(int(m.group(1)))
            if method == "PUT":
                issue["labels"] = [x for x in issue["labels"] if x not in _labels(body.get("remove_labels"))]
                issue["labels"] += [x for x in _labels(body.get("add_labels")) if x not in issue["labels"]]
                if body.get("state_event") == "close":
                    issue["state"], issue["closed_at"] = "closed", _now()
                elif body.get("state_event") == "reopen":
                    issue["state"], issue["closed_at"] = "opened", None
            return 200, issue, None
        if m := re.match(r"^/(issues|merge_requests)/(\d+)/notes$", sub):
            kind = "Issue" if m.group(1) == "issues" else "MergeRequest"
            if method == "POST":
                return 201, self.store._note(kind, int(m.group(2)), body["body"]), None
            return 200, self.store.notes(kind, int(m.group(2))), None
        if sub == "/merge_requests":
            if method == "POST":
                if any(x["source_branch"] == body["source_branch"] and x["state"] == "opened" for x in d["mrs"]):
                    return 409, {"message": ["Another open merge request already exists"]}, None
                iid = len(d["mrs"]) + 1
                mr = {"iid": iid, "title": body["title"], "description": body["description"],
                      "source_branch": body["source_branch"], "target_branch": body["target_branch"],
                      "labels": _labels(body.get("labels")), "state": "opened", "created_at": _now(),
                      "merged_at": None, "closed_at": None, "web_url": f"{d['web_url']}/-/merge_requests/{iid}"}
                d["mrs"].append(mr)
                return 201, mr, None
            out = [x for x in d["mrs"] if (not q.get("source_branch") or x["source_branch"] == q["source_branch"])
                   and q.get("state", "all") in ("all", x["state"])]
            return 200, out, None
        if m := re.match(r"^/merge_requests/(\d+)$", sub):
            mr = self.store.mr(int(m.group(1)))
            if method == "PUT":
                mr.update({k: v for k, v in body.items() if k in ("title", "description")})
            return 200, mr, None
        if sub == "/uploads" and method == "POST":
            name = re.search(rb'filename="([^"]+)"', body).group(1).decode()
            url = f"/uploads/{len(d['uploads']) + 1:032x}/{name}"
            d["uploads"].append(url)
            return 201, {"alt": name, "url": url, "markdown": f"![{name}]({url})"}, None
        if sub == "/pipeline" and method == "POST":
            p = {"id": len(d["pipelines"]) + 1, "ref": body["ref"], "status": "created",
                 "variables": body.get("variables", []), "created_at": _now(),
                 "web_url": f"{d['web_url']}/-/pipelines/{len(d['pipelines']) + 1}"}
            d["pipelines"].append(p)
            return 201, p, None
        if sub == "/pipelines":
            return 200, [p for p in reversed(d["pipelines"]) if not q.get("ref") or p["ref"] == q["ref"]], None
        if re.match(r"^/pipelines/\d+/jobs$", sub):
            return 200, [], None
        if sub == "/pipeline_schedules":
            if method == "POST":
                s = {"id": len(d["schedules"]) + 1, **body}
                d["schedules"].append(s)
                return 201, s, None
            return 200, d["schedules"], None
        if m := re.match(r"^/protected_branches(?:/(.+))?$", sub):
            if method == "DELETE":
                found = d["protected"].pop(unquote(m.group(1) or ""), None)
                return (204, None, b"") if found else (404, {"message": "404 Not found"}, None)
            d["protected"][body["name"]] = body
            return 201, body, None
        if m := re.match(r"^/variables(?:/(.+))?$", sub):
            if method == "GET" and not m.group(1):
                return 200, list(d["variables"].values()), None
            if method == "PUT" and m.group(1) not in d["variables"]:
                return 404, {"message": "404 Variable Not Found"}, None
            d["variables"][body["key"]] = body
            return (200 if method == "PUT" else 201), body, None
        if sub == "/access_tokens" and method == "POST":
            tok = {**body, "id": len(d["tokens"]) + 1, "token": f"fake-project-token-{len(d['tokens']) + 1}"}
            d["tokens"].append(tok)
            return 201, tok, None
        if sub == "/ci/lint" and method == "POST":
            return 200, _lint(body.get("content", "")), None
        if sub == "/repository/branches" and method == "GET":
            names = subprocess.run(["git", "branch", "--list", "--format=%(refname:short)"], cwd=self.store.repo,
                                   capture_output=True, text=True).stdout.split() if self.store.repo else []
            s = q.get("search", "")
            keep = (lambda n: n.startswith(s[1:])) if s.startswith("^") else (lambda n: s in n)
            return 200, [{"name": n} for n in names if keep(n)], None
        if m := re.match(r"^/repository/files/(.+)/raw$", sub):
            if not self.store.repo:
                return 404, {"message": "404 File Not Found"}, None
            proc = subprocess.run(["git", "show", f"{q.get('ref', 'HEAD')}:{unquote(m.group(1))}"],
                                  cwd=self.store.repo, capture_output=True)
            if proc.returncode:
                return 404, {"message": "404 File Not Found"}, None
            return 200, None, proc.stdout
        return 404, {"message": f"404 {method} {sub} not in fake"}, None


def _lint(content: str) -> dict:
    try:
        import yaml
    except ImportError:
        return {"valid": True, "errors": [], "warnings": ["fake lint: pyyaml missing, not parsed"]}
    try:
        doc = yaml.safe_load(content) or {}
    except yaml.YAMLError as exc:
        return {"valid": False, "errors": [f"yaml invalid: {exc}"], "warnings": []}
    reserved = {"stages", "variables", "workflow", "include", "default", "image", "before_script"}
    jobs = [k for k, v in doc.items() if k not in reserved and not k.startswith(".") and isinstance(v, dict)]
    if not jobs and "include" not in doc:
        return {"valid": False, "errors": ["jobs config should contain at least one visible job"],
                "warnings": []}
    return {"valid": True, "errors": [], "warnings": []}


def serve(store: Store) -> tuple[str, ThreadingHTTPServer]:
    """Start the fake on a free localhost port in a daemon thread; returns (url, server)."""
    handler = type("BoundHandler", (Handler,), {"store": store})
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_address[1]}", server
