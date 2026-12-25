# Changelog

## 2026.12.25 — v2026.12

首个 DSH419 版本。

### 新增
- 重写链接解析 `src/douyin_links.py`：
  - 支持新版合集 `/collection/{mix_id}`、`/mix/{mix_id}`、旧版 `/share/mix/detail/{mix_id}`
  - 支持任意页面弹窗 `?modal_id={aweme_id}`
  - 支持图文 `/note/{id}`、`/gallery/{id}`、`/slides/{id}`
  - 支持 `v.douyin.com` / `v.iesdouyin.com` 任意长度短链、整段分享文案、裸 19 位作品 ID
  - 统一归一化为引擎可用的规范链接
- 新增 `src/run_engine.py` 页面通道：
  - Playwright 驱动本机 Edge 打开抖音，页面内 `fetch()` 被 Argus 门禁的接口
  - 修复空 `uifid` 触发 403 的问题
  - 用 DSH419 启动横幅替换上游引擎默认横幅
- 新增作者主页 + 日期范围下载（`start_time` / `end_time`，结束日包含当天）
- 新增 tkinter GUI：链接识别、日期快捷选择、画质、线程、封面/音乐/JSON、置顶、增量下载、扫码登录、手动 Cookie、实时日志、任务停止
- 新增 `src/login_helper.py`：Edge 扫码登录自动保存 `config/cookies.json`
- 新增 `src/patch_engine.py`：合集直链日期过滤补丁、浏览器兜底优先系统 Edge
- 新增 `src/test_links.py`：15 类链接 + 文案 + 短链 + 去重自测
- 新增 DSH419 品牌图标与 Windows 版本资源（CompanyName / LegalCopyright / OriginalFilename 均为 DSH419）
- 新增 GitHub Actions Windows 构建工作流与 release 打包脚本
- 新增中文 README、使用说明、逆向分析报告、LICENSE、NOTICE

### 修复（相对原版 2022 工具）
- 原版合集链接无法识别（`DialogAdd.startAdd` 5 条老正则）
- 原版短链长度固定 6–9 位且要求结尾 `/`
- 原版仅逐行匹配，分享文案中夹带链接时抓不到
- 原版 `iesdouyin.com/web/api/v2` 接口已失效（空 200 / status_code 4）
- 原版依赖 `RENDER_DATA` 页面 JSON，现已不存在

### 第三方
- 下载内核：douyin-dl-cli 2.1.1（MIT，jiji262）
- 页面驱动：Playwright（Apache-2.0）
- 打包：PyInstaller（GPL-2.0-or-later + bootloader exception）
- 详见 `NOTICE`
