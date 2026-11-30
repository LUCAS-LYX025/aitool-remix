"""Data-contract tests: no Streamlit required, so they run in any CI job."""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_static_data  # noqa: E402
import validate_data  # noqa: E402

ITEM_KEYS = validate_data.ITEM_KEYS


def test_data_contract_has_no_violations():
    errors = validate_data.validate(validate_data.load_data(), validate_data.load_static_data())
    assert errors == [], "\n".join(errors)


def test_static_bundle_is_in_sync_with_source():
    expected = build_static_data.render(build_static_data.build_payload())
    actual = build_static_data.DATA_JS.read_text(encoding="utf-8")
    assert actual == expected, "data.js is stale; run python3 scripts/build_static_data.py"


def test_compare_coverage_is_complete():
    data = validate_data.load_data()
    total = sum(len(data[k]) for k in ITEM_KEYS)
    covered = sum(1 for k in ITEM_KEYS for item in data[k] if item.get("compare"))
    assert covered == total, f"compare coverage {covered}/{total}"


def test_countdown_events_are_in_the_future():
    data = validate_data.load_data()
    now = datetime.now(timezone.utc)
    stale = []
    for event in data["aiUpcomingEvents"]:
        target = validate_data._parse_event_time(str(event.get("target_at", "")))
        if target is None or target <= now:
            stale.append((event.get("title"), event.get("target_at")))
    assert not stale, f"expired countdown events: {stale}"


def test_static_tabs_exist_in_source():
    data = validate_data.load_data()
    missing = [t for t in build_static_data.STATIC_TABS if t not in data["tabs"]]
    assert missing == [], f"static tabs missing from data.json: {missing}"


def test_build_script_check_mode_exits_zero():
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "build_static_data.py"), "--check"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def test_icon_overrides_resolve_to_real_files():
    payload = build_static_data.build_payload()
    assert payload["iconOverrides"], "expected some name -> icon overrides"
    for name, rel in payload["iconOverrides"].items():
        assert (ROOT / rel).is_file(), f"{name} points at missing icon {rel}"
