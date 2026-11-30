"""Offline link-liveness checker for data.json entries.

Concurrent HEAD->GET probe of every card URL. Anti-bot and paywalled hosts
return 403/429 without being dead, so failures are grouped by status and the
script only treats hard failures (404/410/5xx) as actionable. Use it before
committing new entries; tune --ignore to match your network.

Usage:
    python3 scripts/check_links.py                 # probe all sections
    python3 scripts/check_links.py --section aiTools
    python3 scripts/check_links.py --timeout 10 --workers 16
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data.json"
SECTIONS = ["aiTools", "prompts", "skills", "mcps", "testTools", "learningSites", "openClaw"]
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/126"}


def probe(url: str, timeout: float) -> str:
    """Return a status label: 'ok' | 'soft' (anti-bot etc.) | 'dead:<reason>'."""
    for method in ("HEAD", "GET"):
        try:
            req = urllib.request.Request(url, headers=UA, method=method)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return "ok" if resp.status < 400 else f"dead:{resp.status}"
        except urllib.error.HTTPError as e:
            if method == "GET":
                if e.code in (403, 429, 401):
                    return "soft"
                return f"dead:{e.code}"
        except Exception as exc:  # noqa: BLE001
            if method == "GET":
                return f"unreachable:{type(exc).__name__}"
    return "unreachable:unknown"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--section", choices=SECTIONS, default=None)
    ap.add_argument("--timeout", type=float, default=8.0)
    ap.add_argument("--workers", type=int, default=16)
    args = ap.parse_args()

    data = json.loads(DATA.read_text(encoding="utf-8"))
    sections = [args.section] if args.section else SECTIONS
    entries = [(sec, item) for sec in sections for item in data.get(sec, [])]
    print(f"probing {len(entries)} URLs ({', '.join(sections)}) ...")

    def work(pair):
        sec, item = pair
        return sec, item.get("name", ""), str(item.get("url", "")), probe(str(item.get("url", "")), args.timeout)

    dead, soft, unreachable = [], [], []
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        for sec, name, url, status in ex.map(work, entries):
            if status == "ok":
                continue
            row = f"[{sec}] {name}  {url}"
            if status.startswith("dead:"):
                dead.append((status, row))
            elif status == "soft":
                soft.append(row)
            else:
                unreachable.append((status, row))

    if dead:
        print(f"\n== likely dead ({len(dead)}) ==")
        for status, row in sorted(dead):
            print(f"  {status:<14} {row}")
    if soft:
        print(f"\n== anti-bot / rate-limited, verify manually ({len(soft)}) ==")
        for row in sorted(soft):
            print(f"  {row}")
    if unreachable:
        print(f"\n== unreachable from this network, NOT necessarily dead ({len(unreachable)}) ==")
        for status, row in sorted(unreachable, key=lambda x: x[1]):
            print(f"  {status:<24} {row}")

    print(f"\nsummary: dead={len(dead)} soft={len(soft)} unreachable={len(unreachable)}")
    return 1 if dead else 0


if __name__ == "__main__":
    sys.exit(main())
