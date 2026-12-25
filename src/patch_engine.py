# -*- coding: utf-8 -*-
"""对 douyin-dl-cli 的两个本地增强补丁（幂等，可重复执行）。

Author: DSH419 · https://github.com/yimotep419

1) core/mix_downloader.py —— 合集直链也支持 start_time / end_time 日期过滤
2) core/api_client.py      —— 浏览器兜底优先用系统 Edge（channel=msedge），失败再回退内置 Chromium

用法：
    python patch_engine.py [runtime目录]
不传参数时自动使用程序目录下的 runtime。
"""
from __future__ import annotations

import sys
from pathlib import Path

MARK1 = "[2026 GUI patch]"
MARK2 = "[2026 GUI patch]"

PATCH_MIX_OLD = (
    "        aweme_list, result.incomplete_reason = await self._collect_mix_aweme_list(str(mix_id))\n\n"
    "        result.total = len(aweme_list)"
)
PATCH_MIX_NEW = (
    "        aweme_list, result.incomplete_reason = await self._collect_mix_aweme_list(str(mix_id))\n"
    "        # [2026 GUI patch] 合集直链同样支持 start_time / end_time 日期过滤\n"
    "        if self.config.get(\"start_time\") or self.config.get(\"end_time\"):\n"
    "            aweme_list = self._filter_by_time(aweme_list)\n\n"
    "        result.total = len(aweme_list)"
)

PATCH_API_OLD = (
    "            browser = await playwright.chromium.launch(\n"
    "                headless=headless,\n"
    "                args=[\n"
    "                    \"--disable-blink-features=AutomationControlled\",\n"
    "                    \"--disable-dev-shm-usage\",\n"
    "                    \"--no-sandbox\",\n"
    "                ],\n"
    "            )"
)
PATCH_API_NEW = (
    "            # [2026 GUI patch] 优先用系统 Edge/Chrome（Windows 自带 Edge，免下载 Chromium），\n"
    "            # 失败时回退到 Playwright 自带 Chromium。\n"
    "            _launch_args = {\n"
    "                \"headless\": headless,\n"
    "                \"args\": [\n"
    "                    \"--disable-blink-features=AutomationControlled\",\n"
    "                    \"--disable-dev-shm-usage\",\n"
    "                    \"--no-sandbox\",\n"
    "                ],\n"
    "            }\n"
    "            _channel = os.environ.get(\"DOUYIN_PW_CHANNEL\", \"msedge\")\n"
    "            browser = None\n"
    "            if _channel:\n"
    "                try:\n"
    "                    browser = await playwright.chromium.launch(channel=_channel, **_launch_args)\n"
    "                except Exception as _exc:  # noqa: BLE001\n"
    "                    logger.warning(\"Browser fallback channel %s failed: %s\", _channel, _exc)\n"
    "            if browser is None:\n"
    "                browser = await playwright.chromium.launch(**_launch_args)"
)


def apply(path: Path, old: str, new: str, mark: str) -> str:
    text = path.read_text(encoding="utf-8")
    if mark in text:
        return "already patched"
    if old not in text:
        return "SKIP: target block not found (engine version changed?)"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    return "patched"


def main(argv=None) -> int:
    argv = argv or sys.argv[1:]
    if argv:
        runtime = Path(argv[0]).resolve()
    else:
        runtime = Path(__file__).resolve().parent / "runtime"
    sp = runtime / "Lib" / "site-packages"
    if not sp.exists():
        print("site-packages not found:", sp)
        return 2

    mix = sp / "core" / "mix_downloader.py"
    api = sp / "core" / "api_client.py"
    print("mix_downloader:", apply(mix, PATCH_MIX_OLD, PATCH_MIX_NEW, MARK1))
    print("api_client    :", apply(api, PATCH_API_OLD, PATCH_API_NEW, MARK2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
