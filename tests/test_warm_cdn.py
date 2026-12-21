"""Unit tests for scripts/warm_cdn.py — pure logic, no network I/O (#271 follow-up)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_SPEC = importlib.util.spec_from_file_location("warm_cdn", ROOT / "scripts" / "warm_cdn.py")
warm = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(warm)


def test_read_cdn_config():
    repo, version = warm.read_cdn_config()
    assert repo == "LUCAS-LYX025/aitool-remix"
    assert version.startswith("v2.")


def test_build_base_url():
    url = warm.build_base_url("owner/repo", "v1.2.3")
    assert url == "https://cdn.jsdelivr.net/gh/owner/repo@v1.2.3/static/"


def test_collect_files_full_includes_icons_and_covers():
    files = warm.collect_files(core_only=False)
    names = {p.name for p in files}
    assert any(n.startswith("header.") and n.endswith(".css") for n in names)
    assert any(n.startswith("sidebar-icons.") and n.endswith(".css") for n in names)
    # full mode must include icons/ and oss-covers/ subdirectories
    assert any(p.parent.name == "icons" for p in files)
    assert any(p.parent.name == "oss-covers" for p in files)


def test_collect_files_core_is_subset():
    core = set(warm.collect_files(core_only=True))
    full = set(warm.collect_files(core_only=False))
    assert core
    assert core.issubset(full)
    # core must contain the two CSS files that caused the unstyled regression
    assert any(p.name.startswith("header.") for p in core)
    assert any(p.name.startswith("sidebar-icons.") for p in core)
    # core must NOT drag in the hundreds of icons
    assert sum(1 for p in core if p.parent.name == "icons") == 0


@pytest.mark.parametrize(
    "status,ct,body,expected",
    [
        (200, "text/css", b"body{}", True),
        (200, "text/css; charset=utf-8", b"body{}", True),
        (200, "image/svg+xml", b"<svg/>", True),
        (200, "image/webp", b"RIFF....", True),
        (404, "text/html", b"<html>404</html>", False),
        (200, "text/html", b"<html>error</html>", False),
        (200, "application/json", b'{"seeds":[]}', True),  # valid JSON asset
        (200, "application/json", b"Couldn't find the requested file", False),
        (200, "text/plain", b"Couldn't find the requested file", False),
        (500, "text/css", b"", False),
    ],
)
def test_looks_ok(status, ct, body, expected):
    assert warm.looks_ok(status, ct, body) is expected
