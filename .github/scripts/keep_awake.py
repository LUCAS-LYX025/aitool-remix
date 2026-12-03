"""访问线上 Streamlit 应用，防止 Community Cloud 将其休眠。

判定依据（不要用主页 HTML 判断——醒着和休眠返回同一份 JS 壳）：
  GET /~/+/_stcore/health
    - HTTP 200 + body "ok"  -> 应用醒着
    - HTTP 400 + 空 body    -> 应用休眠
策略：真实浏览器会话访问 -> 若落在休眠门则点唤醒按钮 -> 轮询 health 直到 ok。
只有 health 真正返回 ok 才算成功；超时明确失败，让 CI 报警而不是假成功。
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

POLL_TIMEOUT_S = 420       # 冷启动实测 2~5 分钟，留 7 分钟余量
POLL_INTERVAL_S = 10
GATE_WAIT_S = 60           # 等休眠门由 JS 渲染出来的时间
PAGE_TIMEOUT_MS = 120_000

WAKE_BUTTON_LABELS = [
    "Yes, get this app back up!",
    "Yes, get this app back up",
    "get this app back up",
    "是的，让这个应用重新上线",
    "让这个应用重新上线",
    "重新启动",
    "唤醒",
]


def health_is_ok(health_url: str = HEALTH_URL) -> bool:
    """health 端点返回 200 且 body 恰为 ok 才算应用已就绪。"""
    try:
        req = urllib.request.Request(
            health_url, headers={"User-Agent": "aitool-remix-keep-awake/2.0"}
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = resp.read().decode("utf-8", "replace").strip()
            return resp.status == 200 and body == "ok"
    except urllib.error.HTTPError:
        return False
    except Exception as exc:
        print(f"[keep-awake] health 探测异常: {exc}", flush=True)
        return False


def click_wake_gate(page) -> bool:
    """若页面落在休眠门，点掉唤醒按钮，返回是否点到。"""
    for label in WAKE_BUTTON_LABELS:
        try:
            btn = page.get_by_role("button", name=label)
            if btn.count() > 0:
                btn.first.click(timeout=8_000)
                print(f"[keep-awake] 已点击休眠门按钮: {label}", flush=True)
                return True
        except Exception:
            continue
    return False


def visit_with_browser() -> None:
    """用真实浏览器会话访问应用；休眠时点击唤醒按钮。"""
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"]
            )
            try:
                page = browser.new_page(locale="en-US")
                page.goto(APP_URL, wait_until="domcontentloaded", timeout=PAGE_TIMEOUT_MS)
                print(f"[keep-awake] 浏览器已打开, url={page.url}", flush=True)

                # 若 health 仍非 ok，说明落在休眠门，轮询点击唤醒按钮
                deadline = time.monotonic() + GATE_WAIT_S
                while time.monotonic() < deadline and not health_is_ok():
                    if click_wake_gate(page):
                        break
                    page.wait_for_timeout(1500)

                # 保持会话，确保 WebSocket 握手与闲置计时器重置
                page.wait_for_timeout(8000)
            finally:
                browser.close()
    except Exception as exc:
        print(f"[keep-awake] 浏览器访问异常（仍继续按 health 判定）: {exc}", flush=True)


def main() -> int:
    print(f"[keep-awake] 目标应用: {APP_URL}", flush=True)
    print(f"[keep-awake] health: {HEALTH_URL}", flush=True)
    print(
        f"[keep-awake] 初始状态: {'ok (醒着)' if health_is_ok() else '休眠/不可达'}",
        flush=True,
    )

    visit_with_browser()

    print("[keep-awake] 等待应用完成冷启动...", flush=True)
    deadline = time.monotonic() + POLL_TIMEOUT_S
    attempt = 0
    while time.monotonic() < deadline:
        attempt += 1
        if health_is_ok():
            print(
                f"[keep-awake] 成功：health=ok（第 {attempt} 次探测）", flush=True
            )
            return 0
        if attempt % 6 == 0:
            print(f"[keep-awake] 冷启动中... 已探测 {attempt} 次", flush=True)
        time.sleep(POLL_INTERVAL_S)

    print(
        f"[keep-awake] 失败：{POLL_TIMEOUT_S}s 内 health 未返回 ok，"
        "应用仍处于休眠或不可达。",
        file=sys.stderr,
        flush=True,
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
