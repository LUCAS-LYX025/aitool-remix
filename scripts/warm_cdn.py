"""Warm the jsDelivr CDN cache for the pinned immutable tag (#271 follow-up).

Background
----------
When Streamlit Cloud refuses to serve ``/app/static/``, ``app.py`` falls back
to the jsDelivr mirror at ``https://cdn.jsdelivr.net/gh/{repo}@{tag}/static/``.
A freshly pushed tag is NOT yet cached by jsDelivr's edge nodes: the first
request triggers a GitHub origin fetch and, during that cold window, returns
404.  The fallback then loses ``header.css`` and the whole UI renders unstyled
(plain text, broken images, native radio tabs) — exactly what a user saw right
after v2.0.5 shipped.

This script proactively GETs every ``static/`` asset so the cold origin fetch
happens before any real user arrives.  It is invoked automatically on every
``v*`` tag push by ``.github/workflows/cdn-warm.yml`` and can also be run by
hand after pushing a tag.  It is safe to run repeatedly (idempotent GET).

Design
------
* CDN repo/version/tag are read from ``app.py`` — the single source of truth,
  identical to ``check_cdn_version.py``.  No version is hardcoded here.
* ``--core`` warms only critical render resources (header/sidebar CSS, brand
  SVGs, background images) — those are what cause a "styles completely gone"
  regression.  Default warms every file under ``static/`` (icons + covers too).
* Each asset is fetched concurrently, with retries and exponential backoff,
  and the HTTP status + Content-Type are checked (a jsDelivr 404 is HTML, not
  the expected CSS/SVG/image).

Usage
-----
    python3 scripts/warm_cdn.py                 # warm all static/ assets
    python3 scripts/warm_cdn.py --core          # only critical render assets
    python3 scripts/warm_cdn.py --dry-run       # list URLs, no requests
    python3 scripts/warm_cdn.py --concurrency 12 --retries 4 --timeout 30

Exit code is 0 only when every requested asset returned a healthy 200.
"""

from __future__ import annotations

import argparse
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP_PY = ROOT / "app.py"
STATIC_DIR = ROOT / "static"

# Critical render resources: losing any of these produces a visibly broken UI
# (unstyled text / broken layout).  Icons and OSS covers degrade gracefully to
# text initials, so they are only warmed in the default full mode.
CORE_PATTERNS = (
    "header.*.css",
    "sidebar-icons.*.css",
    "logo-remix.*.svg",
    "sidebar-logo.*.svg",
    "sidebar-logo-dark.*.svg",
    "sidebar-mark.svg",
    "blury-shape-bg-*.png",
    "promo-csdn.png",
    "promo-wechat.jpg",
)

_BODY_MISS = b"couldn't find the requested file"


def read_cdn_config() -> tuple[str, str]:
    """Return (CDN_REPO, CDN_VERSION) parsed from app.py (single source of truth)."""
    source = APP_PY.read_text(encoding="utf-8")
    repo = re.search(r'^CDN_REPO\s*=\s*["\']([^"\']+)["\']', source, re.M)
    version = re.search(r'^CDN_VERSION\s*=\s*["\']([^"\']+)["\']', source, re.M)
    if not repo or not version:
        raise ValueError("app.py must define CDN_REPO and CDN_VERSION constants")
    return repo.group(1), version.group(1)


def build_base_url(repo: str, version: str) -> str:
    """Build the immutable jsDelivr tag URL for the static/ directory."""
    return f"https://cdn.jsdelivr.net/gh/{repo}@{version}/static/"


def collect_files(core_only: bool) -> list[Path]:
    """List static/ files to warm. Core mode returns only render-critical assets."""
    if not STATIC_DIR.is_dir():
        return []
    if core_only:
        found: set[Path] = set()
        for pattern in CORE_PATTERNS:
            found.update(p for p in STATIC_DIR.glob(pattern) if p.is_file())
        return sorted(found)
    return sorted(p for p in STATIC_DIR.rglob("*") if p.is_file())


def looks_ok(status: int, content_type: str, body_head: bytes) -> bool:
    """A jsDelivr 404 is an HTML error page / body marker, not a real asset.

    Note: application/json is a VALID asset type here (news_snapshot_seed.json)
    and must pass — only text/html and the jsDelivr "Couldn't find..." body
    marker identify a cold-cache 404.
    """
    if status != 200:
        return False
    if "text/html" in content_type.lower():
        return False
    if _BODY_MISS in body_head.lower():
        return False
    return True


def fetch_one(url: str, timeout: int, retries: int) -> tuple[bool, str]:
    """GET one asset with retries; return (ok, detail) for reporting."""
    last = "no attempt"
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "cdn-warm/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                status = resp.status
                content_type = resp.headers.get("Content-Type", "")
                body_head = resp.read(256)
            if looks_ok(status, content_type, body_head):
                return True, f"{status} {content_type}"
            last = f"{status} {content_type} (not the asset)"
        except Exception as exc:  # network / timeout / HTTPError
            last = f"{type(exc).__name__}: {exc}"
        if attempt < retries - 1:
            time.sleep(0.5 * (2**attempt))  # 0.5s, 1s, 2s, ...
    return False, last


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--core", action="store_true", help="only warm critical render assets")
    parser.add_argument("--concurrency", type=int, default=8, help="parallel workers (default 8)")
    parser.add_argument("--retries", type=int, default=4, help="attempts per asset (default 4)")
    parser.add_argument("--timeout", type=int, default=30, help="per-request timeout seconds")
    parser.add_argument("--dry-run", action="store_true", help="print URLs without requesting")
    args = parser.parse_args()

    try:
        repo, version = read_cdn_config()
    except (ValueError, OSError) as exc:
        print(f"FAIL: could not read CDN config: {exc}")
        return 2
    base = build_base_url(repo, version)
    files = collect_files(args.core)
    if not files:
        print("FAIL: no static/ assets found to warm")
        return 2

    tasks = [(base + p.relative_to(STATIC_DIR).as_posix(), p.name) for p in files]
    mode = "core" if args.core else "all"
    print(f"CDN warm: {len(tasks)} assets @ {version} (mode={mode}, concurrency={args.concurrency})")

    if args.dry_run:
        for url, _ in tasks[:20]:
            print("  " + url)
        if len(tasks) > 20:
            print(f"  ... and {len(tasks) - 20} more")
        return 0

    failed: list[tuple[str, str]] = []
    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        futures = {
            pool.submit(fetch_one, url, args.timeout, args.retries): (url, name)
            for url, name in tasks
        }
        for fut in as_completed(futures):
            url, name = futures[fut]
            ok, detail = fut.result()
            if not ok:
                failed.append((name, detail))

    total = len(tasks)
    ok_count = total - len(failed)
    print(f"CDN warm result: {ok_count}/{total} OK @ {version}")
    for name, detail in failed[:30]:
        print(f"  FAIL {name}: {detail}")
    if len(failed) > 30:
        print(f"  ... and {len(failed) - 30} more failures")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
