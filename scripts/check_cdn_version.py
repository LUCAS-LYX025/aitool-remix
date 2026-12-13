"""Guard the pinned CDN version used by the Streamlit Cloud fallback (#207).

The CDN mirror serves every image/CSS/font when Streamlit Cloud refuses to
serve /app/static/. It MUST be pinned to an immutable git tag (jsDelivr caches
tags for 1 year vs 12h for branches), and that tag's ``static/`` tree MUST match
this checkout. Otherwise newly added icons would 404 on the CDN and degrade to
text initials — a silent image regression.

Checks (all offline, git-only):
  1. CDN_VERSION resolves to a real tag in this repo.
  2. That tag's static/ tree is byte-identical to the working tree's static/.
  3. No lingering ``@main/static/`` hardcode in app.py (single source of truth).

Usage:
    python3 scripts/check_cdn_version.py
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP_PY = ROOT / "app.py"


def _git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True, check=False
    )


def _candidate_versions(source: str) -> list[str]:
    versions = re.findall(r'^CDN_VERSION\s*=\s*["\']([^"\']+)["\']', source, re.M)
    return versions


def main() -> int:
    source = APP_PY.read_text(encoding="utf-8")
    versions = _candidate_versions(source)
    if len(versions) != 1:
        print(f"FAIL: expected exactly one CDN_VERSION constant, found {versions}")
        return 1
    version = versions[0]

    if version == "main" or not re.fullmatch(r"v?\d+\.\d+\.\d+", version):
        print(f"FAIL: CDN_VERSION must be a fixed immutable tag like v1.9.3, got {version!r}")
        return 1

    # 1. tag must exist locally. CI shallow clones (pull_request events) may
    #    not carry tags even with fetch-tags, so fetch just this tag from origin.
    tag_check = _git("rev-parse", "-q", "--verify", f"refs/tags/{version}")
    if tag_check.returncode != 0:
        fetched = _git("fetch", "--no-tags", "origin", f"refs/tags/{version}:refs/tags/{version}")
        if fetched.returncode != 0:
            print(f"FAIL: CDN_VERSION tag {version!r} does not exist locally and could not be fetched.")
            print("      Create/push the tag before pinning.")
            return 1
        tag_check = _git("rev-parse", "-q", "--verify", f"refs/tags/{version}")
        if tag_check.returncode != 0:
            print(f"FAIL: CDN_VERSION tag {version!r} missing after fetch.")
            return 1

    # 2. tag's static/ tree must match HEAD's static/ tree (tree hash compare)
    tag_tree = _git("rev-parse", f"{version}^{{tree}}:static")
    head_tree = _git("rev-parse", "HEAD:static")
    if tag_tree.returncode != 0 or head_tree.returncode != 0:
        print("FAIL: could not resolve static/ tree hash for comparison")
        return 1
    if tag_tree.stdout.strip() != head_tree.stdout.strip():
        print(
            f"FAIL: CDN tag {version} static/ tree ({tag_tree.stdout.strip()[:12]}) "
            f"differs from HEAD ({head_tree.stdout.strip()[:12]})."
        )
        print("      New/removed icons would 404 on the CDN. Bump CDN_VERSION to a")
        print("      tag that contains this checkout's static/ tree before merging.")
        return 1

    # 3. no lingering @main/static/ hardcode
    if "@main/static/" in source:
        print("FAIL: found lingering '@main/static/' hardcode in app.py; use CDN_BASE/CDN_VERSION.")
        return 1

    print(
        f"OK: CDN_VERSION={version} is an immutable tag; "
        f"static/ tree matches HEAD ({head_tree.stdout.strip()[:12]}); no @main hardcode."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
