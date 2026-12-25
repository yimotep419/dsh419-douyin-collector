# -*- coding: utf-8 -*-
"""DSH419 抖音采集工具 2026（GUI，tkinter 版）

Author: DSH419
Project: https://github.com/yimotep419
下载内核：douyin-dl-cli 2.1.1（MIT，见 NOTICE）
主要改造：
  * 重写链接解析：支持新版合集 /collection/{mix_id}、/mix/{mix_id}、旧版 /share/mix/detail、
    任意页面弹窗 ?modal_id=、图文 /note/，以及 v.douyin.com / v.iesdouyin.com 任意长度短链
  * Playwright(Edge) 页面通道：把被 Argus 门禁的接口改到抖音页面内 fetch 发出
  * 作者主页 + 日期范围，按日期区间批量下载期间全部作品（无水印 play_addr）
  * 新版 tkinter 界面：链接识别、扫码登录、日期快捷选择、实时日志
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

import douyin_links as dl

APP_NAME = "DSH419 抖音采集工具"
VERSION = "2026.12"
AUTHOR = "DSH419"
HOMEPAGE = "https://github.com/yimotep419"
QUALITY_LABELS = [
    "最高画质（无水印）",
    "原画源（最大文件优先）",
    "1080p",
    "720p",
    "540p",
    "480p",
]
QUALITY_VALUES = ["highest", "original", "1080p", "720p", "540p", "480p"]
DATE_FMT = "%Y-%m-%d"


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def find_runtime() -> Path:
    here = app_dir()
    candidates = [
        here / "runtime",
        here / ".venv",
        here.parent / "runtime",
        here.parent / "venv",
        here.parent / ".venv",
    ]
    env = os.environ.get("DOUYIN_DL_RUNTIME")
    if env:
        candidates.insert(0, Path(env))
    for c in candidates:
        if (c / "Scripts" / "python.exe").exists():
            return c
    return candidates[0]


APP_DIR = app_dir()
RUNTIME = find_runtime()
PYTHON = RUNTIME / "Scripts" / "python.exe"
CONFIG_PATH = APP_DIR / "config.yml"
COOKIE_PATH = APP_DIR / "config" / "cookies.json"
LOG_DIR = APP_DIR / "logs"
STATE_PATH = APP_DIR / "ui_state.json"
DEFAULT_SAVE_DIR = APP_DIR / "作品保存"


def engine_env() -> dict:
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUNBUFFERED"] = "1"
    env.pop("DOUYIN_COOKIE", None)
    # 给 run_engine.py 的页面通道用：Cookie 文件路径 & 默认无头模式
    env["DOUYIN_BRIDGE_COOKIES"] = str(COOKIE_PATH)
    env.setdefault("DOUYIN_BRIDGE_HEADLESS", "1")
    # Playwright / 引擎在部分受限环境无法写系统 Temp，统一落到程序目录下
    tmp_dir = APP_DIR / "tmp"
    try:
        tmp_dir.mkdir(parents=True, exist_ok=True)
        env["TEMP"] = str(tmp_dir)
        env["TMP"] = str(tmp_dir)
    except OSError:
        pass
    return env


class MainWindow:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(f"{APP_NAME} v{VERSION}")
        self.root.geometry("1040x920")
        self.root.minsize(940, 780)
        self.root.configure(bg="#f5f6f8")

        self.q: "queue.Queue[tuple]" = queue.Queue()
        self._links = []
        self._links_source_text = None
        self._parse_running = False
        self._pending_start = False
        self._run_proc = None
        self._run_running = False
        self._login_proc = None
        self._login_running = False
        self._log_file = None
        self._last_save_dir = DEFAULT_SAVE_DIR

        self._build_style()
        self._build_ui()
        self._load_state()
        self._refresh_cookie_status()
        self.root.after(80, self._poll)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ---------------- style / UI ----------------
    def _build_style(self):
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TFrame", background="#f5f6f8")
        style.configure("Card.TLabelframe", background="#ffffff", bordercolor="#d9dce3")
        style.configure("Card.TLabelframe.Label", background="#ffffff", foreground="#2b3a55",
                        font=("Microsoft YaHei UI", 10, "bold"))
        style.configure("TLabel", background="#ffffff", font=("Microsoft YaHei UI", 9))
        style.configure("Hint.TLabel", background="#ffffff", foreground="#6b7280",
                        font=("Microsoft YaHei UI", 9))
        style.configure("Bg.TLabel", background="#f5f6f8", foreground="#4b5563",
                        font=("Microsoft YaHei UI", 9))
        style.configure("TButton", font=("Microsoft YaHei UI", 9), padding=(10, 5))
        style.configure("Primary.TButton", font=("Microsoft YaHei UI", 10, "bold"), padding=(18, 7))
        style.configure("TCheckbutton", background="#ffffff", font=("Microsoft YaHei UI", 9))
        style.configure("TEntry", padding=4)
        style.configure("TCombobox", padding=4)

    def _build_ui(self):
        root = self.root

        header = ttk.Label(
            root,
            text="粘贴作者主页 / 合集 / 单作品链接（支持整段分享文案与 v.douyin.com 短链）。"
                 "作者主页可设定起止日期，只下载区间内的无水印作品。",
            style="Bg.TLabel",
            wraplength=980,
            justify="left",
        )
        header.pack(fill="x", padx=16, pady=(10, 4))

        # ---- 1. 链接 ----
        g1 = ttk.LabelFrame(root, text=" 1. 链接 ", style="Card.TLabelframe", padding=10)
        g1.pack(fill="x", padx=16, pady=6)
        self.link_text = tk.Text(g1, height=5, wrap="word", font=("Consolas", 10),
                                 relief="solid", bd=1, highlightthickness=0)
        self.link_text.pack(fill="x")
        self.link_text.insert(
            "1.0",
            "https://www.douyin.com/user/MS4wLjABAAAA...\n"
            "https://www.douyin.com/collection/7234567890123456789"
        )
        self.link_text.bind("<<Modified>>", self._on_text_modified)
        self.link_text.edit_modified(False)

        row = ttk.Frame(g1)
        row.pack(fill="x", pady=(6, 2))
        self.btn_parse = ttk.Button(row, text="识别链接", command=lambda: self._start_parse(False))
        self.btn_parse.pack(side="left")
        ttk.Button(row, text="清空", command=self._clear_links).pack(side="left", padx=(6, 0))
        ttk.Label(row, text="支持：作者主页 /user/…、合集 /collection/…、作品 /video/…、图文 /note/…、短链、分享文案、19 位作品 ID",
                  style="Hint.TLabel").pack(side="left", padx=(10, 0))

        self.parse_label = tk.Label(g1, text="尚未识别链接。", anchor="w", justify="left",
                                    bg="#ffffff", fg="#6b7280", font=("Microsoft YaHei UI", 9),
                                    wraplength=950)
        self.parse_label.pack(fill="x", pady=(4, 0))

        # ---- 2. 日期 ----
        g2 = ttk.LabelFrame(
            root, text=" 2. 日期范围（对作者主页作品 / 主页合集 / 合集链接生效） ",
            style="Card.TLabelframe", padding=10,
        )
        g2.pack(fill="x", padx=16, pady=6)
        row2 = ttk.Frame(g2)
        row2.pack(fill="x")
        self.var_chk_start = tk.BooleanVar(value=False)
        self.var_chk_end = tk.BooleanVar(value=False)
        self.var_start = tk.StringVar(value=(_dt.date.today() - _dt.timedelta(days=30)).strftime(DATE_FMT))
        self.var_end = tk.StringVar(value=_dt.date.today().strftime(DATE_FMT))

        ttk.Checkbutton(row2, text="从", variable=self.var_chk_start,
                        command=self._toggle_dates).pack(side="left")
        self.entry_start = ttk.Entry(row2, textvariable=self.var_start, width=12, state="disabled")
        self.entry_start.pack(side="left", padx=(4, 12))
        ttk.Checkbutton(row2, text="到", variable=self.var_chk_end,
                        command=self._toggle_dates).pack(side="left")
        self.entry_end = ttk.Entry(row2, textvariable=self.var_end, width=12, state="disabled")
        self.entry_end.pack(side="left", padx=(4, 16))
        for label, days in (("全部", None), ("近7天", 6), ("近30天", 29), ("近90天", 89), ("今年", -1)):
            ttk.Button(row2, text=label, width=6,
                       command=lambda d=days: self._quick_date(d)).pack(side="left", padx=2)
        ttk.Label(g2, text="不勾选 = 不限制日期；格式 YYYY-MM-DD，结束日期包含当天。",
                  style="Hint.TLabel").pack(fill="x", pady=(4, 0))

        # ---- 3. 下载设置 ----
        g3 = ttk.LabelFrame(root, text=" 3. 下载设置 ", style="Card.TLabelframe", padding=10)
        g3.pack(fill="x", padx=16, pady=6)
        grid = ttk.Frame(g3)
        grid.pack(fill="x")

        ttk.Label(grid, text="保存到").grid(row=0, column=0, sticky="w")
        self.var_save = tk.StringVar(value=str(DEFAULT_SAVE_DIR))
        ttk.Entry(grid, textvariable=self.var_save).grid(row=0, column=1, columnspan=5, sticky="ew", padx=6)
        ttk.Button(grid, text="浏览…", command=self._browse_save_dir).grid(row=0, column=6)
        grid.columnconfigure(1, weight=1)

        ttk.Label(grid, text="画质").grid(row=1, column=0, sticky="w", pady=(8, 0))
        self.var_quality = tk.StringVar(value=QUALITY_LABELS[0])
        self.quality_combo = ttk.Combobox(grid, textvariable=self.var_quality, values=QUALITY_LABELS,
                                          state="readonly", width=24)
        self.quality_combo.grid(row=1, column=1, sticky="w", padx=6, pady=(8, 0))
        ttk.Label(grid, text="下载线程").grid(row=1, column=2, sticky="w", pady=(8, 0))
        self.var_threads = tk.IntVar(value=3)
        ttk.Spinbox(grid, from_=1, to=10, textvariable=self.var_threads, width=5).grid(
            row=1, column=3, sticky="w", padx=6, pady=(8, 0))

        opts = ttk.Frame(g3)
        opts.pack(fill="x", pady=(8, 0))
        self.var_pinned = tk.BooleanVar(value=False)
        self.var_cover = tk.BooleanVar(value=False)
        self.var_music = tk.BooleanVar(value=False)
        self.var_json = tk.BooleanVar(value=False)
        self.var_user_mix = tk.BooleanVar(value=False)
        self.var_increase = tk.BooleanVar(value=True)
        ttk.Checkbutton(opts, text="包含置顶作品", variable=self.var_pinned).pack(side="left")
        ttk.Checkbutton(opts, text="保存封面", variable=self.var_cover).pack(side="left", padx=(12, 0))
        ttk.Checkbutton(opts, text="保存音乐", variable=self.var_music).pack(side="left", padx=(12, 0))
        ttk.Checkbutton(opts, text="保存 JSON 元数据", variable=self.var_json).pack(side="left", padx=(12, 0))
        ttk.Checkbutton(opts, text="作者主页同时采集其合集", variable=self.var_user_mix).pack(side="left", padx=(12, 0))
        ttk.Checkbutton(opts, text="增量下载（跳过已下载）", variable=self.var_increase).pack(side="left", padx=(12, 0))

        ttk.Label(
            g3,
            text="下载走抖音 play_addr 无 watermark 播放源（默认最高画质）；作者主页 / 合集列表需要登录 Cookie。",
            style="Hint.TLabel",
        ).pack(fill="x", pady=(6, 0))

        # ---- 4. 登录 ----
        g4 = ttk.LabelFrame(root, text=" 4. 登录状态 ", style="Card.TLabelframe", padding=10)
        g4.pack(fill="x", padx=16, pady=6)
        row4 = ttk.Frame(g4)
        row4.pack(fill="x")
        self.cookie_label = tk.Label(row4, text="未检测到登录 Cookie", bg="#ffffff",
                                     font=("Microsoft YaHei UI", 9, "bold"), anchor="w")
        self.cookie_label.pack(side="left", fill="x", expand=True)
        self.btn_login = ttk.Button(row4, text="浏览器扫码登录", command=self._start_login)
        self.btn_login.pack(side="left", padx=(6, 0))
        ttk.Button(row4, text="手动粘贴 Cookie", command=self._manual_cookie).pack(side="left", padx=(6, 0))

        # ---- 5. 操作 ----
        row5 = ttk.Frame(root)
        row5.pack(fill="x", padx=16, pady=(4, 2))
        self.btn_start = ttk.Button(row5, text="开始下载", style="Primary.TButton", command=self._on_start)
        self.btn_start.pack(side="left")
        self.btn_stop = ttk.Button(row5, text="停止", command=self._on_stop, state="disabled")
        self.btn_stop.pack(side="left", padx=(8, 0))
        ttk.Button(row5, text="打开保存目录", command=self._open_save_dir).pack(side="right")
        ttk.Button(row5, text="打开日志目录", command=self._open_log_dir).pack(side="right", padx=(0, 8))

        self.progress = ttk.Progressbar(root, mode="indeterminate")
        self.progress.pack(fill="x", padx=16, pady=(6, 4))

        # 先放页脚（side=bottom），保证窗口再小也能看到作者署名
        footer = ttk.Frame(root)
        footer.pack(side="bottom", fill="x", padx=16, pady=(0, 8))
        ttk.Label(
            footer,
            text=f"Author: {AUTHOR} · 抖音采集工具 2026 · {HOMEPAGE}",
            style="Bg.TLabel",
        ).pack(side="left")
        ttk.Label(
            footer,
            text="仅供学习与个人备份使用，转载/二次开发请保留 NOTICE 中的第三方许可声明",
            style="Bg.TLabel",
        ).pack(side="right")

        log_frame = ttk.Frame(root)
        log_frame.pack(fill="both", expand=True, padx=16, pady=(0, 6))
        self.log_text = ScrolledText(log_frame, height=12, font=("Consolas", 9), state="disabled",
                                     relief="solid", bd=1, wrap="word")
        self.log_text.pack(fill="both", expand=True)

    # ---------------- 事件轮询 ----------------
    def _poll(self):
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "log":
                    self._append_log(payload)
                elif kind == "parse_done":
                    self._on_parsed(payload)
                elif kind == "run_done":
                    self._on_run_done(payload)
                elif kind == "login_done":
                    self._on_login_done(payload)
        except queue.Empty:
            pass
        self.root.after(80, self._poll)

    # ---------------- 状态持久化 ----------------
    def _load_state(self):
        try:
            if STATE_PATH.exists():
                data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
                if data.get("save_dir"):
                    self.var_save.set(data["save_dir"])
                if data.get("quality") in QUALITY_VALUES:
                    self.var_quality.set(QUALITY_LABELS[QUALITY_VALUES.index(data["quality"])])
                self.var_threads.set(int(data.get("threads", 3)))
                self.var_pinned.set(bool(data.get("pinned", False)))
                self.var_cover.set(bool(data.get("cover", False)))
                self.var_music.set(bool(data.get("music", False)))
                self.var_json.set(bool(data.get("json", False)))
                self.var_user_mix.set(bool(data.get("user_mix", False)))
                self.var_increase.set(bool(data.get("increase", True)))
        except Exception:
            pass

    def _save_state(self):
        try:
            data = {
                "save_dir": self.var_save.get().strip(),
                "quality": QUALITY_VALUES[QUALITY_LABELS.index(self.var_quality.get())],
                "threads": int(self.var_threads.get()),
                "pinned": bool(self.var_pinned.get()),
                "cover": bool(self.var_cover.get()),
                "music": bool(self.var_music.get()),
                "json": bool(self.var_json.get()),
                "user_mix": bool(self.var_user_mix.get()),
                "increase": bool(self.var_increase.get()),
            }
            STATE_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    # ---------------- 日志 ----------------
    def _append_log(self, text: str):
        ts = time.strftime("%H:%M:%S")
        line = f"[{ts}] {text}\n"
        self.log_text.configure(state="normal")
        self.log_text.insert("end", line)
        self.log_text.see("end")
        self.log_text.configure(state="disabled")
        if self._log_file:
            try:
                with open(self._log_file, "a", encoding="utf-8") as fp:
                    fp.write(line)
            except OSError:
                pass

    def _log(self, text: str):
        self.q.put(("log", text))

    # ---------------- 链接解析 ----------------
    def _on_text_modified(self, _event=None):
        self._links_source_text = None
        self.link_text.edit_modified(False)

    def _clear_links(self):
        self.link_text.delete("1.0", "end")
        self._links = []
        self._links_source_text = None
        self.parse_label.configure(text="尚未识别链接。", fg="#6b7280")

    def _start_parse(self, pending_start: bool = False):
        text = self.link_text.get("1.0", "end").strip()
        if not text:
            self.parse_label.configure(text="请先把链接粘贴到上面的输入框。", fg="#b45309")
            self._pending_start = False
            return
        if self._parse_running:
            self._pending_start = pending_start
            return
        if pending_start:
            self._pending_start = True
        self._parse_running = True
        self.btn_parse.configure(state="disabled")
        self.parse_label.configure(text="正在识别链接（短链需要联网跟随跳转）…", fg="#6b7280")

        def worker():
            try:
                links = dl.parse_text(text, resolve_short=True)
            except Exception as exc:  # noqa: BLE001
                self._log(f"链接识别异常：{exc}")
                links = []
            self.q.put(("parse_done", links))

        threading.Thread(target=worker, daemon=True).start()

    def _on_parsed(self, links):
        self._parse_running = False
        self.btn_parse.configure(state="normal")
        self._links = links
        self._links_source_text = self.link_text.get("1.0", "end").strip()
        if not links:
            self.parse_label.configure(
                text="没有识别到抖音链接。支持：作者主页 /user/…、合集 /collection/…、单作品 /video/…、"
                     "图文 /note/…、v.douyin.com 短链、整段分享文案、19 位作品 ID。",
                fg="#c62828",
            )
            summary = "识别到 0 个链接"
        else:
            parts = []
            for link in links:
                note = f"（{link.note}）" if link.note else ""
                if link.kind == "short" and not link.note:
                    note = "（下载时自动跟随跳转解析）"
                elif link.kind not in dl.ENGINE_SUPPORTED and not note:
                    note = "（该类型暂默认不下载）"
                parts.append(f"● {link.label}{note}")
            self.parse_label.configure(text="\n".join(parts), fg="#1a7f37")
            summary = "识别到 %d 个链接：%s" % (len(links), "；".join(x.label for x in links))
        self._log(summary)
        if self._pending_start:
            self._pending_start = False
            self._on_start()

    # ---------------- 日期 ----------------
    def _toggle_dates(self):
        state = "normal" if self.var_chk_start.get() else "disabled"
        self.entry_start.configure(state=state)
        state = "normal" if self.var_chk_end.get() else "disabled"
        self.entry_end.configure(state=state)

    def _quick_date(self, days):
        if days is None:
            self.var_chk_start.set(False)
            self.var_chk_end.set(False)
        else:
            self.var_chk_start.set(True)
            self.var_chk_end.set(True)
            today = _dt.date.today()
            if days == -1:
                start = _dt.date(today.year, 1, 1)
            else:
                start = today - _dt.timedelta(days=days)
            self.var_start.set(start.strftime(DATE_FMT))
            self.var_end.set(today.strftime(DATE_FMT))
        self._toggle_dates()

    def _date_range(self):
        start = self.var_start.get().strip() if self.var_chk_start.get() else ""
        end = self.var_end.get().strip() if self.var_chk_end.get() else ""
        for value in (start, end):
            if value:
                _dt.datetime.strptime(value, DATE_FMT)
        return start, end

    # ---------------- 目录 ----------------
    def _browse_save_dir(self):
        d = filedialog.askdirectory(title="选择保存目录", initialdir=self.var_save.get() or str(APP_DIR))
        if d:
            self.var_save.set(d)

    def _open_save_dir(self):
        p = Path(self.var_save.get().strip() or DEFAULT_SAVE_DIR)
        p.mkdir(parents=True, exist_ok=True)
        os.startfile(str(p))

    def _open_log_dir(self):
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        os.startfile(str(LOG_DIR))

    # ---------------- Cookie ----------------
    def _read_cookies(self) -> dict:
        try:
            if COOKIE_PATH.exists():
                data = json.loads(COOKIE_PATH.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
        except Exception:
            pass
        return {}

    def _refresh_cookie_status(self):
        cookies = self._read_cookies()
        if cookies.get("sessionid"):
            self.cookie_label.configure(text=f"登录状态：已登录（已保存 {len(cookies)} 项 Cookie）", fg="#1a7f37")
        else:
            self.cookie_label.configure(text="登录状态：未登录（作者主页 / 合集列表需要先登录）", fg="#c62828")

    def _start_login(self):
        if self._login_running:
            self._log("登录窗口已经打开，请在弹出的浏览器里完成登录。")
            return
        if not PYTHON.exists():
            messagebox.showerror(APP_NAME, f"找不到运行环境：{PYTHON}\n请确认 runtime 目录完整。")
            return
        COOKIE_PATH.parent.mkdir(parents=True, exist_ok=True)
        cmd = [str(PYTHON), str(APP_DIR / "login_helper.py"), "--out", str(COOKIE_PATH)]
        self._log("正在打开浏览器登录窗口，请扫码登录抖音…")
        self._login_running = True
        self.btn_login.configure(state="disabled")

        def worker():
            code = self._run_process(cmd, {"DOUYIN_PURPOSE": "login"})
            self.q.put(("login_done", code))

        threading.Thread(target=worker, daemon=True).start()

    def _on_login_done(self, code):
        self._login_running = False
        self.btn_login.configure(state="normal")
        if code == 0 and self._read_cookies().get("sessionid"):
            self._log("登录成功，Cookie 已保存。")
        else:
            self._log(f"登录未完成（退出码 {code}）。可重试，或使用“手动粘贴 Cookie”。")
        self._refresh_cookie_status()

    def _manual_cookie(self):
        top = tk.Toplevel(self.root)
        top.title("手动粘贴 Cookie")
        top.geometry("760x360")
        top.configure(bg="#ffffff")
        tk.Label(top, text="把浏览器请求头里的 Cookie 整段粘贴进来（形如 a=b; c=d），也支持直接粘贴 JSON：",
                 bg="#ffffff", font=("Microsoft YaHei UI", 9), anchor="w", justify="left").pack(fill="x", padx=12, pady=(10, 4))
        text = tk.Text(top, font=("Consolas", 9), wrap="word")
        text.pack(fill="both", expand=True, padx=12, pady=4)

        def ok():
            raw = text.get("1.0", "end").strip()
            top.destroy()
            if not raw:
                return
            cookies = {}
            try:
                if raw.startswith("{"):
                    cookies = json.loads(raw)
                else:
                    raw = raw.replace("Cookie:", "").replace("cookie:", "").strip()
                    for part in raw.split(";"):
                        if "=" in part:
                            k, v = part.split("=", 1)
                            k, v = k.strip(), v.strip()
                            if k:
                                cookies[k] = v
            except Exception as exc:  # noqa: BLE001
                messagebox.showwarning(APP_NAME, f"Cookie 格式无法解析：{exc}")
                return
            cookies = {k: v for k, v in cookies.items() if isinstance(v, str) and v}
            if not cookies:
                messagebox.showwarning(APP_NAME, "没有解析到有效的 Cookie。")
                return
            COOKIE_PATH.parent.mkdir(parents=True, exist_ok=True)
            COOKIE_PATH.write_text(json.dumps(cookies, ensure_ascii=False, indent=2), encoding="utf-8")
            self._log(f"已保存 {len(cookies)} 项 Cookie。")
            self._refresh_cookie_status()

        btn_row = ttk.Frame(top)
        btn_row.pack(fill="x", padx=12, pady=(0, 10))
        ttk.Button(btn_row, text="保存", command=ok).pack(side="right")
        ttk.Button(btn_row, text="取消", command=top.destroy).pack(side="right", padx=(0, 8))

    # ---------------- 配置 ----------------
    def _build_config(self, links) -> dict:
        save_dir = Path(self.var_save.get().strip() or DEFAULT_SAVE_DIR)
        if not save_dir.is_absolute():
            save_dir = APP_DIR / save_dir
        save_dir.mkdir(parents=True, exist_ok=True)
        self._last_save_dir = save_dir
        data_dir = APP_DIR / "data"
        data_dir.mkdir(parents=True, exist_ok=True)

        start, end = self._date_range()
        modes = dl.engine_modes(links, include_user_mixes=bool(self.var_user_mix.get()))
        quality = QUALITY_VALUES[QUALITY_LABELS.index(self.var_quality.get())]
        inc = bool(self.var_increase.get())

        cfg = {
            "link": [dl.engine_link(x) for x in links if x.kind in dl.ENGINE_SUPPORTED],
            "path": str(save_dir) + os.sep,
            "video": True,
            "music": bool(self.var_music.get()),
            "cover": bool(self.var_cover.get()),
            "avatar": False,
            "json": bool(self.var_json.get()),
            "start_time": start,
            "end_time": end,
            "folderstyle": True,
            "filename_template": "{date}_{title}_{id}",
            "folder_template": "{date}_{title}_{id}",
            "author_dir": "nickname",
            "download_pinned": bool(self.var_pinned.get()),
            "mode": modes,
            "number": {
                "post": 0, "like": 0, "allmix": 0, "mix": 0, "music": 0, "collect": 0, "collectmix": 0,
            },
            "increase": {
                "post": inc, "like": inc, "allmix": inc, "mix": inc, "music": inc,
            },
            "redownload_missing_files": True,
            "thread": int(self.var_threads.get()),
            "retry_times": 2,
            "proxy": "",
            "database": True,
            "database_path": str(APP_DIR / "data" / "dy_downloader.db"),
            "video_quality": quality,
            "progress": {"quiet_logs": True},
            "browser_fallback": {
                "enabled": True, "headless": False, "max_scrolls": 240,
                "idle_rounds": 8, "wait_timeout_seconds": 600,
            },
            "comments": {"enabled": False},
            "live": {"max_duration_seconds": 0},
            "auto_cookie": True,
        }
        return cfg

    # ---------------- 开始 / 停止 ----------------
    def _on_start(self):
        if self._run_running:
            return
        text = self.link_text.get("1.0", "end").strip()
        if not text:
            messagebox.showinfo(APP_NAME, "请先粘贴抖音链接。")
            return
        if self._links_source_text != text:
            self._start_parse(pending_start=True)
            return

        links = [x for x in self._links if x.kind in dl.ENGINE_SUPPORTED]
        if not links:
            messagebox.showwarning(
                APP_NAME,
                "没有可下载的链接。请检查：\n"
                "· 作者主页：https://www.douyin.com/user/…\n"
                "· 合集：https://www.douyin.com/collection/…\n"
                "· 单作品：https://www.douyin.com/video/… 或分享短链",
            )
            return

        try:
            start, end = self._date_range()
        except ValueError:
            messagebox.showwarning(APP_NAME, "日期格式不对，请使用 YYYY-MM-DD，例如 2026-01-31。")
            return
        if start and end and start > end:
            messagebox.showwarning(APP_NAME, "起始日期晚于结束日期，请重新选择。")
            return

        if not PYTHON.exists():
            messagebox.showerror(APP_NAME, f"找不到运行环境：{PYTHON}\n请确认 runtime 目录完整。")
            return

        if not self._read_cookies().get("sessionid"):
            ret = messagebox.askyesno(
                APP_NAME,
                "还没有登录抖音。\n作者主页作品列表和合集列表通常需要登录 Cookie，否则会被抖音拦截（返回空列表 / 403）。\n\n"
                "建议先点“浏览器扫码登录”。要现在直接尝试下载吗？",
            )
            if not ret:
                return

        cfg = self._build_config(links)
        import yaml

        CONFIG_PATH.write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
        self._save_state()

        LOG_DIR.mkdir(parents=True, exist_ok=True)
        self._log_file = LOG_DIR / f"run-{time.strftime('%Y%m%d-%H%M%S')}.log"

        self._log("=" * 64)
        self._log(
            f"开始任务：{len(cfg['link'])} 个链接；模式 {cfg['mode']}；"
            f"日期 {cfg['start_time'] or '不限'} ~ {cfg['end_time'] or '不限'}；画质 {cfg['video_quality']}；"
            f"保存到 {cfg['path']}"
        )
        for u in cfg["link"]:
            self._log(f"  → {u}")

        cmd = [str(PYTHON), str(APP_DIR / "run_engine.py"), "-c", str(CONFIG_PATH)]
        self._run_running = True
        self.btn_start.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        self.btn_parse.configure(state="disabled")
        self.progress.start(12)

        def worker():
            code = self._run_process(cmd, {})
            self.q.put(("run_done", code))

        threading.Thread(target=worker, daemon=True).start()

    def _run_process(self, cmd, extra_env: dict) -> int:
        env = engine_env()
        env.update(extra_env or {})
        creationflags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
        try:
            proc = subprocess.Popen(
                cmd,
                cwd=str(APP_DIR),
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=creationflags,
            )
        except Exception as exc:  # noqa: BLE001
            self._log(f"[启动失败] {exc}")
            return -1
        self._run_proc = proc
        try:
            assert proc.stdout is not None
            for line in iter(proc.stdout.readline, ""):
                self._log(line.rstrip("\r\n"))
            code = proc.wait()
        except Exception as exc:  # noqa: BLE001
            self._log(f"[进程异常] {exc}")
            code = -1
        finally:
            if self._run_proc is proc:
                self._run_proc = None
        return code

    def _on_stop(self):
        proc = self._run_proc
        if proc and proc.poll() is None:
            self._log("正在停止任务…")
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    creationflags=0x08000000,
                )
            else:
                proc.terminate()

    def _on_run_done(self, code: int):
        self._run_running = False
        self.progress.stop()
        self.btn_start.configure(state="normal")
        self.btn_stop.configure(state="disabled")
        self.btn_parse.configure(state="normal")
        if code == 0:
            self._log("任务完成。文件保存在：" + str(self._last_save_dir))
        else:
            self._log(f"任务结束（退出码 {code}）。若提示登录 / 风控，请重新扫码登录后重试。")
        self._refresh_cookie_status()

    def _on_close(self):
        proc = self._run_proc
        if proc and proc.poll() is None:
            if not messagebox.askyesno(APP_NAME, "任务仍在运行，确定停止并退出吗？"):
                return
            self._on_stop()
        self._save_state()
        self.root.destroy()


def _resource_path(name: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", APP_DIR))
    return base / name


def main():
    root = tk.Tk()
    try:
        ico = _resource_path("dsh419.ico")
        if ico.exists():
            root.iconbitmap(default=str(ico))
    except Exception:
        pass
    MainWindow(root)
    root.mainloop()


if __name__ == "__main__":
    main()
