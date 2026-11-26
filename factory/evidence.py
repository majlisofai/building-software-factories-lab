"""Evidence: start the product's web view and take Playwright screenshots of its pages.

The approver sees the product working in the merge request without running it.
"""

from __future__ import annotations

import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen


class EvidenceError(RuntimeError):
    pass


def start_app(root: Path, port: int, data_dir: Path, log: Path) -> subprocess.Popen:
    log.parent.mkdir(parents=True, exist_ok=True)
    fh = log.open("w")
    return subprocess.Popen([sys.executable, "-m", "product.web", "--port", str(port), "--data",
                             str(data_dir)], cwd=root, stdout=fh, stderr=subprocess.STDOUT)


def wait_healthy(base: str, proc: subprocess.Popen, timeout: float = 30) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise EvidenceError(f"app exited with code {proc.returncode}")
        try:
            with urlopen(f"{base}/healthz", timeout=2) as resp:
                if resp.status == 200:
                    return
        except (URLError, ConnectionError, OSError):
            pass
        time.sleep(0.5)
    raise EvidenceError(f"app did not answer {base}/healthz within {timeout:.0f}s")


def first_subscriber(base: str) -> str | None:
    with urlopen(f"{base}/", timeout=10) as resp:
        html = resp.read().decode("utf-8", errors="replace")
    m = re.search(r'href="/subscribers/([^"/?#]+)"', html)
    return m.group(1) if m else None


def pages(templates: tuple[str, ...], base: str) -> list[str]:
    out = []
    sub = None
    for t in templates:
        if "{subscriber}" in t:
            sub = sub or first_subscriber(base)
            if not sub:
                continue
            t = t.replace("{subscriber}", sub)
        out.append(t)
    return out


def screenshot_name(i: int, page: str, name: str | None = None) -> str:
    stem = re.sub(r"[^a-z0-9]+", "-", (name or page).lower()).strip("-") or "index"
    return f"{i:02d}-{stem[:40]}.png"


def screenshots(base: str, paths: list[str], out_dir: Path,
                names: list[str] | None = None) -> list[tuple[str, Path, str]]:
    """(page, png, title) per page, in order. Needs `playwright` and its Chromium."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise EvidenceError("playwright is not installed: pip install -r requirements-evidence.txt "
                            "&& python -m playwright install chromium (the CI image has it)") from exc
    out_dir.mkdir(parents=True, exist_ok=True)
    shots = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        for i, path in enumerate(paths, 1):
            resp = page.goto(base + path, wait_until="networkidle")
            if resp is None or resp.status >= 400:
                raise EvidenceError(f"{path} answered {resp.status if resp else 'nothing'}")
            png = out_dir / screenshot_name(i, path, names[i - 1] if names else None)
            page.screenshot(path=str(png), full_page=True)
            shots.append((path, png, page.title()))
        browser.close()
    return shots
