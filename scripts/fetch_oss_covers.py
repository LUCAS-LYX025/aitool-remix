"""Download GitHub OpenGraph covers for OSS projects into static/oss-covers/.

One-off asset pipeline: reads data.json ossProjects[].cover, fetches each URL
with conservative rate limiting (the upstream opengraph endpoint 429s under
concurrency), downscales to a 640px-wide WebP thumbnail and writes it next to
the static site so both Streamlit and static builds serve covers locally — no
more blank cards on slow / rate-limited networks.

Usage:
    python3 scripts/fetch_oss_covers.py            # fetch missing covers
    python3 scripts/fetch_oss_covers.py --force    # re-fetch all
"""

from __future__ import annotations

import argparse
import json
import re
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "static" / "oss-covers"
DATA = ROOT / "data.json"
MAX_WIDTH = 640
QUALITY = 78
UA = "Mozilla/5.0 (compatible; aitool-remix-cover-fetch/1.0)"


def slug(url: str, fallback: str) -> str:
    """Stable filename from the opengraph URL path (owner/repo)."""
    m = re.search(r"githubassets\.com/\d+/(.+)", url)
    raw = m.group(1) if m else fallback
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", raw).strip("-") or fallback
    return safe[:80]


def fetch(url: str, dest: Path) -> bool:
    """Fetch, downscale and save in memory — no temp files left behind."""
    import io

    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read()
            with Image.open(io.BytesIO(raw)) as im:
                im = im.convert("RGB")
                if im.width > MAX_WIDTH:
                    h = round(im.height * MAX_WIDTH / im.width)
                    im = im.resize((MAX_WIDTH, h), Image.LANCZOS)
                im.save(dest, "WEBP", quality=QUALITY, method=5)
            return True
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                time.sleep(4 * (attempt + 1))
                continue
            print(f"  HTTP {exc.code}: {url}")
            return False
        except Exception as exc:  # noqa: BLE001 - report and continue
            print(f"  retry {attempt + 1}: {type(exc).__name__}: {exc}")
            time.sleep(2 * (attempt + 1))
    return False


_RATE_LOCK = threading.Lock()
_LAST_CALL = [0.0]
_MIN_INTERVAL = 0.55  # ~1.8 req/s globally, keeps the upstream below its 429 threshold


def rate_limit() -> None:
    with _RATE_LOCK:
        wait = _MIN_INTERVAL - (time.monotonic() - _LAST_CALL[0])
        if wait > 0:
            time.sleep(wait)
        _LAST_CALL[0] = time.monotonic()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="re-download existing covers")
    ap.add_argument("--workers", type=int, default=4, help="parallel workers (rate-limited)")
    args = ap.parse_args()

    projects = json.loads(DATA.read_text(encoding="utf-8")).get("ossProjects", [])
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[str, str, Path]] = []
    skipped = 0
    for item in projects:
        url = str(item.get("cover") or "").strip()
        if not url.startswith("https://opengraph.githubassets.com/"):
            continue
        name = slug(url, str(item.get("id") or "cover"))
        dest = OUT_DIR / f"{name}.webp"
        if dest.exists() and not args.force:
            skipped += 1
            continue
        jobs.append((url, name, dest))

    print(f"fetching {len(jobs)} covers ({skipped} already present), {args.workers} workers", flush=True)

    def work(job: tuple[str, str, Path]) -> tuple[str, bool]:
        url, name, dest = job
        rate_limit()
        return name, fetch(url, dest)

    ok = 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(work, job) for job in jobs]
        for n, future in enumerate(as_completed(futures), 1):
            name, success = future.result()
            ok += int(success)
            print(f"[{n:>3}/{len(jobs)}] {name}: {'ok' if success else 'FAILED'}", flush=True)

    print(f"done: {ok} downloaded, {len(jobs) - ok} failed, {skipped} already present")
    print(f"output: {OUT_DIR}")


if __name__ == "__main__":
    main()
