"""Minimal GitLab REST v4 client (standard library only).

Authenticates with a personal or project access token (`PRIVATE-TOKEN`). The factory needs:
issues and notes, labels, merge requests and notes, uploads, pipelines and schedules, the CI lint
API, and raw files. Every method returns parsed JSON.
"""

from __future__ import annotations

import json
import mimetypes
import uuid
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen


class GitLabError(RuntimeError):
    def __init__(self, status: int, message: str):
        super().__init__(f"GitLab API {status}: {message}")
        self.status = status


class GitLab:
    def __init__(self, url: str, token: str, project: str):
        if not url or not token or not project:
            raise GitLabError(0, "set ADLC_GITLAB_URL, ADLC_GITLAB_TOKEN and ADLC_PROJECT "
                                 "(in CI: the ADLC_GITLAB_TOKEN variable; see README)")
        self.api = url.rstrip("/") + "/api/v4"
        self.token = token
        self.project = project
        self._project_info: dict[str, Any] | None = None

    # --- transport ------------------------------------------------------------------------

    def request(self, method: str, path: str, data: dict | None = None,
                params: dict | None = None, raw: bool = False,
                body: bytes | None = None, content_type: str | None = None) -> Any:
        url = self.api + path + (("?" + urlencode(params, doseq=True)) if params else "")
        headers = {"PRIVATE-TOKEN": self.token}
        if data is not None:
            body = json.dumps(data).encode()
            content_type = "application/json"
        if content_type:
            headers["Content-Type"] = content_type
        req = Request(url, data=body, method=method, headers=headers)
        try:
            with urlopen(req, timeout=60) as resp:
                payload = resp.read()
        except HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:500]
            raise GitLabError(exc.code, f"{method} {path}: {detail}") from None
        if raw:
            return payload
        return json.loads(payload) if payload else None

    def _p(self, suffix: str = "") -> str:
        return f"/projects/{quote(str(self.project), safe='')}{suffix}"

    def _all(self, path: str, params: dict | None = None) -> list[dict]:
        out, page = [], 1
        while True:
            batch = self.request("GET", path, params={**(params or {}), "per_page": 100, "page": page})
            out += batch
            if len(batch) < 100:
                return out
            page += 1

    # --- project ----------------------------------------------------------------------------

    def project_info(self) -> dict[str, Any]:
        if self._project_info is None:
            self._project_info = self.request("GET", self._p())
        return self._project_info

    def web_url(self) -> str:
        return self.project_info()["web_url"]

    def blob_url(self, ref: str, path: str) -> str:
        return f"{self.web_url()}/-/blob/{ref}/{path}"

    # --- labels -----------------------------------------------------------------------------

    def ensure_labels(self, labels: dict[str, str]) -> None:
        existing = {lb["name"] for lb in self._all(self._p("/labels"))}
        for name, color in labels.items():
            if name not in existing:
                self.request("POST", self._p("/labels"), {"name": name, "color": color})

    # --- issues -----------------------------------------------------------------------------

    def create_issue(self, title: str, description: str, labels: list[str]) -> dict:
        return self.request("POST", self._p("/issues"),
                            {"title": title, "description": description, "labels": ",".join(labels)})

    def issue(self, iid: int) -> dict:
        return self.request("GET", self._p(f"/issues/{iid}"))

    def issues(self, labels: str | None = None, state: str = "opened") -> list[dict]:
        params: dict[str, Any] = {"state": state, "order_by": "created_at", "sort": "asc"}
        if labels:
            params["labels"] = labels
        return self._all(self._p("/issues"), params)

    def update_issue(self, iid: int, add: list[str] = (), remove: list[str] = (),
                     state_event: str | None = None) -> dict:
        data: dict[str, Any] = {}
        if add:
            data["add_labels"] = ",".join(add)
        if remove:
            data["remove_labels"] = ",".join(remove)
        if state_event:
            data["state_event"] = state_event
        return self.request("PUT", self._p(f"/issues/{iid}"), data)

    def comment_issue(self, iid: int, body: str) -> dict:
        return self.request("POST", self._p(f"/issues/{iid}/notes"), {"body": body})

    def issue_notes(self, iid: int) -> list[dict]:
        return self._all(self._p(f"/issues/{iid}/notes"), {"sort": "asc"})

    # --- merge requests ---------------------------------------------------------------------

    def find_mr(self, source_branch: str, state: str = "all") -> dict | None:
        mrs = self.request("GET", self._p("/merge_requests"),
                           params={"source_branch": source_branch, "state": state})
        return mrs[0] if mrs else None

    def merge_requests(self, state: str = "all") -> list[dict]:
        return self._all(self._p("/merge_requests"), {"state": state})

    def create_mr(self, source: str, target: str, title: str, description: str,
                  labels: list[str]) -> dict:
        return self.request("POST", self._p("/merge_requests"), {
            "source_branch": source, "target_branch": target, "title": title,
            "description": description, "labels": ",".join(labels),
            "remove_source_branch": False})

    def update_mr(self, mr_iid: int, **fields: Any) -> dict:
        return self.request("PUT", self._p(f"/merge_requests/{mr_iid}"), fields)

    def comment_mr(self, mr_iid: int, body: str) -> dict:
        return self.request("POST", self._p(f"/merge_requests/{mr_iid}/notes"), {"body": body})

    def mr_notes(self, mr_iid: int) -> list[dict]:
        return self._all(self._p(f"/merge_requests/{mr_iid}/notes"), {"sort": "asc"})

    def upload(self, path: Path) -> dict:
        """Upload a file to the project; returns {'markdown': '![name](/uploads/...)', 'url': ...}."""
        boundary = uuid.uuid4().hex
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; "
                f"filename=\"{path.name}\"\r\nContent-Type: {ctype}\r\n\r\n").encode()
        body += path.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
        return self.request("POST", self._p("/uploads"), body=body,
                            content_type=f"multipart/form-data; boundary={boundary}")

    # --- project setup: protected branches, variables, access tokens -------------------------

    def protect_branch(self, name: str, push: int, merge: int, allow_force_push: bool = False) -> dict:
        """(Re)protect a branch or wildcard; access levels: 0 no one, 30 Developer, 40 Maintainer."""
        try:
            self.request("DELETE", self._p(f"/protected_branches/{quote(name, safe='')}"))
        except GitLabError as exc:
            if exc.status != 404:
                raise
        return self.request("POST", self._p("/protected_branches"), {
            "name": name, "push_access_level": push, "merge_access_level": merge,
            "allow_force_push": allow_force_push})

    def variable_keys(self) -> set[str]:
        return {v["key"] for v in self._all(self._p("/variables"), {})}

    def set_variable(self, key: str, value: str, masked: bool = False, protected: bool = False) -> dict:
        data = {"key": key, "value": value, "masked": masked, "protected": protected}
        try:
            return self.request("PUT", self._p(f"/variables/{key}"), data)
        except GitLabError as exc:
            if exc.status != 404:
                raise
        return self.request("POST", self._p("/variables"), data)

    def create_project_token(self, name: str, scopes: list[str], access_level: int, expires_at: str) -> dict:
        return self.request("POST", self._p("/access_tokens"), {
            "name": name, "scopes": scopes, "access_level": access_level, "expires_at": expires_at})

    # --- pipelines, schedules, lint, files --------------------------------------------------

    def create_pipeline(self, ref: str, variables: dict[str, str]) -> dict:
        return self.request("POST", self._p("/pipeline"), {
            "ref": ref, "variables": [{"key": k, "value": v} for k, v in variables.items()]})

    def pipelines(self, ref: str | None = None) -> list[dict]:
        params = {"order_by": "id", "sort": "desc", "per_page": 20}
        if ref:
            params["ref"] = ref
        return self.request("GET", self._p("/pipelines"), params=params)

    def pipeline_jobs(self, pipeline_id: int) -> list[dict]:
        return self._all(self._p(f"/pipelines/{pipeline_id}/jobs"))

    def schedules(self) -> list[dict]:
        return self._all(self._p("/pipeline_schedules"))

    def create_schedule(self, description: str, ref: str, cron: str) -> dict:
        return self.request("POST", self._p("/pipeline_schedules"), {
            "description": description, "ref": ref, "cron": cron, "cron_timezone": "UTC",
            "active": True})

    def ci_lint(self, content: str) -> dict:
        return self.request("POST", self._p("/ci/lint"), {"content": content})

    def branches(self, search: str) -> list[str]:
        """Branch names matching GitLab's branch search (`^prefix` anchors at the start)."""
        return [b["name"] for b in self._all(self._p("/repository/branches"), {"search": search})]

    def raw_file(self, path: str, ref: str) -> bytes:
        return self.request("GET", self._p(f"/repository/files/{quote(path, safe='')}/raw"),
                            params={"ref": ref}, raw=True)

    def git_push_url(self) -> str:
        """HTTP remote with the token, built from the API host (in CI: the in-network URL)."""
        base = self.api.removesuffix("/api/v4")
        scheme, _, host = base.partition("://")
        return f"{scheme}://oauth2:{self.token}@{host}/{self.project_info()['path_with_namespace']}.git"
