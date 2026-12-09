#!/usr/bin/env python3
"""Re-record README / SCREENSHOTS.md demo assets from the live static app.

The old assets under docs/screenshots/ were captured when the catalogue had
~153 entries and no Orkas / self-hosted font. This script drives the real
static app with Playwright so the images always reflect the shipped data.

Usage:
    python3 scripts/record_screenshots.py            # regenerate all assets
    python3 scripts/record_screenshots.py --check    # verify assets are current

Requires: playwright + chromium (``pip install playwright && playwright install chromium``).
"""
from __future__ import annotations

import argparse
import functools
import http.server
import io
import os
import socketserver
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "docs" / "screenshots"
# Bind an ephemeral port so repeated runs never collide with a stale server.
import socket as _socket
_s = _socket.socket(); _s.bind(("127.0.0.1", 0)); PORT = _s.getsockname()[1]; _s.close()

# (tab label, output file) for the 8 static category screenshots.
SCREENSHOTS = [
    ("AI工具", "01_ai_tools.jpg"),
    ("Prompt", "02_prompts.jpg"),
    ("Skill", "03_skills.jpg"),
    ("MCP", "04_mcp.jpg"),
    ("OpenClaw", "05_openclaw.jpg"),
    ("软件测试工具", "06_test_tools.jpg"),
    ("软件测试学习网站", "07_learning_sites.jpg"),
    ("关于我们", "08_announcement.jpg"),
]

GIFS = [
    "demo-main.gif",
    "tutorial-recipe.gif",
    "tutorial-decision.gif",
    "tutorial-deeplink.gif",
    "tutorial-workspace.gif",
]


def serve():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", PORT), handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def start_streamlit() -> tuple[subprocess.Popen, int]:
    """Boot a headless Streamlit instance on a free port for the deeplink demo."""
    s = _socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    proc = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", "app.py",
         "--server.headless", "true", "--server.port", str(port),
         "--browser.gatherUsageStats", "false"],
        cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    import urllib.request
    for _ in range(40):
        time.sleep(0.5)
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/_stcore/health", timeout=2)
            return proc, port
        except Exception:
            if proc.poll() is not None:
                break
    proc.terminate()
    raise RuntimeError("failed to start Streamlit for deeplink recording")


def open_page(pw, viewport):
    browser = pw.chromium.launch(headless=True, args=["--no-sandbox"])
    page = browser.new_page(viewport=viewport, device_scale_factor=1)
    page.goto(f"http://127.0.0.1:{PORT}/index.html", wait_until="networkidle")
    page.wait_for_timeout(900)
    return browser, page


def shot(page, path: Path, *, quality=88):
    data = page.screenshot(type="jpeg", quality=quality)
    path.write_bytes(data)


def frame(page, frames: list, *, pause=650):
    page.wait_for_timeout(pause)
    frames.append(page.screenshot(type="png"))


def build_gif(frames: list, path: Path, duration=900):
    from PIL import Image

    imgs = [Image.open(io.BytesIO(b)).convert("RGB") for b in frames]
    imgs[0].save(
        path,
        save_all=True,
        append_images=imgs[1:],
        duration=duration,
        loop=0,
        optimize=True,
    )


def type_slow(page, selector, text, delay=90):
    page.fill(selector, "")
    page.type(selector, text, delay=delay)
    page.wait_for_timeout(400)


def record_screenshots(pw):
    browser, page = open_page(pw, {"width": 1440, "height": 960})
    for tab, name in SCREENSHOTS:
        page.locator(f'[data-tab="{tab}"]').click()
        page.wait_for_timeout(900)  # icons + fonts settle
        shot(page, SHOTS / name)
        print(f"  screenshot {name}  ({tab})")
    browser.close()


def record_demo_main(pw):
    """Tab switch -> search -> category filter (compare is Streamlit-only)."""
    browser, page = open_page(pw, {"width": 960, "height": 600})
    frames = []
    frame(page, frames, pause=400)
    page.locator('[data-tab="Prompt"]').click(); frame(page, frames)
    page.locator('[data-tab="Skill"]').click(); frame(page, frames)
    page.locator('[data-tab="AI工具"]').click(); frame(page, frames)
    type_slow(page, '[data-search-input]', 'ChatGPT'); frame(page, frames)
    page.locator('[data-search-input]').fill(''); page.wait_for_timeout(400)
    # Use the visible category chip row (side list is hidden under 960px).
    page.locator('[data-category-row] [data-category="AI图像"]').click(); frame(page, frames)
    page.locator('[data-category-row] [data-category="全部"]').click(); frame(page, frames)
    build_gif(frames, SHOTS / "demo-main.gif")
    print(f"  gif demo-main.gif  ({len(frames)} frames)")
    browser.close()


def record_recipe(pw):
    browser, page = open_page(pw, {"width": 960, "height": 714})
    page.locator('[data-tab="场景配方"]').click(); page.wait_for_timeout(600)
    frames = []
    frame(page, frames, pause=400)
    type_slow(page, '[data-recipe-search]', '接口自动化'); frame(page, frames)
    # open first recipe panel if present
    panel = page.locator('details, [data-recipe-item]').first
    if panel.count():
        panel.click(); frame(page, frames)
    page.mouse.wheel(0, 500); frame(page, frames)
    page.mouse.wheel(0, 500); frame(page, frames)
    build_gif(frames, SHOTS / "tutorial-recipe.gif")
    print(f"  gif tutorial-recipe.gif  ({len(frames)} frames)")
    browser.close()


def record_decision(pw):
    browser, page = open_page(pw, {"width": 960, "height": 714})
    page.locator('[data-tab="选型决策器"]').click(); page.wait_for_timeout(600)
    frames = []
    frame(page, frames, pause=400)
    type_slow(page, 'input[placeholder*="接口"]', '接口自动化测试'); frame(page, frames)
    # tick a couple of constraint checkboxes
    boxes = page.locator('input[type="checkbox"]')
    for i in range(min(2, boxes.count())):
        boxes.nth(i).check(); frame(page, frames)
    # nudge a weight select
    sel = page.locator('select[data-decision-weight="scenario"]')
    if sel.count():
        sel.select_option('5'); frame(page, frames)
    run = page.locator('[data-decision-run]')
    if run.count():
        run.click(); frame(page, frames)
    page.mouse.wheel(0, 600); frame(page, frames)
    build_gif(frames, SHOTS / "tutorial-decision.gif")
    print(f"  gif tutorial-decision.gif  ({len(frames)} frames)")
    browser.close()


def record_deeplink(pw, st_port: int):
    """Deep-link query hydration is a Streamlit-only feature (static app only
    writes URLs). Capture the real Streamlit instance so the demo is truthful."""
    import urllib.parse
    browser = pw.chromium.launch(headless=True, args=["--no-sandbox"])
    page = browser.new_page(viewport={"width": 960, "height": 700})
    url = f"http://127.0.0.1:{st_port}/?" + urllib.parse.urlencode({"tab": "AI工具", "q": "ChatGPT"})
    page.goto(url, wait_until="networkidle")
    page.wait_for_timeout(6000)  # Streamlit first render is slow
    frames = []
    # Frame 1: top of page — title + hydrated search box ("ChatGPT").
    frame(page, frames, pause=500)
    # Frame 2: focus the search input to show the hydrated value clearly.
    search = page.locator('input[value="ChatGPT"]').first
    if search.count():
        search.click()
    frame(page, frames, pause=500)
    # Frame 3: scroll down to reveal the narrowed result list (8 / 770).
    page.evaluate("window.scrollTo(0, 520)")
    page.mouse.wheel(0, 520)
    frame(page, frames, pause=700)
    build_gif(frames, SHOTS / "tutorial-deeplink.gif")
    print(f"  gif tutorial-deeplink.gif  ({len(frames)} frames, Streamlit)")
    browser.close()


def record_workspace(pw):
    browser, page = open_page(pw, {"width": 960, "height": 600})
    page.locator('[data-tab="我的工作台"]').click(); page.wait_for_timeout(600)
    frames = []
    frame(page, frames, pause=400)
    type_slow(page, '[data-workspace-search]', 'ChatGPT'); frame(page, frames)
    choice = page.locator('[data-workspace-choice]')
    if choice.count():
        options = choice.locator('option')
        if options.count() > 1:
            choice.select_option(index=1); frame(page, frames)
    add = page.locator('button:has-text("加入收藏")')
    if add.count():
        add.first.click(); frame(page, frames)
    type_slow(page, '[data-workspace-tag]', '常用'); frame(page, frames)
    tagbtn = page.locator('button:has-text("添加标签")')
    if tagbtn.count():
        tagbtn.first.click(); frame(page, frames)
    page.mouse.wheel(0, 500); frame(page, frames)
    page.mouse.wheel(0, 500); frame(page, frames)
    build_gif(frames, SHOTS / "tutorial-workspace.gif")
    print(f"  gif tutorial-workspace.gif  ({len(frames)} frames)")
    browser.close()


def check_assets() -> int:
    """Cheap staleness check: assets must exist and be newer than data.json."""
    import json
    data_mtime = (ROOT / "data.json").stat().st_mtime
    problems = []
    for name in [n for _, n in SCREENSHOTS] + GIFS:
        p = SHOTS / name
        if not p.is_file():
            problems.append(f"missing: {name}")
        elif p.stat().st_mtime < data_mtime:
            problems.append(f"stale (older than data.json): {name}")
    if problems:
        print("STALE assets:", file=sys.stderr)
        for p in problems:
            print("  -", p, file=sys.stderr)
        print("Regenerate: python3 scripts/record_screenshots.py", file=sys.stderr)
        return 1
    print(f"OK: {len(SCREENSHOTS)} screenshots + {len(GIFS)} gifs are current.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="verify assets are current")
    ap.add_argument("--gifs-only", action="store_true", help="only re-record the 5 gifs")
    args = ap.parse_args()
    if args.check:
        return check_assets()

    from playwright.sync_api import sync_playwright

    SHOTS.mkdir(parents=True, exist_ok=True)
    srv = serve()
    time.sleep(0.5)
    st_proc = None
    try:
        with sync_playwright() as pw:
            if not args.gifs_only:
                print("Recording screenshots...")
                record_screenshots(pw)
            print("Recording gifs (static app)...")
            record_demo_main(pw)
            record_recipe(pw)
            record_decision(pw)
            record_workspace(pw)
            print("Recording deeplink (Streamlit app)...")
            st_proc, st_port = start_streamlit()
            record_deeplink(pw, st_port)
    finally:
        srv.shutdown()
        if st_proc is not None:
            st_proc.terminate()
            try:
                st_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                st_proc.kill()
    print("Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
