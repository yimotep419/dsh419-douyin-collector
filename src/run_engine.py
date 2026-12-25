# -*- coding: utf-8 -*-
"""带“浏览器页面通道”的引擎启动器 — DSH419 抖音采集工具

Author: DSH419 · https://github.com/yimotep419

背景：2026 年起抖音把 aweme/post、aweme/detail、mix/aweme、mix/detail 等接口放到了
ArgusSecurityPlugin 之后，普通 HTTP 请求（aiohttp + a_bogus）会被 403 拒绝；只有抖音
网页自己通过页面 SDK 发出的请求才带得上 uifid / x-secsdk-web-signature。

这个脚本用本机 Edge（Playwright 驱动，无需下载 Chromium）打开 douyin.com，保持一个
已加载网页 SDK 的页面；再把引擎的 DouyinAPIClient 注入 page_bridge，使所有被门禁的
接口都改为在该页面里 `fetch()` 发出。页面会自动补签名，接口即可正常返回数据。

用法（由 GUI 调用）：
    python run_engine.py -c config.yml
环境变量：
    DOUYIN_BRIDGE_COOKIES   cookies.json 路径（可选）
    DOUYIN_BRIDGE_HEADLESS  1/0，默认 1
    DOUYIN_PW_CHANNEL       msedge / chrome / 留空（用内置 chromium）
"""
from __future__ import annotations

import asyncio
import json
import os
import queue
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36"
)

FETCH_JS = """
async ([path, params, method, data]) => {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params || {})) {
    if (v !== undefined && v !== null) qs.append(k, String(v));
  }
  const url = path + (qs.toString() ? '?' + qs.toString() : '');
  const init = {
    method: method || 'GET',
    credentials: 'include',
    headers: {'Accept': 'application/json, text/plain, */*'}
  };
  if (init.method !== 'GET' && data !== undefined && data !== null) {
    init.body = (typeof data === 'string') ? data : JSON.stringify(data);
    init.headers['Content-Type'] = 'application/json';
  }
  const r = await fetch(url, init);
  const text = await r.text();
  return {status: r.status, text: text};
}
"""


class BridgeResult:
    __slots__ = ("http_status", "text", "body")

    def __init__(self, http_status: int, text: str):
        self.http_status = int(http_status or 0)
        self.text = text or ""
        # 桌面版 page_bridge 返回对象同时带 .text(原始文本) 与 .body(已解析的 dict)
        try:
            self.body = json.loads(self.text) if self.text else {}
        except Exception:  # noqa: BLE001
            self.body = self.text


class PlaywrightPageBridge:
    """把引擎的异步 fetch 请求转交给后台线程里 Playwright 页面执行。"""

    def __init__(self, cookies: Optional[Dict[str, str]] = None):
        self.cookies = cookies or {}
        self._jobs: "queue.Queue[Optional[dict]]" = queue.Queue()
        self._ready = threading.Event()
        self._start_error: Optional[str] = None
        self._closed = False
        self._headless = os.environ.get("DOUYIN_BRIDGE_HEADLESS", "1").strip() not in ("0", "false", "False")
        self._channel = os.environ.get("DOUYIN_PW_CHANNEL", "msedge").strip()
        self._thread = threading.Thread(target=self._worker, name="dy-page-bridge", daemon=True)
        self._thread.start()
        if not self._ready.wait(timeout=150):
            raise RuntimeError("浏览器页面通道初始化超时（150s）")
        if self._start_error:
            raise RuntimeError(self._start_error)

    # ---------- 后台线程：Playwright 同步 API ----------
    def _worker(self):
        try:
            from playwright.sync_api import sync_playwright
        except Exception as exc:  # noqa: BLE001
            self._start_error = f"playwright 不可用：{exc}"
            self._ready.set()
            return

        try:
            with sync_playwright() as p:
                browser = None
                last_err = None
                channels = [self._channel] if self._channel else []
                channels.append(None)  # 回退到 Playwright 内置 chromium
                for ch in channels:
                    try:
                        kwargs = {
                            "headless": self._headless,
                            "args": [
                                "--disable-blink-features=AutomationControlled",
                                "--disable-dev-shm-usage",
                                "--no-sandbox",
                            ],
                        }
                        if ch:
                            kwargs["channel"] = ch
                        browser = p.chromium.launch(**kwargs)
                        print(f"[bridge] 浏览器已启动: {ch or 'chromium'} headless={self._headless}", flush=True)
                        break
                    except Exception as exc:  # noqa: BLE001
                        last_err = exc
                if browser is None:
                    self._start_error = (
                        f"无法启动浏览器（已尝试 {self._channel or '-'} 与内置 chromium）：{last_err}\n"
                        "请确认系统已安装 Edge/Chrome，或执行 playwright install chromium。"
                    )
                    self._ready.set()
                    return

                context = browser.new_context(
                    locale="zh-CN",
                    user_agent=UA,
                    viewport={"width": 1536, "height": 864},
                )
                if self.cookies:
                    add = []
                    for k, v in self.cookies.items():
                        if not k or v is None:
                            continue
                        add.append({"name": str(k), "value": str(v), "domain": ".douyin.com", "path": "/"})
                    if add:
                        try:
                            context.add_cookies(add)
                        except Exception as exc:  # noqa: BLE001
                            print(f"[bridge] 注入 Cookie 失败（忽略）：{exc}", flush=True)

                page = context.new_page()
                try:
                    page.goto("https://www.douyin.com/", wait_until="domcontentloaded", timeout=60000)
                except Exception as exc:  # noqa: BLE001
                    print(f"[bridge] 首页加载提示：{exc}", flush=True)
                page.wait_for_timeout(3000)
                try:
                    title = page.title()
                except Exception:  # noqa: BLE001
                    title = ""
                print(f"[bridge] 页面就绪：{title or '(no title)'}", flush=True)
                self._ready.set()

                while True:
                    job = self._jobs.get()
                    if job is None:
                        break
                    try:
                        res = page.evaluate(
                            FETCH_JS,
                            [job["path"], job["params"], job["method"], job["data"]],
                        )
                        status = int(res.get("status") or 0)
                        text = res.get("text") or ""
                    except Exception as exc:  # noqa: BLE001
                        status, text = 0, f"bridge error: {exc}"
                    job["result"] = (status, text)
                    try:
                        job["loop"].call_soon_threadsafe(job["event"].set)
                    except RuntimeError:
                        pass

                try:
                    context.close()
                    browser.close()
                except Exception:  # noqa: BLE001
                    pass
        except Exception as exc:  # noqa: BLE001
            self._start_error = f"页面通道异常：{exc}"
            self._ready.set()
            while True:
                try:
                    job = self._jobs.get_nowait()
                except queue.Empty:
                    break
                if job is None:
                    break
                job["result"] = (0, f"bridge error: {self._start_error}")
                try:
                    job["loop"].call_soon_threadsafe(job["event"].set)
                except RuntimeError:
                    pass

    # ---------- 引擎调用的异步接口 ----------
    async def fetch(
        self,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        method: str = "GET",
        data: Any = None,
    ) -> BridgeResult:
        if self._closed:
            return BridgeResult(0, "bridge closed")
        loop = asyncio.get_running_loop()
        event = asyncio.Event()
        params = dict(params or {})
        # 引擎默认查询串带 uifid=""；页面通道下带空 uifid 会被 Argus 直接 403
        # ("Uifid Not Found")，去掉它后由页面 SDK 自行补全。
        if "uifid" in params and not params.get("uifid"):
            params.pop("uifid", None)
        job = {
            "path": path,
            "params": params,
            "method": (method or "GET").upper(),
            "data": data,
            "loop": loop,
            "event": event,
            "result": (0, "bridge: no result"),
        }
        self._jobs.put(job)
        await event.wait()
        status, text = job["result"]
        if getattr(self, "_debug_count", 0) < 12:
            self._debug_count = getattr(self, "_debug_count", 0) + 1
            print(f"[bridge] {method} {path} -> HTTP {status}", flush=True)
        return BridgeResult(status, text)

    def close(self):
        self._closed = True
        self._jobs.put(None)


def _load_cookies() -> Dict[str, str]:
    raw = os.environ.get("DOUYIN_BRIDGE_COOKIES", "").strip()
    candidates = [Path(raw)] if raw else []
    candidates += [Path("config") / "cookies.json", Path(".cookies.json")]
    for p in candidates:
        try:
            if p.exists():
                data = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return {str(k): str(v) for k, v in data.items() if v}
        except Exception:  # noqa: BLE001
            continue
    return {}


def main() -> int:
    # 保留传给 douyin-dl 的参数
    sys.argv = ["douyin-dl"] + sys.argv[1:]

    cookies = _load_cookies()
    bridge = PlaywrightPageBridge(cookies)

    import cli.main as cli_main
    from core.api_client import DouyinAPIClient as OrigAPIClient

    # 使用 DSH419 自己的启动横幅；上游引擎的 MIT 许可声明保留在 NOTICE/LICENSE 中
    def _dsh419_banner():
        print(
            "\n" + "=" * 62 + "\n"
            "  DSH419 抖音采集工具 2026  |  Author: DSH419\n"
            "  Page-Channel Downloader for Douyin  |  github.com/yimotep419\n"
            + "=" * 62,
            flush=True,
        )

    try:
        cli_main.display.show_banner = _dsh419_banner
    except Exception:  # noqa: BLE001
        pass

    class BridgeAPIClient(OrigAPIClient):
        def __init__(self, cookies, proxy=None, page_bridge=None):
            print("[bridge] 页面通道已注入 API 客户端", flush=True)
            super().__init__(cookies, proxy=proxy, page_bridge=page_bridge or bridge)

        async def get_user_info(self, sec_uid):
            # 原实现走 aiohttp(_request_json)，匿名/无 UIFID 时会拿到反爬空 200；
            # 改走页面通道，由抖音网页自己的 SDK 发请求。
            params = await self._default_query()
            params.update({"sec_user_id": sec_uid})
            data = await self._request_json_gated("/aweme/v1/web/user/profile/other/", params)
            if data:
                return data.get("user")
            return None

    cli_main.DouyinAPIClient = BridgeAPIClient

    try:
        cli_main.main()
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 0
    except KeyboardInterrupt:
        return 130
    finally:
        try:
            bridge.close()
        except Exception:  # noqa: BLE001
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
