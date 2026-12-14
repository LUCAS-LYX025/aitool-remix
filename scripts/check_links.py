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
import html
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data.json"
SECTIONS = [
    "aiTools", "aiResources", "techResources",  # live catalogue (v1.7+)
    "testTools", "learningSites",               # legacy sections still validated
    "prompts", "skills", "mcps", "openClaw",    # legacy mirrors folded into aiResources
]
# A bare User-Agent is not enough: several WAFs (arc.tencent.com, soloist.ai)
# answer 404/406 to a request that lacks Accept / Accept-Language, so the probe
# reports a healthy site as dead. Send the header set a real browser sends.
# Keep Accept-Encoding at identity — the body is parsed for <title>, so we do not
# want a gzip payload urllib will not decode.
UA = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Accept-Encoding": "identity",
}
# #130: a cross-host redirect is not automatically rot — most are renames. But
# when the landing page is a parking/gambling template the domain was sold off,
# and the card is worse than a 404 because it looks alive. Match the <title>.
PARKED_RE = re.compile(
    r"slot|gacor|judi|togel|situs|maxwin|rtp\s*tinggi|bet\d{2,}|hoki\d*"
    r"|domain (is )?for sale|buy this domain|this domain is parked|域名出售|域名停放",
    re.I,
)


def _page_title(url: str, timeout: float) -> str:
    """Best-effort <title> of a landing page; empty string when unavailable."""
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(120000).decode("utf-8", "ignore")
    except Exception:  # noqa: BLE001
        return ""
    m = re.search(r"<title[^>]*>(.*?)</title>", raw, re.S | re.I)
    if not m:
        return ""
    return html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip()


META_DESCRIPTION_RE = re.compile(
    r"<meta\b[^>]*\bname\s*=\s*['\"]description['\"][^>]*\bcontent\s*=\s*['\"]([^'\"]*)['\"]",
    re.I,
)


def _meta_snapshot(url: str, timeout: float) -> dict:
    """Best-effort {title, description} of a landing page for content-refresh review.

    This is deliberately read-only: entries are never rewritten from scraped
    text. Anti-bot pages usually return an empty or generic title, which is
    filtered out by `is_meaningful_meta` before it reaches the review list.
    """
    result = {"title": "", "description": ""}
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(120000).decode("utf-8", "ignore")
    except Exception:  # noqa: BLE001
        return result
    tm = re.search(r"<title[^>]*>(.*?)</title>", raw, re.S | re.I)
    if tm:
        title = html.unescape(re.sub(r"<[^>]+>", "", tm.group(1)))
        result["title"] = re.sub(r"\s+", " ", title).strip()[:120]
    dm = META_DESCRIPTION_RE.search(raw)
    if dm:
        result["description"] = re.sub(r"\s+", " ", html.unescape(dm.group(1))).strip()[:200]
    return result


def is_meaningful_meta(text: str) -> bool:
    """Skip empty, tracking or anti-bot placeholders in change detection."""
    folded = re.sub(r"\s+", "", str(text or "")).lower()
    if len(folded) < 4:
        return False
    return folded not in {"justamoment", "accessdenied", "pleasewait", "403forbidden", "error"}


def content_changes(snapshot: dict, previous: dict | None) -> list[dict]:
    """Compare a fresh meta snapshot with the committed baseline."""
    old = (previous or {}).get("sites") or {}
    changes = []
    for url, meta in (snapshot.get("sites") or {}).items():
        before = old.get(url)
        if not before:
            continue
        for field in ("title", "description"):
            now, was = str(meta.get(field) or ""), str(before.get(field) or "")
            if now == was or not is_meaningful_meta(now) or not is_meaningful_meta(was):
                continue
            changes.append({"url": url, "field": field, "was": was, "now": now})
    return changes


def _bare_host(url: str) -> str:
    """Normalised host (no www., no port) used for redirect-ownership checks."""
    host = urllib.parse.urlparse(url).netloc.lower().split(":")[0]
    return host[4:] if host.startswith("www.") else host


def probe(url: str, timeout: float) -> tuple[str, str]:
    """Return (status, final_url).

    status is 'ok' | 'soft' | 'redirect:<orig>→<final>' | 'dead:...' | 'unreachable:...'.
    A 'redirect' status flags that the URL settled on a DIFFERENT host — the
    classic silent-rot case (e.g. mcp.run → turbomcp.ai) that a bare 200 hides.
    """
    for method in ("HEAD", "GET"):
        try:
            req = urllib.request.Request(url, headers=UA, method=method)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                final = resp.geturl()
                if resp.status >= 400:
                    return ("soft" if resp.status == 444 else f"dead:{resp.status}"), final
                if _bare_host(final) != _bare_host(url):
                    title = _page_title(final, timeout)
                    if title and PARKED_RE.search(title):
                        return f"hijacked:{_bare_host(url)}→{_bare_host(final)}", final
                    return f"redirect:{_bare_host(url)}→{_bare_host(final)}", final
                return "ok", final
        except urllib.error.HTTPError as e:
            if method == "GET":
                # 444 is nginx's "close without response" — WAFs use it to drop
                # non-browser clients (e.g. opentext.com); not evidence of death.
                # 406 is content negotiation refusing the client, same story.
                if e.code in (401, 403, 406, 429, 444):
                    return "soft", url
                return f"dead:{e.code}", url
        except Exception as exc:  # noqa: BLE001
            if method == "GET":
                return f"unreachable:{type(exc).__name__}", url
    return "unreachable:unknown", url


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--section", choices=SECTIONS, default=None)
    ap.add_argument("--timeout", type=float, default=8.0)
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument(
        "--track-content", action="store_true",
        help="also snapshot homepage titles/descriptions to content-status.json for review",
    )
    ap.add_argument(
        "--snapshot",
        nargs="?",
        const=str(ROOT / "link-status.json"),
        default=None,
        help="write a frontends-readable link-status.json snapshot",
    )
    args = ap.parse_args()

    data = json.loads(DATA.read_text(encoding="utf-8"))
    sections = [args.section] if args.section else SECTIONS
    entries = [(sec, item) for sec in sections for item in data.get(sec, [])]
    print(f"probing {len(entries)} URLs ({', '.join(sections)}) ...")

    def work(pair):
        sec, item = pair
        url = str(item.get("url", ""))
        status, final = probe(url, args.timeout)
        return sec, item.get("name", ""), url, status, final

    dead, soft, unreachable, redirected, hijacked = [], [], [], [], []
    snapshot_failures: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        for sec, name, url, status, final in ex.map(work, entries):
            if status == "ok":
                continue
            row = f"[{sec}] {name}  {url}"
            if status.startswith("hijacked:"):
                # #130: domain now serves a parking/gambling page — worse than a
                # 404 because the card looks alive. Always snapshot it.
                hijacked.append((status, row + f"  -> {final}"))
                snapshot_failures[url] = {
                    "status": "hijacked",
                    "reason": f"domain repurposed, settled on {final}",
                }
            elif status.startswith("redirect:"):
                # Normal rebrand/relocation: report it, but keep it out of the
                # snapshot so the UI doesn't badge healthy cards.
                redirected.append((status, row + f"  -> {final}"))
            elif status.startswith("dead:"):
                dead.append((status, row))
                snapshot_failures[url] = {"status": status.split(":", 1)[1], "reason": "likely dead"}
            elif status == "soft":
                # Anti-bot / rate-limit is not evidence of a dead link.
                soft.append(row)
            else:
                unreachable.append((status, row))

    if hijacked:
        print(f"\n== 域名已被接走/停放，落地页是菠菜或出售页 ({len(hijacked)}) ==")
        for status, row in sorted(hijacked):
            print(f"  {status:<30} {row}")
    if dead:
        print(f"\n== likely dead ({len(dead)}) ==")
        for status, row in sorted(dead):
            print(f"  {status:<14} {row}")
    if redirected:
        print(f"\n== redirected to a DIFFERENT host — likely silent rot ({len(redirected)}) ==")
        for status, row in sorted(redirected):
            print(f"  {status:<28} {row}")
    if soft:
        print(f"\n== anti-bot / rate-limited, verify manually ({len(soft)}) ==")
        for row in sorted(soft):
            print(f"  {row}")
    if unreachable:
        print(f"\n== unreachable from this network, NOT necessarily dead ({len(unreachable)}) ==")
        for status, row in sorted(unreachable, key=lambda x: x[1]):
            print(f"  {status:<24} {row}")

    print(
        f"\nsummary: dead={len(dead)} hijacked={len(hijacked)} soft={len(soft)} "
        f"redirected={len(redirected)} unreachable={len(unreachable)}"
    )

    if args.track_content:
        content_path = ROOT / "content-status.json"
        baseline = json.loads(content_path.read_text(encoding="utf-8")) if content_path.exists() else {}
        sites = {}
        status_by_url = {url: status for _, _, url, status, _ in entries}
        with ThreadPoolExecutor(max_workers=args.workers) as ex:
            futures = {
                ex.submit(_meta_snapshot, url, args.timeout): url
                for url in status_by_url
            }
            for future in as_completed(futures):
                url = futures[future]
                if status_by_url[url] != "ok":
                    continue
                meta = future.result()
                if is_meaningful_meta(meta["title"]) or is_meaningful_meta(meta["description"]):
                    sites[url] = meta
        fresh = {
            "checkedAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            "checked": len(sites),
            "sites": sites,
            "changes": content_changes({"sites": sites}, baseline),
        }
        content_path.write_text(json.dumps(fresh, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {content_path.relative_to(ROOT)} ({len(sites)} sites, "
              f"{len(fresh['changes'])} content changes)")

    if args.snapshot:
        snapshot_path = Path(args.snapshot)
        snapshot = {
            "checkedAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            "checked": len(entries),
            "failed": {url: snapshot_failures[url] for url in sorted(snapshot_failures)},
        }
        snapshot_path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {snapshot_path.relative_to(ROOT)} ({len(snapshot_failures)} flagged URLs)")

    return 1 if (dead or hijacked) else 0


if __name__ == "__main__":
    sys.exit(main())
