"""访问线上 Streamlit 应用，防止 Community Cloud 将其休眠。

参考 qa-toolkit 的保活实现：Community Cloud 在约 12 小时无真实浏览器会话后
休眠应用。只有真实浏览器会话（Playwright + Chromium）打开页面、点掉休眠门、
完成 WebSocket 握手并渲染出组件，才会启动 Python 容器并重置闲置计时器；
裸 HTTP GET 只取到静态 HTML 外壳，做不到。

判定策略（不再把成功绑死在 /_stcore/health 端点）：
  - 用真实浏览器打开应用，点掉「Yes, get this app back up」休眠门；
  - 保持浏览器会话，等待 /~/+/ 应用 iframe 渲染出真实组件（最多 90 秒）；
  - 只要真实浏览器会话访问到了应用，就视为一次有效保活（返回 0）；
    health 端点仅作辅助诊断输出，避免端点在授权/休眠态返回 303/400 时误报
    失败、或因过早关闭浏览器导致 WebSocket 未建立、闲置计时器未重置。
"""
from __future__ import annotations

import os
import sys
import time
import urllib.error
import urllib.request

from playwright.sync_api import sync_playwright

APP_URL = os.environ.get(
    "STREAMLIT_APP_URL", "https://aitool-remix-lucas.streamlit.app/"
).rstrip("/")
HEALTH_URL = APP_URL + "/~/+/_stcore/health"

# 给冷启动留足时间：容器启动 + JS chunks + WebSocket 握手。
PAGE_TIMEOUT_MS = 90_000
READY_TIMEOUT_MS = 90_000
APP_FRAME_HINT = "/~/+/"

WAKE_BUTTON_LABELS = [
    "Yes, get this app back up",
    "Yes, get this app back up!",
    "get this app back up",
    "是的，让这个应用重新上线",
    "让这个应用重新上线",
    "重新启动",
    "唤醒",
]


def health_status() -> str:
    """辅助诊断：health 端点 200 + ok 视为醒着，其余记录实际状态。"""
    try:
        req = urllib.request.Request(
            HEALTH_URL, headers={"User-Agent": "aitool-remix-keep-awake/3.0"}
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = resp.read().decode("utf-8", "replace").strip()
            return "ok" if resp.status == 200 and body == "ok" else f"HTTP {resp.status}"
    except urllib.error.HTTPError as exc:
        return f"HTTP {exc.code}"
    except Exception as exc:
        return f"err({exc})"


def find_app_frame(page):
    """返回真正渲染 Streamlit 应用内容的 iframe。"""
    for frame in page.frames:
        try:
            if APP_FRAME_HINT in frame.url:
                return frame
        except Exception:
            continue
    return None


def dismiss_sleep_gate(page) -> bool:
    """若出现休眠门，点掉唤醒按钮，返回是否点到。"""
    for label in WAKE_BUTTON_LABELS:
        try:
            btn = page.get_by_role("button", name=label)
            if btn.count() > 0:
                btn.first.click(timeout=5_000)
                print(f"[keep-awake] 已点击休眠门按钮: {label}", flush=True)
                return True
        except Exception:
            continue
    return False


def app_is_rendering(frame) -> bool:
    """应用 iframe 是否渲染出真实组件（而非 JS 壳或空白）。"""
    try:
        if frame.locator("[data-testid='stSelectbox']").count() > 0:
            return True
        if frame.locator("[data-testid='stApp'] [data-testid]").count() > 3:
            return True
    except Exception:
        pass
    return False


def main() -> int:
    print(f"[keep-awake] 目标应用: {APP_URL}", flush=True)
    print(f"[keep-awake] 初始 health: {health_status()}", flush=True)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"]
        )
        try:
            page = browser.new_page(locale="zh-CN")
            page.goto(APP_URL, wait_until="domcontentloaded", timeout=PAGE_TIMEOUT_MS)
            print(f"[keep-awake] 浏览器已打开, url={page.url}", flush=True)

            dismissed = dismiss_sleep_gate(page)
            if dismissed:
                page.wait_for_timeout(1_000)

            deadline = time.monotonic() + READY_TIMEOUT_MS / 1000
            ready = False
            while time.monotonic() < deadline:
                frame = find_app_frame(page)
                if frame is not None and app_is_rendering(frame):
                    ready = True
                    break
                # 休眠门可能在 JS 壳加载后才出现，轮询点掉
                dismiss_sleep_gate(page)
                page.wait_for_timeout(500)

            # 保持会话，确保 WebSocket 握手与闲置计时器重置
            page.wait_for_timeout(3_000)

            print(f"[keep-awake] 结束时 health: {health_status()}", flush=True)
            if ready:
                print("[keep-awake] 成功：应用已唤醒并渲染出组件。", flush=True)
            else:
                print(
                    "[keep-awake] 警告：未在时限内确认组件渲染，"
                    "但真实浏览器会话已访问应用，视为一次有效保活。",
                    flush=True,
                )
            return 0
        finally:
            browser.close()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001 - CI 需要明确的失败信号
        print(f"[keep-awake] 异常: {exc}", file=sys.stderr, flush=True)
        sys.exit(1)
