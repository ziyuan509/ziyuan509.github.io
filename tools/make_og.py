#!/usr/bin/env python3
"""
生成社交分享图（og:image）和 iOS 主屏图标。

    python tools/make_og.py

产出：
    assets/img/og.png                1200×630，分享到微信/Slack/Twitter 时的预览图
    assets/img/apple-touch-icon.png  180×180，iOS 添加到主屏时的图标

配色和字体都跟站点一致，直角、无圆角。改了 data/site.toml 里的姓名或身份之后重跑即可。
想用自己设计的图，直接覆盖 assets/img/og.png，别跑这个脚本就行。

TTF 从 Google Fonts 取（用裸 UA 才会返回 ttf，woff2 Pillow 读不了），
缓存在 tools/.fontcache/，已在 .gitignore 里，不会进仓库。
"""

from __future__ import annotations

import sys
import tomllib
import urllib.request
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    print("! 需要 Pillow：pip install pillow", file=sys.stderr)
    sys.exit(1)

for _s in (sys.stdout, sys.stderr):          # Windows 重定向时避免 GBK 编码错误
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
CACHE = Path(__file__).resolve().parent / ".fontcache"
IMG_DIR = ROOT / "assets" / "img"

# 跟 main.css 的 token 保持一致
BG   = (255, 255, 255)
INK  = (17, 17, 17)
DIM  = (89, 89, 89)
ACCENT = (106, 61, 168)

UA_TTF = "Mozilla/5.0"   # 裸 UA → Google 返回 ttf


def ttf(family: str, weight: int) -> Path:
    """取一个字重的 TTF，带本地缓存。"""
    CACHE.mkdir(exist_ok=True)
    dest = CACHE / f"{family.lower().replace(' ', '-')}-{weight}.ttf"
    if dest.exists():
        return dest

    css_url = (f"https://fonts.googleapis.com/css2?"
               f"family={family.replace(' ', '+')}:wght@{weight}")
    req = urllib.request.Request(css_url, headers={"User-Agent": UA_TTF})
    css = urllib.request.urlopen(req, timeout=30).read().decode()

    import re
    m = re.search(r"url\((https://[^)]+\.ttf)\)", css)
    if not m:
        raise RuntimeError(f"没拿到 {family} {weight} 的 ttf")
    dest.write_bytes(urllib.request.urlopen(
        urllib.request.Request(m.group(1), headers={"User-Agent": UA_TTF}), timeout=30).read())
    print(f"  cached {dest.name}")
    return dest


def main() -> int:
    with (ROOT / "data" / "site.toml").open("rb") as f:
        site = tomllib.load(f)["site"]

    name = site["name"]
    role = site.get("role", "")
    aff = site.get("affiliation", "")
    url = (site.get("url") or "").replace("https://", "").replace("http://", "").rstrip("/")

    IMG_DIR.mkdir(parents=True, exist_ok=True)

    try:
        bold, regular = str(ttf("B612", 700)), str(ttf("B612", 400))
    except Exception as exc:
        print(f"! 字体获取失败：{exc}", file=sys.stderr)
        return 1

    # ---- og.png：和站点同一个版式，上姓名、下两行身份，网址画成链接 ----
    W, H, PAD = 1200, 630, 90
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)

    f_name, f_text = ImageFont.truetype(bold, 84), ImageFont.truetype(regular, 34)
    d.text((PAD - 5, 150), name, font=f_name, fill=INK)
    y = 290
    for line in (role, aff):
        if line:
            d.text((PAD, y), line, font=f_text, fill=DIM)
            y += 52
    if url:
        d.rectangle([PAD, H - 170, W - PAD, H - 168], fill=INK)
        d.text((PAD, H - 142), url, font=f_text, fill=ACCENT)
        d.rectangle([PAD, H - 96, PAD + d.textlength(url, font=f_text), H - 94], fill=ACCENT)

    im.save(IMG_DIR / "og.png", optimize=True)
    print(f"✓ assets/img/og.png  {W}×{H}  "
          f"{(IMG_DIR / 'og.png').stat().st_size / 1024:.1f} KB")

    # ---- apple-touch-icon.png：强调色底白字首字母，和 favicon 一致 ----------
    S = 180
    initials = "".join(w[0] for w in name.split()[:2]).upper() or "?"
    icon = Image.new("RGB", (S, S), ACCENT)
    ImageDraw.Draw(icon).text((S / 2, S / 2), initials, font=ImageFont.truetype(bold, 76),
                              fill=BG, anchor="mm")
    icon.save(IMG_DIR / "apple-touch-icon.png", optimize=True)
    print(f"✓ assets/img/apple-touch-icon.png  {S}×{S}  "
          f"{(IMG_DIR / 'apple-touch-icon.png').stat().st_size / 1024:.1f} KB")

    return 0


if __name__ == "__main__":
    sys.exit(main())
