"""访问线上 Streamlit 应用，防止 Community Cloud 将其休眠。

Streamlit Community Cloud 在 12 小时无访问后会休眠应用。只有真实浏览器
会话才算一次有效唤醒——普通 HTTP GET 只取到静态 HTML 外壳，不会打开
启动 Python 容器的 WebSocket。因此这里用无头 Chromium 访问。
"""

from __future__ import annotations

import os
import sys
import time

from playwright.sync_api import sync_playwright

APP_URL = os.environ.get(
    "STREAMLIT_APP_URL", "https://aitool-remix-lucas.streamlit.app/"
)
# 冷启动需要充足时间：容器启动 + JS 资源加载 + WebSocket 握手。
PAGE_TIMEOUT_MS = 90_000
READY_TIMEOUT_MS = 90_000
APP_FRAME_HINT = "/~/+/"

# 应用渲染 ready 的信号。本站首屏在 render_header() 之后立即渲染一个
# 横向的 st.radio 栏目切换器（testid=stRadio），用它判断应用已真正跑起来。
READY_SELECTORS = [
    "[data-testid='stRadio']",
    "[data-testid='stSelectbox']",
]

# Streamlit 休眠门上的「唤醒」按钮文案。中文界面与英文界面各列若干候选，
# 平台文案可能调整，故用宽松匹配逐个尝试。
WAKE_BUTTON_LABELS = [
    "Yes, get this app back up",
    "Yes, get this app back up!",
    "get this app back up",
    "是的，让这个应用重新上线",
    "让这个应用重新上线",
    "重新启动",
    "唤醒",
]


def find_app_frame(page):
    """返回真正渲染 Streamlit 应用内容的 frame。"""
    for frame in page.frames:
        try:
            if APP_FRAME_HINT in frame.url:
                return frame
        except Exception:
            continue
    return None


def dismiss_sleep_gate(page) -> bool:
    """如果看到休眠门的「唤醒」按钮就点掉，返回是否点到。"""
    for label in WAKE_BUTTON_LABELS:
        try:
            button = page.get_by_role("button", name=label)
            if button.count() > 0:
                button.first.click(timeout=5_000)
                print(f"[keep-awake] clicked wake-up button: {label}", flush=True)
                return True
        except Exception:
            continue
    return False


def is_ready(page) -> bool:
    """应用 frame 是否已渲染出可识别的 Streamlit 组件。"""
    frame = find_app_frame(page)
    if frame is None:
        return False
    for selector in READY_SELECTORS:
        try:
            if frame.locator(selector).count() > 0:
                return True
        except Exception:
            pass
    return False


def main() -> int:
    print(f"[keep-awake] visiting {APP_URL}", flush=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        try:
            page = browser.new_page(locale="zh-CN")
            page.goto(APP_URL, wait_until="domcontentloaded", timeout=PAGE_TIMEOUT_MS)
            print(f"[keep-awake] HTTP shell loaded, url={page.url}", flush=True)

            dismissed = dismiss_sleep_gate(page)
            if dismissed:
                page.wait_for_timeout(1_000)

            deadline = time.monotonic() + READY_TIMEOUT_MS / 1000
            ready = False
            while time.monotonic() < deadline:
                if is_ready(page):
                    ready = True
                    break
                # 休眠门可能在 HTML 外壳加载后才出现，循环里持续尝试点掉。
                dismiss_sleep_gate(page)
                page.wait_for_timeout(500)

            if ready:
                print("[keep-awake] app is awake and rendering components.", flush=True)
                return 0

            body_len = 0
            try:
                body_len = len(page.evaluate("() => document.body.innerText || ''"))
            except Exception:
                pass
            print(
                f"[keep-awake] WARNING: app frame did not render in time "
                f"(top-level body text length={body_len}). "
                "The wake-up request still reached the server.",
                flush=True,
            )
            # 即使没能确认渲染，真实浏览器会话也已命中应用，视为一次有效保活。
            return 0
        finally:
            browser.close()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001 - CI 需要明确的失败信号
        print(f"[keep-awake] ERROR: {exc}", file=sys.stderr, flush=True)
        sys.exit(1)
