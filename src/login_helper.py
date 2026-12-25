# -*- coding: utf-8 -*-
"""打开浏览器完成抖音扫码登录，自动把 Cookie 写入 config/cookies.json。

Author: DSH419 · https://github.com/yimotep419

用法:
    python login_helper.py --out <cookies.json> [--timeout 600]

登录成功的判据：douyin.com 域下出现非空 sessionid。
脚本每 2 秒检查一次，检测到后写文件、打印 LOGIN_OK 并自动关闭浏览器。
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path


def _log(msg: str) -> None:
    print(msg, flush=True)


def _launch(p, channel: str | None = None):
    kwargs = {"headless": False, "args": ["--disable-blink-features=AutomationControlled"]}
    if channel:
        kwargs["channel"] = channel
    return p.chromium.launch(**kwargs)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(Path("config") / "cookies.json"))
    parser.add_argument("--timeout", type=int, default=600)
    args = parser.parse_args(argv)

    out_path = Path(args.out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        _log("ERROR: 未安装 playwright，请先执行 pip install playwright && playwright install chromium")
        return 2

    deadline = time.time() + max(60, args.timeout)
    with sync_playwright() as p:
        browser = None
        last_err = None
        # 优先用系统已安装的 Edge / Chrome，免去额外下载 Playwright 浏览器
        for channel in ("msedge", "chrome", None):
            try:
                browser = _launch(p, channel)
                break
            except Exception as exc:  # noqa: BLE001
                last_err = exc
        if browser is None:
            _log(f"ERROR: 浏览器启动失败：{last_err}")
            _log("提示：可执行 `python -m playwright install chromium` 安装内置浏览器。")
            return 3

        context = browser.new_context(
            locale="zh-CN",
            viewport={"width": 1280, "height": 860},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36"
            ),
        )
        page = context.new_page()
        _log("请在弹出的浏览器窗口里扫码/验证码登录抖音（登录成功后窗口会自动关闭）…")
        try:
            page.goto("https://www.douyin.com/", wait_until="domcontentloaded", timeout=60000)
        except Exception as exc:  # noqa: BLE001
            _log(f"提示：首页加载较慢（{exc}），可直接在窗口内操作登录。")

        last_tick = 0
        cookies = []
        try:
            while time.time() < deadline:
                try:
                    cookies = context.cookies()
                except Exception:  # noqa: BLE001
                    cookies = []
                picked = {}
                for c in cookies:
                    domain = (c.get("domain") or "").lower()
                    if not domain.endswith("douyin.com"):
                        continue
                    name = c.get("name")
                    value = c.get("value")
                    if name and value:
                        picked[name] = value
                if picked.get("sessionid"):
                    picked = {
                        k: v for k, v in picked.items()
                        if k in {
                            "sessionid", "sessionid_ss", "sid_tt", "sid_guard", "uid_tt", "uid_tt_ss",
                            "passport_csrf_token", "passport_csrf_token_default", "passport_auth_status",
                            "odin_tt", "ttwid", "msToken", "s_v_web_id", "__ac_nonce", "__ac_signature",
                            "UIFID", "UIFID_TEMP", "d_ticket", "x-web-secsdk-uid",
                            "_waftokenid", "bd_ticket_guard_client_web_domain",
                        } or k.startswith(("__security_mc_", "bd_ticket_guard_", "_bd_ticket_crypt_", "__security_server_"))
                    }
                    out_path.write_text(json.dumps(picked, ensure_ascii=False, indent=2), encoding="utf-8")
                    _log(f"LOGIN_OK {len(picked)} cookies -> {out_path}")
                    return 0
                now = int(time.time())
                if now - last_tick >= 20:
                    last_tick = now
                    _log("等待登录中…（请完成扫码并在手机上确认）")
                page.wait_for_timeout(2000)
        finally:
            try:
                context.close()
                browser.close()
            except Exception:  # noqa: BLE001
                pass

    _log("ERROR: 登录超时，未获取到 sessionid")
    return 1


if __name__ == "__main__":
    sys.exit(main())
