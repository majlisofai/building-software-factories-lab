"""Small GitHub REST client used by the ADLC factory.

Raw GitHub responses are normalized here so the factory only depends on its compact issue,
pull-request, workflow-run, and comment shapes.
"""

from __future__ import annotations

import json
from typing import Any
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen


class GitHubError(RuntimeError):
    def __init__(self, status: int, message: str):
        super().__init__(f"GitHub API {status}: {message}")
        self.status = status


class GitHub:
    def __init__(self, api_url: str, token: str, repository: str):
        if not api_url or not token or not repository:
            raise GitHubError(0, "set GITHUB_API_URL, GITHUB_TOKEN and GITHUB_REPOSITORY "
                                 "(or use ADLC_OFFLINE=1)")
        self.api = api_url.rstrip("/")
        self.token = token
        self.repository = repository
        self._repository_info: dict[str, Any] | None = None

    def request(self, method: str, path: str, data: dict | None = None,
                params: dict | None = None, raw: bool = False) -> Any:
        url = self.api + path + (("?" + urlencode(params, doseq=True)) if params else "")
        body = json.dumps(data).encode() if data is not None else None
        headers = {
            "Accept": "application/vnd.github.raw+json" if raw else "application/vnd.github+json",
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
            "User-Agent": "adlc-software-factory",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        req = Request(url, data=body, method=method, headers=headers)
        try:
            with urlopen(req, timeout=60) as response:
                payload = response.read()
        except HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:500]
            raise GitHubError(exc.code, f"{method} {path}: {detail}") from None
        if raw:
            return payload
        return json.loads(payload) if payload else None

    def _r(self, suffix: str = "") -> str:
        owner, _, name = self.repository.partition("/")
        if not owner or not name:
            raise GitHubError(0, "GITHUB_REPOSITORY must be owner/name")
        return f"/repos/{quote(owner, safe='')}/{quote(name, safe='')}{suffix}"

    def _all(self, path: str, params: dict | None = None) -> list[dict]:
        out: list[dict] = []
        page = 1
        while True:
            batch = self.request("GET", path, params={**(params or {}), "per_page": 100, "page": page})
            out.extend(batch)
            if len(batch) < 100:
                return out
            page += 1

    @staticmethod
    def _labels(raw: list[Any]) -> list[str]:
        return [item["name"] if isinstance(item, dict) else item for item in raw]

    def _issue(self, raw: dict) -> dict:
        return {
            "number": raw["number"], "title": raw["title"], "body": raw.get("body") or "",
            "labels": self._labels(raw.get("labels", [])), "state": raw["state"],
            "created_at": raw.get("created_at"), "closed_at": raw.get("closed_at"),
            "html_url": raw.get("html_url", ""),
        }

    def _pull(self, raw: dict) -> dict:
        state = "merged" if raw.get("merged_at") else raw["state"]
        return {
            "number": raw["number"], "title": raw["title"], "body": raw.get("body") or "",
            "head_branch": raw["head"]["ref"], "base_branch": raw["base"]["ref"],
            "state": state, "created_at": raw.get("created_at"),
            "merged_at": raw.get("merged_at"), "closed_at": raw.get("closed_at"),
            "html_url": raw.get("html_url", ""), "head_sha": raw.get("head", {}).get("sha"),
        }

    def repository_info(self) -> dict[str, Any]:
        if self._repository_info is None:
            self._repository_info = self.request("GET", self._r())
        return self._repository_info

    def web_url(self) -> str:
        return self.repository_info()["html_url"]

    def blob_url(self, ref: str, path: str) -> str:
        return f"{self.web_url()}/blob/{quote(ref, safe='/')}/{quote(path, safe='/')}"

    def ensure_labels(self, labels: dict[str, str]) -> None:
        existing = {label["name"] for label in self._all(self._r("/labels"))}
        for name, color in labels.items():
            if name not in existing:
                self.request("POST", self._r("/labels"), {"name": name, "color": color.lstrip("#")})

    def create_issue(self, title: str, body: str, labels: list[str]) -> dict:
        return self._issue(self.request("POST", self._r("/issues"),
                                        {"title": title, "body": body, "labels": labels}))

    def issue(self, number: int) -> dict:
        return self._issue(self.request("GET", self._r(f"/issues/{number}")))

    def issues(self, labels: str | None = None, state: str = "open") -> list[dict]:
        params: dict[str, Any] = {"state": state, "sort": "created", "direction": "asc"}
        if labels:
            params["labels"] = labels
        return [self._issue(item) for item in self._all(self._r("/issues"), params)
                if "pull_request" not in item]

    def update_issue(self, number: int, add: list[str] = (), remove: list[str] = (),
                     state: str | None = None) -> dict:
        current = self.issue(number)
        labels = [label for label in current["labels"] if label not in remove]
        labels.extend(label for label in add if label not in labels)
        data: dict[str, Any] = {"labels": labels}
        if state:
            data["state"] = state
        return self._issue(self.request("PATCH", self._r(f"/issues/{number}"), data))

    def comment_issue(self, number: int, body: str) -> dict:
        return self.request("POST", self._r(f"/issues/{number}/comments"), {"body": body})

    def issue_comments(self, number: int) -> list[dict]:
        return self._all(self._r(f"/issues/{number}/comments"), {"direction": "asc"})

    def find_pr(self, head_branch: str, state: str = "all") -> dict | None:
        pulls = self.pull_requests(state=state, head_branch=head_branch)
        return pulls[0] if pulls else None

    def pull_requests(self, state: str = "all", head_branch: str | None = None) -> list[dict]:
        params: dict[str, Any] = {"state": state, "sort": "created", "direction": "asc"}
        if head_branch:
            params["head"] = f"{self.repository.split('/', 1)[0]}:{head_branch}"
        return [self._pull(item) for item in self._all(self._r("/pulls"), params)]

    def create_pr(self, head: str, base: str, title: str, body: str) -> dict:
        return self._pull(self.request("POST", self._r("/pulls"),
                                       {"head": head, "base": base, "title": title, "body": body}))

    def update_pr(self, number: int, **fields: Any) -> dict:
        return self._pull(self.request("PATCH", self._r(f"/pulls/{number}"), fields))

    def comment_pr(self, number: int, body: str) -> dict:
        return self.comment_issue(number, body)

    def pr_comments(self, number: int) -> list[dict]:
        return self.issue_comments(number)

    def dispatch_workflow(self, workflow: str, ref: str, inputs: dict[str, str]) -> dict:
        self.request("POST", self._r(f"/actions/workflows/{quote(workflow, safe='')}/dispatches"),
                     {"ref": ref, "inputs": inputs})
        runs = self.workflow_runs(workflow=workflow, branch=ref, event="workflow_dispatch")
        if runs:
            return runs[0]
        return {"id": None, "head_branch": ref,
                "html_url": f"{self.web_url()}/actions/workflows/{workflow}"}

    def workflow_runs(self, workflow: str | None = None, branch: str | None = None,
                      event: str | None = None) -> list[dict]:
        suffix = f"/actions/workflows/{quote(workflow, safe='')}/runs" if workflow else "/actions/runs"
        params = {key: value for key, value in {"branch": branch, "event": event}.items() if value}
        payload = self.request("GET", self._r(suffix), params={**params, "per_page": 100})
        return payload.get("workflow_runs", [])

    def workflow_jobs(self, run_id: int) -> list[dict]:
        payload = self.request("GET", self._r(f"/actions/runs/{run_id}/jobs"), params={"per_page": 100})
        return payload.get("jobs", [])

    def variable_names(self) -> set[str]:
        payload = self.request("GET", self._r("/actions/variables"), params={"per_page": 100})
        return {item["name"] for item in payload.get("variables", [])}

    def set_variable(self, name: str, value: str) -> None:
        data = {"name": name, "value": value}
        try:
            self.request("PATCH", self._r(f"/actions/variables/{quote(name, safe='')}"), data)
        except GitHubError as exc:
            if exc.status != 404:
                raise
            self.request("POST", self._r("/actions/variables"), data)

    def protect_branch(self, branch: str, required_check: str) -> dict:
        return self.request("PUT", self._r(f"/branches/{quote(branch, safe='')}/protection"), {
            "required_status_checks": {"strict": True, "contexts": [required_check]},
            "enforce_admins": False,
            "required_pull_request_reviews": {"required_approving_review_count": 1},
            "restrictions": None,
            "allow_force_pushes": False,
            "allow_deletions": False,
        })

    def branches(self, prefix: str) -> list[str]:
        path = self._r(f"/git/matching-refs/heads/{quote(prefix, safe='/')}")
        return [item["ref"].removeprefix("refs/heads/") for item in self._all(path)]

    def raw_file(self, path: str, ref: str) -> bytes:
        return self.request("GET", self._r(f"/contents/{quote(path, safe='/')}"),
                            params={"ref": ref}, raw=True)

