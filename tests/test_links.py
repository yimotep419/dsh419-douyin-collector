# -*- coding: utf-8 -*-
"""douyin_links 自测（不联网）。运行：python test_links.py

Author: DSH419 · https://github.com/yimotep419
"""
import sys
import os

# Windows CI（英文系统 cp1252 控制台）也需要正常输出中文
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

_HERE = os.path.dirname(os.path.abspath(__file__))
for _cand in (_HERE, os.path.join(_HERE, "src"), os.path.join(_HERE, "..", "src")):
    if os.path.exists(os.path.join(_cand, "douyin_links.py")):
        sys.path.insert(0, _cand)
        break
import douyin_links as dl

CASES = [
    # (输入, 期望类型, 期望ID, 期望归一化链接)
    ("https://www.douyin.com/user/MS4wLjABAAAAO2FoVynCDyieQdsjLc3DO5n7HhPaYpH55WRDOAq7Cls?from_tab_name=main",
     "user", "MS4wLjABAAAAO2FoVynCDyieQdsjLc3DO5n7HhPaYpH55WRDOAq7Cls",
     "https://www.douyin.com/user/MS4wLjABAAAAO2FoVynCDyieQdsjLc3DO5n7HhPaYpH55WRDOAq7Cls"),
    ("https://www.douyin.com/collection/7234567890123456789?from=share",
     "collection", "7234567890123456789", "https://www.douyin.com/collection/7234567890123456789"),
    ("https://www.douyin.com/mix/7234567890123456789",
     "collection", "7234567890123456789", "https://www.douyin.com/collection/7234567890123456789"),
    ("https://www.iesdouyin.com/share/mix/detail/7234567890123456789?x=1",
     "collection", "7234567890123456789", "https://www.douyin.com/collection/7234567890123456789"),
    ("https://www.douyin.com/user/MS4wLjABAAAAxx?modal_id=7301234567890123456",
     "video", "7301234567890123456", "https://www.douyin.com/video/7301234567890123456"),
    ("https://www.douyin.com/discover?modal_id=7301234567890123456",
     "video", "7301234567890123456", "https://www.douyin.com/video/7301234567890123456"),
    ("https://www.douyin.com/video/7301234567890123456",
     "video", "7301234567890123456", "https://www.douyin.com/video/7301234567890123456"),
    ("https://www.iesdouyin.com/share/video/7301234567890123456/",
     "video", "7301234567890123456", "https://www.douyin.com/video/7301234567890123456"),
    ("https://www.douyin.com/note/7301234567890123456",
     "note", "7301234567890123456", "https://www.douyin.com/note/7301234567890123456"),
    ("https://www.douyin.com/music/7000000000000000001",
     "music", "7000000000000000001", "https://www.douyin.com/music/7000000000000000001"),
    ("https://v.douyin.com/iRNBho6u/", "short", "", ""),
    ("https://www.iesdouyin.com/share/user/109030000?sec_uid=MS4wLjABAAAAQQ",
     "user", "MS4wLjABAAAAQQ", "https://www.douyin.com/user/MS4wLjABAAAAQQ"),
    ("7301234567890123456", "video", "7301234567890123456", "https://www.douyin.com/video/7301234567890123456"),
    ("https://www.douyin.com/user/MS4wLjABAAAAO2FoVynCDyieQdsjLc3DO5n7HhPaYpH55WRDOAq7Cls?showTab=collection",
     "user", "MS4wLjABAAAAO2FoVynCDyieQdsjLc3DO5n7HhPaYpH55WRDOAq7Cls",
     "https://www.douyin.com/user/MS4wLjABAAAAO2FoVynCDyieQdsjLc3DO5n7HhPaYpH55WRDOAq7Cls"),
    ("https://www.douyin.com/collection/7234567890123456789",
     "collection", "7234567890123456789", "https://www.douyin.com/collection/7234567890123456789"),
]

fails = 0
for text, kind, item_id, normalized in CASES:
    link = dl.classify_url(text)
    ok = link.kind == kind and link.item_id == item_id and link.normalized == normalized
    if not ok:
        fails += 1
        print("FAIL:", text)
        print("   got:", link.kind, link.item_id, link.normalized, link.note)
        print("   exp:", kind, item_id, normalized)
    else:
        print("ok  :", kind, item_id or text[:60])

# 分享文案夹杂 URL
share_text = "7.94 复制打开抖音，看看【某作者的作品】这个视频真有意思 https://v.douyin.com/iRNBho6u/ 复制此链接，打开Dou音搜索"
links = dl.parse_text(share_text)
assert len(links) == 1 and links[0].kind == "short", links
print("ok  : share text ->", links[0].kind, links[0].url)

# 多个链接混合 + 去重
mixed = """
https://www.douyin.com/user/MS4wLjABAAAAO2FoVynCDyieQdsjLc3DO5n7HhPaYpH55WRDOAq7Cls
https://www.douyin.com/collection/7234567890123456789
https://www.douyin.com/collection/7234567890123456789
https://www.douyin.com/video/7301234567890123456
"""
links = dl.parse_text(mixed)
kinds = [x.kind for x in links]
assert kinds == ["user", "collection", "video"], kinds
print("ok  : mixed ->", kinds)

# 短链解析（注入假 resolver）
resolved = dl.parse_text(
    "https://v.douyin.com/abc12345/",
    resolve_short=True,
    resolver=lambda u: "https://www.douyin.com/collection/7234567890123456789?previous_page=app_code_link",
)
assert resolved[0].kind == "collection" and resolved[0].item_id == "7234567890123456789", resolved
print("ok  : short resolve ->", resolved[0].label)

# 短链还原失败
bad = dl.parse_text("https://v.douyin.com/abc12345/", resolve_short=True, resolver=lambda u: "")
assert bad[0].kind == "short" and "解析失败" in bad[0].note
print("ok  : short fail note")

modes = dl.engine_modes(dl.parse_text(mixed))
assert modes == ["post"], modes
assert dl.engine_modes(dl.parse_text(mixed), include_user_mixes=True) == ["post", "mix"]
assert dl.engine_modes(dl.parse_text("https://www.douyin.com/collection/7234567890123456789")) == ["post"]
print("ok  : engine_modes ->", modes)

print("\nRESULT:", "ALL PASS" if fails == 0 else f"{fails} FAILED")
sys.exit(1 if fails else 0)
