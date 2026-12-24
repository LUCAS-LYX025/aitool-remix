#!/usr/bin/env python3
"""Re-record README / SCREENSHOTS.md demo assets from the live static app.

This script drives the real static app with Playwright so the images always
reflect the shipped data and the current UI (role=tab navigation; the recipe /
alternatives / decision / discovery / paths / workspace views are folded into
the "方案中心" tab).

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
import re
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

# (target selector, output file) for the static screenshots.
# Tabs are role=tab; Prompt / Skill / MCP / OpenClaw are no longer standalone
# tabs — DRILLDOWN below clicks the AI资源库 sidebar category first.
SCREENSHOTS = [
    ("AI资源库", "01_ai_tools.jpg"),
    ("Prompt", "02_prompts.jpg"),
    ("Skill", "03_skills.jpg"),
    ("MCP", "04_mcp.jpg"),
    ("OpenClaw", "05_openclaw.jpg"),
    ("技术资源库", "06_test_tools.jpg"),
    ("关于我们", "08_announcement.jpg"),
    # 最近几次改版的主角：开源项目探索里的高星仓库分组 tab、静态版快报页。
    ("开源项目探索", "12_oss_projects.jpg"),
    ("🚀 前线快报", "13_news.jpg"),
]
# 方案中心的六个视图此前只有配方 / 选型 / 工作台有动图，#200/#203 新增的
# 平替雷达 / 每日发现 / 学习路径没有配图，这里补三张静态截图。
WORKBENCH_SHOTS = [
    ("平替雷达", "09_alternatives.jpg"),
    ("每日发现", "10_discover.jpg"),
    ("学习路径", "11_learning_paths.jpg"),
]
LEARNING_SITES_SHOT = "07_learning_sites.jpg"

# #181/#190: MCP / Prompt / OpenClaw / Skill 都不再是独立栏目，入口在 AI资源库 的侧栏分类里。
# 截图这几档要「先切栏目、再点分类」，文件名保持不变，README 的图注跟着改。
DRILLDOWN = {
    "MCP": ("AI资源库", "MCP"),
    "Prompt": ("AI资源库", "AI提示指令"),
    "OpenClaw": ("AI资源库", "OpenClaw"),
    "Skill": ("AI资源库", "Skill"),
}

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
    streamlit_python = os.environ.get("WB_STREAMLIT_PYTHON") or sys.executable
    proc = subprocess.Popen(
        [streamlit_python, "-m", "streamlit", "run", "app.py",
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


def launch_browser(pw):
    """Prefer a system Chrome when Playwright's bundled Chromium is unavailable.

    Set PW_CHROME_EXECUTABLE=/path/to/chrome to re-record on machines without
    ``playwright install chromium``; behavior is otherwise identical.
    """
    executable = os.environ.get("PW_CHROME_EXECUTABLE")
    kwargs = {"headless": True, "args": ["--no-sandbox"]}
    if executable:
        kwargs["executable_path"] = executable
    return pw.chromium.launch(**kwargs)


def open_page(pw, viewport):
    browser = launch_browser(pw)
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
        drill = DRILLDOWN.get(tab)
        page.locator(f'[data-tab="{drill[0] if drill else tab}"]').click()
        if drill:
            page.locator(f'aside [data-category="{drill[1]}"]').click()
        page.wait_for_timeout(900)  # icons + fonts settle
        if not drill:
            # 侧栏子项点击会就地滚动到目标板块（#167）；切到普通栏目后要回到
            # 顶部，否则吸顶导航会压在页面头上（旧版 06_test_tools.jpg 就是这样）。
            page.evaluate("window.scrollTo(0, 0)")
            page.wait_for_timeout(200)
        shot(page, SHOTS / name)
        print(f"  screenshot {name}  ({tab})")
    browser.close()


def record_workbench_screenshots(pw):
    """Capture the 方案中心 views that had no visual in SCREENSHOTS.md."""
    browser, page = open_page(pw, {"width": 1440, "height": 960})
    page.locator('[data-tab="方案中心"]').click()
    page.wait_for_timeout(700)
    for view, name in WORKBENCH_SHOTS:
        page.locator(f'[data-workbench-view="{view}"]').click()
        page.wait_for_timeout(900)
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(200)
        shot(page, SHOTS / name)
        print(f"  screenshot {name}  (方案中心 · {view})")
    browser.close()


def record_learning_sites(pw, st_port: int):
    """#148: v1.2.0 merged 学习网站 into the 软件测试 tab on the static app,
    which shows only the QA Toolkit intro card there. Capture the Streamlit
    build instead, where the tab still lists tools + learning resources."""
    browser = launch_browser(pw)
    page = browser.new_page(viewport={"width": 1440, "height": 960}, device_scale_factor=1)
    page.goto(f"http://127.0.0.1:{st_port}/", wait_until="networkidle")
    page.wait_for_timeout(6000)  # Streamlit first render is slow
    # tabs use role=tab; click 技术资源库 via visible text fallback.
    target = page.get_by_role("tab", name="技术资源库")
    if target.count():
        target.first.click()
    else:
        page.get_by_text("技术资源库", exact=True).first.click()
    page.wait_for_timeout(1500)
    shot(page, SHOTS / LEARNING_SITES_SHOT)
    print(f"  screenshot {LEARNING_SITES_SHOT}  (Streamlit 技术资源库 tab)")
    browser.close()


def record_demo_main(pw):
    """Tab switch -> search -> category filter (compare is Streamlit-only).

    #148: recorded at the wide 1200×714 viewport so the persistent sidebar is
    visible, matching the shipped v1.2.0 layout and the other assets. At 960px
    the sidebar collapses into a drawer and the old footage looked outdated.
    """
    browser, page = open_page(pw, {"width": 1200, "height": 714})
    frames = []
    frame(page, frames, pause=400)
    # 先演示真正的栏目切换；快报在静态端也是本地 tab（见 13_news.jpg），动图只取浏览主流程。
    page.locator('[data-tab="技术资源库"]').click(); frame(page, frames)
    page.locator('[data-tab="方案中心"]').click(); frame(page, frames)
    # 开源项目探索：默认视图的高星仓库精选 + 并排分组 tab（最近的 UI 改版）。
    page.locator('[data-tab="开源项目探索"]').click(); frame(page, frames)
    group = page.locator('[data-skillhot-group]').nth(1)
    if group.count():
        group.click(); frame(page, frames)
    page.locator('[data-tab="AI资源库"]').click(); frame(page, frames)
    # Prompt/Skill live in AI资源库's sidebar.
    page.locator('aside [data-category="AI提示指令"]').click(); frame(page, frames)
    page.locator('aside [data-category="Skill"]').click(); frame(page, frames)
    # 搜索前先回到「全部」，否则残留分类会把结果筛成 0，和图注「搜索命中」矛盾。
    page.locator('aside [data-category="全部"]').click(); page.wait_for_timeout(400)
    type_slow(page, '[data-search-input]', 'ChatGPT'); frame(page, frames)
    page.locator('[data-search-input]').fill(''); page.wait_for_timeout(400)
    # Wide viewport: the category chips live in the persistent sidebar; the
    # compact [data-category-row] copy is display:none here.
    page.locator('aside [data-category="AI图像"]').click(); frame(page, frames)
    page.locator('aside [data-category="全部"]').click(); frame(page, frames)
    build_gif(frames, SHOTS / "demo-main.gif")
    print(f"  gif demo-main.gif  ({len(frames)} frames)")
    browser.close()


def open_workbench_view(page, view: str):
    """v1.2.0: the three workbench views live in the 方案中心 sidebar."""
    page.locator('[data-tab="方案中心"]').click()
    page.wait_for_timeout(500)
    page.locator(f'[data-workbench-view="{view}"]').click()
    page.wait_for_timeout(600)


def record_recipe(pw):
    browser, page = open_page(pw, {"width": 1200, "height": 714})
    open_workbench_view(page, "场景配方")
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
    browser, page = open_page(pw, {"width": 1200, "height": 714})
    open_workbench_view(page, "选型决策器")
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
    # #148: use the wide viewport so the Streamlit sidebar is visible, matching
    # the other assets and the shipped v1.2.0 layout (960px hid the sidebar).
    browser = launch_browser(pw)
    page = browser.new_page(viewport={"width": 1200, "height": 714})
    url = f"http://127.0.0.1:{st_port}/?" + urllib.parse.urlencode({"tab": "AI资源库", "q": "ChatGPT"})
    page.goto(url, wait_until="networkidle")
    page.wait_for_timeout(6000)  # Streamlit first render is slow
    frames = []
    # Frame 1: top of page — title + hydrated search box ("ChatGPT").
    frame(page, frames, pause=500)
    # Frame 2: focus the search input to show the hydrated value clearly.
    search = page.get_by_role("textbox").filter(has_text="ChatGPT")
    if not search.count():
        search = page.locator('input[value="ChatGPT"]').first
    if search.count():
        search.first.click()
    frame(page, frames, pause=500)
    # Frame 3: scroll down to reveal the narrowed result list.
    page.evaluate("window.scrollTo(0, 520)")
    page.mouse.wheel(0, 520)
    frame(page, frames, pause=700)
    build_gif(frames, SHOTS / "tutorial-deeplink.gif")
    print(f"  gif tutorial-deeplink.gif  ({len(frames)} frames, Streamlit)")
    browser.close()


def record_workspace(pw):
    browser, page = open_page(pw, {"width": 1200, "height": 714})
    # #237 起「我的工作台」是顶栏独立 tab，不再藏在方案中心侧栏里。
    page.locator('[data-tab="我的工作台"]').click()
    page.wait_for_timeout(700)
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
    for name in ([n for _, n in SCREENSHOTS] + [n for _, n in WORKBENCH_SHOTS]
                 + [LEARNING_SITES_SHOT] + GIFS):
        p = SHOTS / name
        if not p.is_file():
            problems.append(f"missing: {name}")
        elif p.stat().st_mtime < data_mtime:
            problems.append(f"stale (older than data.json): {name}")

    # #145: mtime alone can't detect "old UI, fresh timestamp". The manifest
    # records the DOM contract (tab list + entry count) at record time; compare
    # it with the current data.json so a v1.2.0-style redesign is caught.
    import json
    data = json.loads((ROOT / "data.json").read_text(encoding="utf-8"))
    current_contract = {
        "tabs": data.get("tabs", []),
        # 与 app.py _site_total / tests/test_data.py 同一口径：12 个资源数组。
        # prompts/skills/mcps/openClaw 已折进 aiTools，不重复计数；技术资源库的
        # 9 个子库必须全算上，否则 README 的 1717 与素材契约会对不上。
        "total": sum(len(data.get(k) or []) for k in
                     ("aiTools", "aiResources", "techResources", "testTools", "learningSites",
                      "devResources", "archResources", "opsResources", "embeddedResources",
                      "securityResources", "dataAiResources", "mobileNetworkResources")),
    }
    manifest_path = SHOTS / ".manifest.json"
    if not manifest_path.is_file():
        problems.append("missing: .manifest.json (contract record; re-record required)")
    else:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        for key in ("tabs", "total"):
            if manifest.get(key) != current_contract[key]:
                problems.append(
                    f"contract drift: {key} changed since recording "
                    f"({manifest.get(key)!r} -> {current_contract[key]!r})"
                )
    if problems:
        print("STALE assets:", file=sys.stderr)
        for p in problems:
            print("  -", p, file=sys.stderr)
        print("Regenerate: python3 scripts/record_screenshots.py", file=sys.stderr)
        return 1
    print(f"OK: {len(SCREENSHOTS) + len(WORKBENCH_SHOTS) + 1} screenshots + {len(GIFS)} gifs are current (contract verified).")
    return 0


def _current_ui_version() -> str:
    m = re.search(r'^CDN_VERSION\s*=\s*"([^"]+)"', (ROOT / "app.py").read_text(encoding="utf-8"), re.M)
    return m.group(1) if m else "unknown"


def write_manifest():
    """#145: snapshot the DOM contract so --check can detect UI redesigns."""
    import json
    data = json.loads((ROOT / "data.json").read_text(encoding="utf-8"))
    manifest = {
        "tabs": data.get("tabs", []),
        # 与 app.py _site_total / tests/test_data.py 同一口径：12 个资源数组。
        # prompts/skills/mcps/openClaw 已折进 aiTools，不重复计数；技术资源库的
        # 9 个子库必须全算上，否则 README 的 1717 与素材契约会对不上。
        "total": sum(len(data.get(k) or []) for k in
                     ("aiTools", "aiResources", "techResources", "testTools", "learningSites",
                      "devResources", "archResources", "opsResources", "embeddedResources",
                      "securityResources", "dataAiResources", "mobileNetworkResources")),
        # 录制时的 UI 版本锚点（信息字段，不参与 --check 的 DOM 契约比对）。
        # 跟随 app.py 的 CDN_VERSION，发版重录时自动对齐，避免手改漂移。
        "ui_version": _current_ui_version(),
    }
    (SHOTS / ".manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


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
    st_proc, st_port = None, None
    try:
        # Streamlit is needed for the learning-sites screenshot and deeplink GIF.
        print("Starting Streamlit instance...")
        st_proc, st_port = start_streamlit()
        with sync_playwright() as pw:
            if not args.gifs_only:
                print("Recording screenshots (static app)...")
                record_screenshots(pw)
                print("Recording 方案中心 view screenshots (static app)...")
                record_workbench_screenshots(pw)
                print("Recording learning-sites screenshot (Streamlit app)...")
                record_learning_sites(pw, st_port)
            print("Recording gifs (static app)...")
            record_demo_main(pw)
            record_recipe(pw)
            record_decision(pw)
            record_workspace(pw)
            print("Recording deeplink gif (Streamlit app)...")
            record_deeplink(pw, st_port)
        if not args.gifs_only:
            write_manifest()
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
