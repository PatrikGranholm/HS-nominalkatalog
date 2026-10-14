"""Shared, throttled HTTP client for KB's APIs (data.kb.se, digitalt.kb.se).

KB rate-limits aggressively (HTTP 429 at ~8 parallel requests), so all
requests go through one client that keeps a minimum interval between calls
and backs off on 429/5xx.
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CACHE = ROOT / "cache"

DATASET = "https://data.kb.se/dataset/r579793bp8stvlg8"
SEARCH_URL = "https://data.kb.se/search"
MANIFEST_URL = "https://digitalt.kb.se/{dark_id}/manifest.jsonld"
DIGITALT_URL = "https://digitalt.kb.se/{dark_id}"

USER_AGENT = "HS-nominalkatalog/0.1 (+https://github.com/patrikgranholm/HS-nominalkatalog)"


class KBClient:
    def __init__(self, min_interval: float = 1.0, max_retries: int = 6):
        self.min_interval = min_interval
        self.max_retries = max_retries
        self._last = 0.0
        self._lock = threading.Lock()  # throttle is shared between threads
        self.http = httpx.Client(
            headers={"User-Agent": USER_AGENT},
            timeout=60,
            follow_redirects=True,
        )

    def get(self, url: str, **kwargs) -> httpx.Response:
        delay = 5.0
        for attempt in range(self.max_retries + 1):
            with self._lock:
                wait = self.min_interval - (time.monotonic() - self._last)
                if wait > 0:
                    time.sleep(wait)
                self._last = time.monotonic()
            try:
                r = self.http.get(url, **kwargs)
            except httpx.TransportError:
                if attempt == self.max_retries:
                    raise
                time.sleep(delay)
                delay *= 2
                continue
            if r.status_code == 429 or r.status_code >= 500:
                if attempt == self.max_retries:
                    r.raise_for_status()
                retry_after = r.headers.get("Retry-After")
                time.sleep(float(retry_after) if retry_after and retry_after.isdigit() else delay)
                delay *= 2
                continue
            r.raise_for_status()
            return r
        raise RuntimeError("unreachable")

    def get_json(self, url: str, **kwargs):
        headers = {"Accept": "application/json", **kwargs.pop("headers", {})}
        return self.get(url, headers=headers, **kwargs).json()


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, obj, indent: int | None = 1) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=indent), encoding="utf-8")
    tmp.replace(path)


def load_boxes() -> list[dict]:
    return read_json(DATA / "boxes.json")


def load_cards(box_no: int) -> list[dict]:
    return read_json(DATA / "cards" / f"{box_no:02d}.json")


def box_selection(arg: str | None) -> list[int]:
    """Parse '1', '1,2', '1-3' or 'all' into box numbers."""
    boxes = [b["box"] for b in load_boxes()]
    if not arg or arg == "all":
        return boxes
    out: list[int] = []
    for part in arg.split(","):
        if "-" in part:
            a, b = part.split("-")
            out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return [b for b in out if b in boxes]
