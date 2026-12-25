# -*- coding: utf-8 -*-
"""抖音链接解析（2026 版）— DSH419 抖音采集工具

Author: DSH419 · https://github.com/yimotep419

兼容旧版工具能识别的链接，并补齐现在常见的链接形态：

* 作者主页        https://www.douyin.com/user/{sec_uid}
* 合集（新版）    https://www.douyin.com/collection/{mix_id}
* 合集（旧版）    https://www.douyin.com/mix/{mix_id}
                  https://www.iesdouyin.com/share/mix/detail/{mix_id}
* 单作品          https://www.douyin.com/video/{aweme_id}
* 图文/图集       https://www.douyin.com/note/{aweme_id}
* 任意页面弹窗    ...?modal_id={aweme_id}（发现页/搜索页/主页均可）
* 音乐            https://www.douyin.com/music/{music_id}
* 短链            https://v.douyin.com/{code}/、v.iesdouyin.com
* 旧版分享页      https://www.iesdouyin.com/share/{user|video|music|challenge|mix/detail}/...
* 裸 19 位作品 ID、裸短链码
* 整段分享文案里夹带的链接

本模块只做“识别 + 归一化”，不发起业务请求（解析短链时除外）。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, List, Optional
from urllib.parse import parse_qs, unquote, urlparse

SHORT_HOSTS = {"v.douyin.com", "v.iesdouyin.com"}
DOUYIN_SUFFIXES = ("douyin.com", "iesdouyin.com")

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36"
)

# 分享文案里 URL 后面常直接跟中文或中文标点，遇到就截断
_URL_CHARS = r"[^\s\u4e00-\u9fff，。；！？、：”“‘’（）【】《》<>\"']+"
_RE_HTTP = re.compile(r"https?://" + _URL_CHARS, re.I)
_RE_BARE_HOST = re.compile(
    r"(?<![\w./-])(?:www\.|v\.|live\.)?(?:ies)?douyin\.com/" + _URL_CHARS, re.I
)
_RE_SHORT_CODE = re.compile(r"^[A-Za-z0-9_-]{6,16}$")
_RE_DIGITS_19 = re.compile(r"^\d{19}$")
_RE_DIGITS = re.compile(r"^\d{5,}$")

KIND_LABELS = {
    "user": "作者主页",
    "collection": "合集",
    "video": "单个视频",
    "note": "图文/图集",
    "music": "音乐",
    "challenge": "话题挑战",
    "short": "分享短链",
    "live": "直播",
    "unknown": "未识别",
}

# 引擎（douyin-dl）支持直接下载的类型
ENGINE_SUPPORTED = {"user", "collection", "video", "note", "music", "live"}


@dataclass
class ParsedLink:
    kind: str
    item_id: str = ""
    url: str = ""
    normalized: str = ""
    tab: str = ""
    raw: str = ""
    note: str = ""
    extra: dict = field(default_factory=dict)

    @property
    def label(self) -> str:
        label = KIND_LABELS.get(self.kind, self.kind)
        if self.kind == "short":
            return f"分享短链（{self.raw}）"
        if self.item_id:
            return f"{label}（{self.item_id}）"
        return label

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "item_id": self.item_id,
            "url": self.url,
            "normalized": self.normalized,
            "tab": self.tab,
            "raw": self.raw,
            "note": self.note,
        }


def _strip_trailing(url: str) -> str:
    return url.rstrip(".,;:!?)]}>\"'")


def _ensure_scheme(url: str) -> str:
    url = url.strip()
    if url.lower().startswith(("http://", "https://")):
        return url
    return "https://" + url.lstrip("/")


def extract_candidates(text: str) -> List[str]:
    """从一段文本中提取所有可能的抖音链接 / 裸 ID / 裸短链码。"""
    if not text:
        return []
    found: List[str] = []

    def add(value: str) -> None:
        value = _strip_trailing(value.strip())
        if value and value not in found:
            found.append(value)

    for m in _RE_HTTP.finditer(text):
        add(m.group(0))
    for m in _RE_BARE_HOST.finditer(text):
        value = m.group(0)
        if not value.lower().startswith(("http://", "https://")):
            add(_ensure_scheme(value))

    for line in text.splitlines():
        token = line.strip()
        if not token:
            continue
        # 裸 19 位作品 ID
        if _RE_DIGITS_19.fullmatch(token):
            add(token)
        # 裸短链码（旧版工具支持一行一个）
        elif _RE_SHORT_CODE.fullmatch(token) and not token.isdigit():
            add(token)
    return found


def _segments(path: str) -> List[str]:
    return [unquote(s) for s in path.split("/") if s]


def classify_url(url: str) -> ParsedLink:
    """把单条链接归类并取出 ID。不会发网络请求。"""
    original = (url or "").strip()
    if not original:
        return ParsedLink(kind="unknown", raw=original)

    # 裸 19 位作品 ID
    if _RE_DIGITS_19.fullmatch(original):
        return ParsedLink(
            kind="video",
            item_id=original,
            url=original,
            normalized=f"https://www.douyin.com/video/{original}",
            raw=original,
        )
    # 裸短链码
    if "/" not in original and "." not in original and _RE_SHORT_CODE.fullmatch(original):
        short_url = f"https://v.douyin.com/{original}/"
        return ParsedLink(kind="short", url=short_url, raw=original)

    full = _ensure_scheme(original)
    try:
        p = urlparse(full)
    except ValueError:
        return ParsedLink(kind="unknown", raw=original, url=full)
    host = (p.hostname or "").lower()
    if not host:
        return ParsedLink(kind="unknown", raw=original, url=full)

    if host in SHORT_HOSTS:
        return ParsedLink(kind="short", url=full, raw=original)
    if not any(host == s or host.endswith("." + s) for s in DOUYIN_SUFFIXES):
        return ParsedLink(kind="unknown", raw=original, url=full)

    qs = parse_qs(p.query)

    def q(key: str) -> str:
        vals = qs.get(key) or []
        return (vals[0] or "").strip() if vals else ""

    # 任何页面带 modal_id 都是在弹窗里看单个作品，优先级最高
    modal_id = q("modal_id")
    if modal_id and _RE_DIGITS.match(modal_id):
        return ParsedLink(
            kind="video",
            item_id=modal_id,
            url=full,
            normalized=f"https://www.douyin.com/video/{modal_id}",
            raw=original,
            note="按 modal_id 识别为单作品",
        )

    segs = _segments(p.path)
    # 去掉 web 端和分享页共有的前缀
    if segs and segs[0] == "share":
        segs = segs[1:]

    if not segs:
        return ParsedLink(kind="unknown", raw=original, url=full, note="缺少路径")

    head = segs[0].lower()

    # 直播（只做识别，GUI 默认不处理）
    if host == "live.douyin.com" or head == "live" or (len(segs) > 1 and segs[1] == "live"):
        rid = next((s for s in reversed(segs) if _RE_DIGITS.fullmatch(s)), "")
        return ParsedLink(kind="live", item_id=rid, url=full, raw=original,
                          normalized=f"https://live.douyin.com/{rid}" if rid else full)

    if head == "user":
        # /share/user/{uid}?sec_uid=xxx 或 /user/{sec_uid}
        query_sec = q("sec_uid")
        if query_sec:
            sec_uid = query_sec
        elif len(segs) > 1 and segs[1].lower() not in ("self",):
            sec_uid = segs[1]
            if sec_uid.isdigit() and len(segs) > 2:
                sec_uid = segs[2]
        else:
            sec_uid = q("sec_uid")
        if not sec_uid:
            return ParsedLink(kind="unknown", raw=original, url=full, note="作者链接缺少 sec_uid")
        tab = q("showTab") or q("tab") or q("from_tab_name")
        return ParsedLink(
            kind="user",
            item_id=sec_uid,
            url=full,
            normalized=f"https://www.douyin.com/user/{sec_uid}",
            tab=tab,
            raw=original,
            note="主页-合集标签页" if tab.lower() == "collection" else "",
        )

    if head in ("collection", "mix"):
        # /collection/{id}、/mix/{id}、/share/mix/detail/{id}
        rest = segs[1:]
        if rest and rest[0].lower() == "detail":
            rest = rest[1:]
        mix_id = next((s for s in rest if _RE_DIGITS.fullmatch(s)), "")
        if not mix_id:
            return ParsedLink(kind="unknown", raw=original, url=full, note="合集链接缺少 mix_id")
        return ParsedLink(
            kind="collection",
            item_id=mix_id,
            url=full,
            normalized=f"https://www.douyin.com/collection/{mix_id}",
            raw=original,
        )

    if head == "video":
        aid = next((s for s in segs[1:] if _RE_DIGITS.fullmatch(s)), "")
        if not aid:
            return ParsedLink(kind="unknown", raw=original, url=full, note="视频链接缺少 aweme_id")
        return ParsedLink(
            kind="video",
            item_id=aid,
            url=full,
            normalized=f"https://www.douyin.com/video/{aid}",
            raw=original,
        )

    if head in ("note", "gallery", "slides"):
        nid = next((s for s in segs[1:] if _RE_DIGITS.fullmatch(s)), "")
        if not nid:
            return ParsedLink(kind="unknown", raw=original, url=full, note="图文链接缺少 note_id")
        return ParsedLink(
            kind="note",
            item_id=nid,
            url=full,
            normalized=f"https://www.douyin.com/note/{nid}",
            raw=original,
        )

    if head == "music":
        mid = next((s for s in segs[1:] if _RE_DIGITS.fullmatch(s)), "")
        return ParsedLink(
            kind="music" if mid else "unknown",
            item_id=mid,
            url=full,
            normalized=f"https://www.douyin.com/music/{mid}" if mid else "",
            raw=original,
        )

    if head in ("challenge", "hashtag"):
        hid = next((s for s in segs[1:] if _RE_DIGITS.fullmatch(s)), "") or (
            segs[1] if len(segs) > 1 else ""
        )
        return ParsedLink(
            kind="challenge",
            item_id=hid,
            url=full,
            raw=original,
            note="话题页暂不由下载引擎支持",
        )

    return ParsedLink(kind="unknown", raw=original, url=full, note=f"未支持的路径 /{segs[0]}")


def resolve_short_url(short_url: str, timeout: float = 12.0) -> str:
    """跟随 302 得到短链最终地址；失败返回空串。仅用标准库。"""
    from urllib.error import HTTPError, URLError
    from urllib.request import Request, urlopen

    short_url = _ensure_scheme(short_url)
    req = Request(
        short_url,
        headers={
            "User-Agent": DEFAULT_UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
        },
    )
    try:
        with urlopen(req, timeout=timeout) as resp:
            final = resp.geturl()
            if final:
                return final
    except HTTPError as exc:
        # 部分短链用 HEAD/GET 返回 4xx，但 Location 里已有目标
        loc = exc.headers.get("Location") if exc.headers else None
        if loc:
            return loc
    except (URLError, TimeoutError, OSError):
        pass
    return ""


def parse_text(
    text: str,
    *,
    resolve_short: bool = False,
    resolver: Optional[Callable[[str], str]] = None,
) -> List[ParsedLink]:
    """解析整段文本，返回去重后的 ParsedLink 列表。"""
    resolver = resolver or resolve_short_url
    results: List[ParsedLink] = []
    seen = set()
    for cand in extract_candidates(text):
        link = classify_url(cand)
        if link.kind == "short":
            if resolve_short:
                final = resolver(link.url or link.raw)
                if final:
                    link = classify_url(final)
                    link.raw = cand
                else:
                    link.note = "短链解析失败（网络错误或链接已失效）"
        key = (link.kind, link.item_id or link.url or link.raw)
        if key in seen:
            continue
        seen.add(key)
        results.append(link)
    return results


def engine_link(link: ParsedLink) -> str:
    """转换为下载引擎认识的规范链接。"""
    return link.normalized or link.url


def engine_modes(links: List[ParsedLink], include_user_mixes: bool = False) -> List[str]:
    """计算引擎配置里的 mode 列表。

    注意：mode 只作用于“作者主页”下载器；合集直链由 MixDownloader 处理，不看 mode。
    所以这里只根据 user 链接决定，避免“主页 + 合集”混合输入时把主页也当成合集模式。
    """
    has_user = any(link.kind == "user" for link in links)
    if not has_user:
        return ["post"]
    modes = ["post"]
    if include_user_mixes:
        modes.append("mix")
    return modes


__all__ = [
    "ParsedLink",
    "extract_candidates",
    "classify_url",
    "resolve_short_url",
    "parse_text",
    "engine_link",
    "engine_modes",
    "KIND_LABELS",
    "ENGINE_SUPPORTED",
]
