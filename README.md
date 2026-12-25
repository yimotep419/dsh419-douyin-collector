# DSH419 抖音采集工具 2026

[![Author](https://img.shields.io/badge/Author-DSH419-blue)](https://github.com/yimotep419)
[![License](https://img.shields.io/badge/License-MIT-green)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11-yellow)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-lightgrey)]()

> 一个 Windows 图形化抖音采集工具：**输入作者主页 + 日期范围，批量无水印下载期间所有作品**；同时支持新版合集链接、单作品、图文、音乐与分享短链。
>
> 本项目的链接解析、页面通道、GUI、引擎补丁与文档均由 **DSH419** 编写。

![界面预览](assets/screenshot.png)

---

## 目录

- [为什么做这个项目](#为什么做这个项目)
- [功能特性](#功能特性)
- [支持的链接格式](#支持的链接格式)
- [快速开始](#快速开始)
- [使用教程](#使用教程)
- [工作原理](#工作原理)
- [目录结构](#目录结构)
- [从源码运行与构建](#从源码运行与构建)
- [逆向分析摘要](#逆向分析摘要)
- [常见问题](#常见问题)
- [第三方组件与许可](#第三方组件与许可)
- [免责声明](#免责声明)
- [Author](#author)

---

## 为什么做这个项目

手头有一个 2022 年的抖音采集工具（PyInstaller + Python 3.8 + PyQt5，90MB）。它的链接解析只有 5 条老正则：

- 只认 `www.douyin.com/(user|video)/...` 与 `iesdouyin.com/share/...`
- 短链限死 6~9 位且必须带结尾 `/`
- **完全不认识现在的合集地址 `www.douyin.com/collection/{mix_id}`**

逆向之后还发现，只改正则也救不回来：老版的采集接口（`iesdouyin.com/web/api/v2/...`、页面 `RENDER_DATA`）已经失效，而现在的 `aweme/post`、`aweme/detail`、`mix/aweme`、`mix/detail` 等接口都被 **ArgusSecurityPlugin** 门禁，普通 HTTP 请求一律 403，只有抖音网页自己的 SDK 在页面内发出的请求带得上 `uifid` 与 `x-secsdk-web-signature`。

于是重做了这一版：

| 模块 | 做法 |
|---|---|
| 链接解析 | 重写为 `src/douyin_links.py`，兼容旧格式，补齐合集/图文/modal_id/短链/分享文案 |
| 页面通道 | `src/run_engine.py` 用 Playwright 驱动本机 Edge 打开抖音，把被门禁的接口改到页面内 `fetch()` 发出 |
| 下载内核 | douyin-dl-cli 2.1.1（MIT），原生支持日期过滤、增量下载、`play_addr` 无水印源 |
| 引擎补丁 | 合集直链也走日期过滤；浏览器兜底优先系统 Edge；修正空 `uifid` 触发 403 |
| 图形界面 | tkinter 重写：链接识别、日期快捷选择、扫码登录、实时日志、任务停止 |
| 打包 | PyInstaller 单文件 exe（带 DSH419 版本信息与图标）；运行时使用独立 Python 3.11 环境 |

原程序保持原样，本项目是完全独立的新工具目录。

---

## 功能特性

- **作者主页 + 日期范围**：例如填 `2025-01-01` 到 `2025-12-31`，只下载这段时间内发布的作品；结束日期包含当天。
- **新版合集链接**：`/collection/{mix_id}`、`/mix/{mix_id}`、旧版 `/share/mix/detail/{mix_id}` 均可识别并下载，合集同样支持日期范围。
- **单作品 / 图文 / 音乐**：`/video/{id}`、`/note/{id}`、`/music/{id}`、任意页面 `?modal_id={id}`。
- **分享短链**：`v.douyin.com`、`v.iesdouyin.com` 任意长度短码；支持整段分享文案、裸 19 位作品 ID。
- **无水印下载**：优先取作品 `play_addr`（`watermark=0`）播放源；画质可选 最高 / 原画源 / 1080p / 720p / 540p / 480p。
- **增量下载**：默认跳过已下载的作品；可取消勾选强制重下。
- **登录**：浏览器扫码登录（本机 Edge）自动保存 Cookie；也支持手动粘贴 Cookie。
- **附加内容**：可选保存封面、音乐、JSON 元数据、置顶作品、作者主页合集。
- **界面友好**：识别结果实时展示、日期快捷按钮（近7天/近30天/近90天/今年）、实时日志、任务停止、目录快捷打开。

> 无水印说明：指下载地址取抖音提供的无 watermark 播放源；付费/加密长视频不在默认下载范围。

---

## 支持的链接格式

| 类型 | 示例 |
|---|---|
| 作者主页 | `https://www.douyin.com/user/MS4wLjABAAAA...` |
| 新版合集 | `https://www.douyin.com/collection/7514361363695683611` |
| 其他合集形态 | `https://www.douyin.com/mix/7514361363695683611` |
| 旧分享页合集 | `https://www.iesdouyin.com/share/mix/detail/7514361363695683611` |
| 单作品 | `https://www.douyin.com/video/7301234567890123456` |
| 图文 / 图集 | `https://www.douyin.com/note/7301234567890123456` |
| 任意页面弹窗 | `https://www.douyin.com/discover?modal_id=7301234567890123456` |
| 音乐 | `https://www.douyin.com/music/7000000000000000001` |
| 分享短链 | `https://v.douyin.com/iRNBho6u/` |
| 作品 ID | 单独的 19 位数字 |
| 整段分享文案 | `7.94 复制打开抖音，看看【xxx的作品】 https://v.douyin.com/iRNBho6u/` |

主页带 `?modal_id=` 时按单作品处理；`?showTab=collection` 会提示可勾选“作者主页同时采集其合集”。

---

## 快速开始

### 方式一：使用 Release 包（推荐普通用户）

1. 到 [Releases](https://github.com/yimotep419/dsh419-douyin-collector/releases) 下载 `DSH419抖音采集工具2026-win64.zip` 并解压。
2. 双击 **`DSH419抖音采集工具2026.exe`**。
3. 按下方[使用教程](#使用教程)操作。

Release 包目录结构：

```
DSH419抖音采集工具2026\
├─ DSH419抖音采集工具2026.exe   主程序
├─ run_engine.py                引擎启动器（页面通道）
├─ douyin_links.py              链接解析
├─ login_helper.py              扫码登录
├─ patch_engine.py              引擎补丁（幂等）
├─ runtime\                     独立 Python 3.11 运行时（含 douyin-dl-cli、Playwright）
├─ config\                      登录 Cookie（登录后生成）
├─ data\                        增量下载数据库
├─ logs\                        任务日志
├─ 使用说明.md
└─ 逆向分析报告.md
```

> 运行环境：Windows 10 / 11 x64，系统已安装 Edge（Windows 自带）或 Chrome。

### 方式二：从源码运行（开发者）

需要 Python 3.11。

```powershell
git clone https://github.com/yimotep419/dsh419-douyin-collector.git
cd dsh419-douyin-collector

py -3.11 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-dev.txt

# 给引擎打两处补丁（合集日期过滤 / 浏览器兜底用系统 Edge）
.\.venv\Scripts\python src\patch_engine.py .venv

# 启动 GUI（会自动使用 .venv 里的运行时）
.\.venv\Scripts\python src\gui.py
```

> 默认用系统 Edge 的 Playwright 通道，无需额外下载 Chromium；也可以用 `python -m playwright install chromium` 安装内置浏览器作为回退。

---

## 使用教程

### 1. 按日期下载作者主页期间全部视频（核心用法）

1. 粘贴作者主页链接到 **“1. 链接”** 输入框，例如：
   `https://www.douyin.com/user/MS4wLjABAAAA...`
2. 点击 **“识别链接”**，下方绿色显示 `● 作者主页（MS4wLjABAAAA...）`。
3. 在 **“2. 日期范围”** 勾选 **“从”** 和 **“到”**，填写 `YYYY-MM-DD`；也可以直接点 **“近7天 / 近30天 / 近90天 / 今年 / 全部”**。
4. **画质** 保持 **“最高画质（无水印）”**。
5. 点击 **“开始下载”**。文件保存结构：

```
作品保存\
└─ 作者昵称\
   └─ post\
      └─ 2026-12-17_标题_作品ID\
         ├─ 2026-12-17_标题_作品ID.mp4
         └─ download_manifest.jsonl（全局清单）
```

> 未登录通常能拿到第一页（约 18 条）；要翻页抓取更早的作品，请先完成扫码登录。

### 2. 下载合集

1. 粘贴合集链接：`https://www.douyin.com/collection/7514361363695683611`
2. 点击“识别链接” → 显示 `● 合集（7514361363695683611）`。
3. 可同时设置日期范围（合集也支持）；点“开始下载”。
4. 产物在 `作者昵称\mix\合集名\日期_标题_ID\`。

### 3. 浏览器扫码登录

1. 点击 **“浏览器扫码登录”**，会弹出 Edge 窗口打开抖音首页。
2. 用抖音 App 扫码并在手机上确认。
3. 检测到 `sessionid` 后窗口自动关闭，Cookie 保存到 `config\cookies.json`，界面状态变为“已登录”。

也可以点 **“手动粘贴 Cookie”**：从浏览器开发者工具复制整段 `a=b; c=d` 或 Cookie JSON 粘贴保存。

### 4. 选项说明

| 选项 | 作用 |
|---|---|
| 保存封面 | 额外保存作品封面 jpg |
| 保存音乐 | 额外保存作品背景音乐 |
| 保存 JSON 元数据 | 额外保存作品详情 JSON |
| 包含置顶作品 | 默认跳过主页置顶作品；勾选后包含 |
| 作者主页同时采集其合集 | 作者主页同时按 `mix` 模式采集主页合集 |
| 增量下载 | 跳过已下载过的作品（默认开启） |
| 同时下载线程 | 1–10，默认 3；风控时建议降到 1 |

---

## 工作原理

```
┌─────────────────────────────┐
│   GUI (src/gui.py)          │  链接识别 / 日期 / 选项 / 日志
└──────────────┬──────────────┘
               │ 生成 config.yml，启动子进程
               ▼
┌─────────────────────────────┐
│ run_engine.py               │
│  Playwright → 本机 Edge     │  打开 www.douyin.com
│  page_bridge.fetch()        │  在页面内 fetch 被门禁接口
└──────────────┬──────────────┘
               │ 注入 DouyinAPIClient(page_bridge=...)
               ▼
┌─────────────────────────────┐
│ douyin-dl-cli 2.1.1 引擎    │
│  作者主页/合集/单作品解析   │
│  start_time / end_time 过滤 │
│  play_addr(watermark=0) 选择│
│  下载 / 增量数据库 / 命名   │
└─────────────────────────────┘
```

关键点：

1. **链接解析**：`douyin_links.py` 把各种输入归一化成引擎认识的规范链接（如 `/collection/{id}`）。
2. **页面通道**：`run_engine.py` 用 Playwright 打开抖音首页，把 API 请求改为在页面里 `fetch(path + params)`；页面 SDK 自动补 `uifid` 与签名，Argus 不再返回 403。请求参数里的空 `uifid` 会被去掉，否则页面内也会被拒。
3. **引擎补丁**：`patch_engine.py` 让合集直链支持日期过滤；浏览器兜底优先 `channel=msedge`；子进程 Temp 落到程序目录。
4. **无水印**：画质选择走 `play_addr` 系列并优先 `watermark=0`；不使用带水印的播放地址。

更详细的逆向过程见 [docs/逆向分析报告.md](docs/逆向分析报告.md)，使用说明见 [docs/使用说明.md](docs/使用说明.md)。

---

## 目录结构

```
dsh419-douyin-collector/
├─ .github/workflows/build.yml   GitHub Actions：自动构建 Windows exe
├─ assets/
│  ├─ dsh419_logo.png            项目 Logo
│  └─ screenshot.png             GUI 截图
├─ docs/
│  ├─ 使用说明.md
│  └─ 逆向分析报告.md
├─ scripts/
│  ├─ setup_runtime.ps1          创建运行时 venv 并安装依赖
│  ├─ build_exe.ps1              构建 DSH419抖音采集工具2026.exe
│  └─ package_release.ps1        组装可发布的 Release 目录
├─ src/
│  ├─ gui.py                     tkinter GUI
│  ├─ douyin_links.py            新版链接解析
│  ├─ run_engine.py              页面通道 + 引擎启动器
│  ├─ login_helper.py            扫码登录获取 Cookie
│  ├─ patch_engine.py            引擎补丁（幂等）
│  └─ dsh419.ico                 应用图标
├─ tests/
│  └─ test_links.py              链接解析自测（无需联网）
├─ CHANGELOG.md
├─ LICENSE                       MIT（DSH419）
├─ NOTICE                        第三方组件许可声明
├─ README.md
├─ requirements.txt
├─ requirements-dev.txt
└─ version_info.txt              PyInstaller Windows 版本资源
```

---

## 从源码运行与构建

### 创建运行时

```powershell
# 方式 A：使用脚本（创建 .venv、安装依赖、打补丁）
powershell -ExecutionPolicy Bypass -File scripts\setup_runtime.ps1

# 方式 B：手动
py -3.11 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
.\.venv\Scripts\python src\patch_engine.py .venv
```

### 运行测试

```powershell
.\.venv\Scripts\python tests\test_links.py
```

### 构建 exe

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build_exe.ps1
# 产物：dist\DSH419抖音采集工具2026.exe
```

或手动执行：

```powershell
.\.venv\Scripts\pyinstaller --noconfirm --clean --onefile --noconsole `
  --name "DSH419抖音采集工具2026" `
  --icon src\dsh419.ico --add-data "src\dsh419.ico;." `
  --version-file version_info.txt `
  --distpath dist --workpath build --specpath build src\gui.py
```

### 组装 Release

```powershell
powershell -ExecutionPolicy Bypass -File scripts\package_release.ps1
# 产物：release\DSH419抖音采集工具2026\  （含 exe、runtime、脚本、文档）
```

---

## 逆向分析摘要

原程序 `抖音采集工具Gui版_x64_20220208.exe` 的关键结论：

- **打包**：PyInstaller onefile + Python 3.8 + PyQt5；核心为 `main.py`（GUI）与 `globalfun.py`（网络逻辑）。
- **链接解析**：`DialogAdd.startAdd` 仅 5 条正则，只识别 `user/video`、旧分享页、6–9 位短链与 19 位 ID；新版 `/collection/{mix_id}` 不在任何规则内。
- **接口**：全部为 2022 年 `iesdouyin.com/web/api/v2/...`，`_signature` 为随机串；页面依赖 `RENDER_DATA`。实测作者作品接口返回空 200，合集接口返回 `status_code:4`，均已失效。
- **门禁**：2026 年起 `aweme/post`、`aweme/detail`、`mix/aweme`、`mix/detail` 等接口被 Argus 保护，普通 HTTP 403（`Uifid Not Found`）。
- **新方案**：重写链接解析 + Playwright(Edge) 页面通道 + douyin-dl-cli 引擎 + 日期过滤补丁，并重做 GUI。

完整分析、实测数据与截图见 [docs/逆向分析报告.md](docs/逆向分析报告.md)。

---

## 常见问题

**Q：为什么日志里出现 `[bridge] 浏览器已启动: msedge headless=True`？**
A：这是页面通道：用本机 Edge 以无头模式打开抖音，在页面内发签名请求。无需手动操作浏览器，也无需安装 Chromium。

**Q：没有登录能下载吗？**
A：能拿到第一页（约 18 条）作品；翻页拿更早的作品需要登录（游客第二页起只返回空结果）。合集同理。

**Q：提示验证码 / 安全校验 / 403？**
A：先在“浏览器扫码登录”里完成一次安全验证，再重试；把下载线程降到 1，等几分钟再试。

**Q：下载速度慢 / 文件很大？**
A：默认“最高画质（无水印）”会下载高清源（1080p 以上，单个文件可达上百 MB）。可改选 720p / 540p。

**Q：Cookie 过期怎么办？**
A：重新点“浏览器扫码登录”即可覆盖 `config\cookies.json`。

**Q：界面上没看到旧版的 Excel 导出？**
A：新版默认生成 `download_manifest.jsonl` 清单（含作者、作品 ID、标题、日期、文件路径）；需要 Excel 时可导入该清单或使用 `--json` 选项保存元数据。

---

## 第三方组件与许可

本项目代码采用 **MIT License**，版权归 **DSH419** 所有，详见 [LICENSE](LICENSE)。

运行/构建时使用以下第三方组件（完整声明见 [NOTICE](NOTICE)）：

| 组件 | 用途 | 许可 |
|---|---|---|
| [douyin-dl-cli 2.1.1](https://github.com/jiji262/douyin-downloader) | 下载内核（作者 jiji262） | MIT |
| [Playwright](https://github.com/microsoft/playwright-python) | 驱动本机 Edge 的页面通道 | Apache-2.0 |
| [PyInstaller](https://github.com/pyinstaller/pyinstaller) | 打包 exe | GPL-2.0-or-later + bootloader exception |
| [Python 3.11](https://www.python.org/) | 运行时 | PSF License |

> 注：`douyin-dl-cli` 仅作为第三方下载引擎被调用；本项目与它不存在隶属关系，项目作者署名为 **DSH419**。按照 MIT 协议，我们保留其版权与许可声明在 NOTICE 中。

---

## 免责声明

- 本项目仅供学习、技术研究与**个人数据备份**使用。
- 请遵守当地法律法规及平台规则，不要将下载内容用于商业传播、二次分发或侵权用途。
- 本项目与抖音 / 字节跳动无任何关联；相关商标归其权利人所有。
- 因使用或滥用本工具产生的一切后果，由使用者自行承担。

---

## Author

**DSH419**

- GitHub: [https://github.com/yimotep419](https://github.com/yimotep419)
- 如果这个项目对你有帮助，欢迎 Star ⭐ 或提交 Issue / PR。
