#!/usr/bin/env python3
"""
Per-Website 静态站生成器
========================

零第三方依赖：数据用 TOML（Python 3.11+ 自带 tomllib），模板就是下面这些
Python 函数。检测到 `markdown` 包会用它渲染文章，没有就走内置的精简解析器。

    python build.py            生成到 docs/
    python build.py --serve    生成后起一个本地服务器

输出目录 docs/ 可以直接作为 GitHub Pages 的源（Settings → Pages →
Deploy from a branch → main / docs）。
"""

from __future__ import annotations

import hashlib
import html
import re
import shutil
import sys
import tomllib
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

# Windows 上 stdout 被重定向时，Python 默认走系统 ANSI 代码页（中文环境是 GBK），
# 输出里的 ✓ 会直接抛 UnicodeEncodeError。CI 和日志重定向都会踩到，这里强制 UTF-8。
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
CONTENT = ROOT / "content"
ASSETS = ROOT / "assets"
OUT = ROOT / "docs"

# 导航栏全量定义。想换成中文标签，改这里的第一个元素即可。
NAV = [
    ("Home", "index.html"),
    ("Publications", "publications.html"),
    ("Projects", "projects.html"),
    ("CV", "cv.html"),
    ("Notes", "notes.html"),
    ("Play notes", "games.html"),
]

# 实际渲染用的导航。main() 会把没有内容的栏目（notes / games）剔掉——
# 空页面挂在导航里只会让人白点一次。往 content/posts/ 或 games.toml
# 加了内容之后，页面和导航项会自动回来，不用改代码。
NAV_ACTIVE: list[tuple[str, str]] = list(NAV)

BASE = ""  # 由 site.toml 的 base_url 覆盖

# CSS/JS 的内容指纹。浏览器会按 GitHub Pages 给的 max-age=600 缓存这些文件，
# 改了样式之后回访的人可能十分钟内还看到旧版。带上内容哈希后，
# 文件一变 URL 就变，缓存立即失效。
ASSET_V: dict[str, str] = {}


def stamp(rel: str) -> str:
    """给站内静态资源加上内容哈希查询串。"""
    path = ROOT / rel.lstrip("/")
    if not path.exists():
        return u(rel)
    key = ASSET_V.get(rel)
    if key is None:
        key = hashlib.sha1(path.read_bytes()).hexdigest()[:8]
        ASSET_V[rel] = key
    return f"{u(rel)}?v={key}"


# ── 工具 ──────────────────────────────────────────────────────────────────

def load(name: str) -> dict:
    path = DATA / name
    if not path.exists():
        return {}
    with path.open("rb") as f:
        return tomllib.load(f)


def e(s) -> str:
    """转义。用于确定不含 HTML 的字段。"""
    return html.escape(str(s), quote=True)


def u(path: str) -> str:
    """站内绝对路径，自动加上 base_url 前缀。"""
    if re.match(r"^(https?:|mailto:|#|//)", path):
        return path
    return (BASE + "/" + path.lstrip("/")) if BASE else "/" + path.lstrip("/")


def has_asset(rel: str) -> bool:
    return bool(rel) and (ROOT / rel.lstrip("/")).exists()


def slugify(s: str) -> str:
    s = re.sub(r"[^\w一-鿿\- ]+", "", s).strip().lower()
    return re.sub(r"[\s_]+", "-", s) or "item"


MONTHS = ["January", "February", "March", "April", "May", "June",
          "July", "August", "September", "October", "November", "December"]

SOCIAL_LABEL = {
    "email": "Email", "scholar": "Google Scholar", "github": "GitHub", "orcid": "ORCID",
    "arxiv": "arXiv", "dblp": "DBLP", "twitter": "X", "bluesky": "Bluesky",
    "mastodon": "Mastodon", "linkedin": "LinkedIn", "youtube": "YouTube",
    "itch": "itch.io", "instagram": "Instagram", "rss": "RSS",
}

# projects.toml 里 links 的键 → 页面上的链接文字。没列出来的直接用键名。
LINK_LABEL = {"video": "Video (YouTube)", "code": "Source code (GitHub)", "play": "Play it on itch.io"}

KIND_LABEL = {"installation": "Installation", "device": "Device", "game": "Game",
              "visualisation": "Visualisation", "tool": "Tool", "research": "Research",
              "other": "Project"}


# ── Markdown ──────────────────────────────────────────────────────────────

def md_to_html(text: str) -> str:
    try:
        import markdown as _md  # 可选依赖，装了就用
        return _md.markdown(text, extensions=["extra", "sane_lists"])
    except ImportError:
        return _mini_md(text)


def _inline(s: str) -> str:
    holds: list[str] = []

    def hold(m):
        holds.append(m.group(1))
        return "\x00%d\x00" % (len(holds) - 1)

    s = re.sub(r"`([^`]+)`", hold, s)
    s = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)\)", r'<img src="\2" alt="\1">', s)
    s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", r'<a href="\2">\1</a>', s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![\w*])\*([^*\n]+)\*(?![\w*])", r"<em>\1</em>", s)
    s = re.sub(r"\x00(\d+)\x00",
               lambda m: "<code>" + html.escape(holds[int(m.group(1))]) + "</code>", s)
    return s


def _mini_md(text: str) -> str:
    out: list[str] = []
    para: list[str] = []
    state = {"list": None}
    lines = text.replace("\r\n", "\n").split("\n")

    def flush():
        if para:
            out.append("<p>" + _inline(" ".join(para).strip()) + "</p>")
            para.clear()

    def close_list():
        if state["list"]:
            out.append("</%s>" % state["list"])
            state["list"] = None

    i = 0
    while i < len(lines):
        st = lines[i].strip()

        if st.startswith("```"):
            flush(); close_list()
            i += 1
            buf = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                buf.append(lines[i]); i += 1
            i += 1
            out.append("<pre><code>" + html.escape("\n".join(buf)) + "</code></pre>")
            continue

        if not st:
            flush(); close_list(); i += 1; continue

        m = re.match(r"^(#{1,4})\s+(.*)$", st)
        if m:
            flush(); close_list()
            lvl = len(m.group(1))
            out.append("<h%d>%s</h%d>" % (lvl, _inline(m.group(2)), lvl))
            i += 1; continue

        if re.match(r"^(-{3,}|\*{3,}|_{3,})$", st):
            flush(); close_list(); out.append("<hr>"); i += 1; continue

        if st.startswith(">"):
            flush(); close_list()
            buf = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                buf.append(lines[i].strip().lstrip(">").strip()); i += 1
            out.append("<blockquote><p>" + _inline(" ".join(buf)) + "</p></blockquote>")
            continue

        m = re.match(r"^[-*+]\s+(.*)$", st)
        if m:
            flush()
            if state["list"] != "ul":
                close_list(); out.append("<ul>"); state["list"] = "ul"
            out.append("<li>" + _inline(m.group(1)) + "</li>")
            i += 1; continue

        m = re.match(r"^\d+[.)]\s+(.*)$", st)
        if m:
            flush()
            if state["list"] != "ol":
                close_list(); out.append("<ol>"); state["list"] = "ol"
            out.append("<li>" + _inline(m.group(1)) + "</li>")
            i += 1; continue

        para.append(st)
        i += 1

    flush(); close_list()
    return "\n".join(out)


# ── 页面外壳 ──────────────────────────────────────────────────────────────

# 防止深色模式下的白屏闪烁：在 CSS 之前同步执行
ANTI_FLASH = (
    "<script>try{var t=localStorage.getItem('pw-theme');"
    "if(t==='light'||t==='dark')document.documentElement.setAttribute('data-theme',t)}catch(e){}</script>"
)


def shell(site: dict, *, title: str, active: str, body: str,
          desc: str = "", path: str | None = None, script: str = "") -> str:
    home = active == "index.html"
    full_title = title if title == site["name"] else f"{title} - {site['name']}"
    description = desc or site.get("description", "")
    links = []
    for label, href in NAV_ACTIVE:
        cur = ' aria-current="page"' if href == active else ""
        links.append(f'<a href="{u(href)}"{cur}>{e(label)}</a>')

    # canonical / og:url / og:image 都需要绝对地址，site.url 没填就整体省略
    site_url = (site.get("url") or "").rstrip("/")
    head_extra = []
    if site_url:
        page = path if path is not None else active
        loc = f"{site_url}/{page}"
        if loc.endswith("/index.html"):
            loc = loc[: -len("index.html")]
        head_extra.append(f'<link rel="canonical" href="{e(loc)}">')
        head_extra.append(f'<meta property="og:url" content="{e(loc)}">')
        if has_asset("assets/img/og.png"):
            og = f"{site_url}/{stamp('assets/img/og.png').lstrip('/')}"
            head_extra.append(f'<meta property="og:image" content="{e(og)}">')
            head_extra.append('<meta name="twitter:card" content="summary_large_image">')
            head_extra.append(f'<meta name="twitter:image" content="{e(og)}">')

    icons = [f'<link rel="icon" href="{u("favicon.svg")}" type="image/svg+xml">']
    if has_asset("assets/img/apple-touch-icon.png"):
        icons.append(f'<link rel="apple-touch-icon" href="{u("assets/img/apple-touch-icon.png")}">')

    # 首页的姓名就是 h1；其他页面 h1 是页面标题，姓名只是回首页的链接
    name = e(site["name"])
    brand = (f'<h1 class="top__name">{name}</h1>' if home
             else f'<p class="top__name"><a href="{u("index.html")}">{name}</a></p>')
    today = date.today()
    foot = [name]
    if site.get("email"):
        foot.append(f'<a href="mailto:{e(site["email"])}">{e(site["email"])}</a>')
    if site.get("footer_note"):
        foot.append(e(site["footer_note"]))

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(full_title)}</title>
<meta name="description" content="{e(description)}">
<meta name="author" content="{name}">
<meta property="og:title" content="{e(full_title)}">
<meta property="og:description" content="{e(description)}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{name}">
{chr(10).join(head_extra)}
{chr(10).join(icons)}
{ANTI_FLASH}
<link rel="stylesheet" href="{stamp('assets/css/fonts.css')}">
<link rel="stylesheet" href="{stamp('assets/css/main.css')}">
</head>
<body>
<a class="skip" href="#main">Skip to content</a>

<header class="top">
  {brand}
  <nav aria-label="Site">{''.join(links)}</nav>
</header>

<main id="main">
{body}
</main>

<footer class="foot">
  <span>{", ".join(foot)}. Last updated {today.day} {MONTHS[today.month - 1]} {today.year}.</span>
  <button class="theme" type="button" hidden>Colours: auto</button>
</footer>

<script src="{stamp('assets/js/site.js')}" defer></script>
{f'<script src="{stamp(script)}" defer></script>' if script else ''}
</body>
</html>
"""


# ── 组件 ──────────────────────────────────────────────────────────────────

def row(side: str, body: str, *, tag: str = "section", cls: str = "") -> str:
    """全站唯一的版式：左边窄栏放标签，右边放内容。"""
    return (f'<{tag} class="row{" " + cls if cls else ""}"><div class="row__side">{side}</div>'
            f'<div>{body}</div></{tag}>')


def link(href: str, text: str) -> str:
    """text 是已经转义过的 HTML。站外链接不强制开新标签页。"""
    return f'<a href="{e(u(href))}">{text}</a>'


def img(rel: str, *, alt: str = "", lazy: bool = True, cls: str = "") -> str:
    if not has_asset(rel):
        return ""
    more = (f' class="{cls}"' if cls else "") + (' loading="lazy"' if lazy else "")
    return f'<img src="{e(u(rel))}" alt="{e(alt)}"{size_attrs(rel)}{more}>'


def size_attrs(rel: str) -> str:
    """读 JPEG / PNG 头里的宽高写进标签，图片加载前浏览器就能留好位置，页面不跳。"""
    data = (ROOT / rel.lstrip("/")).read_bytes()
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        w, h = int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
        return f' width="{w}" height="{h}"'
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data) and data[i] == 0xFF:
            marker, size = data[i + 1], int.from_bytes(data[i + 2:i + 4], "big")
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                h, w = int.from_bytes(data[i + 5:i + 7], "big"), int.from_bytes(data[i + 7:i + 9], "big")
                return f' width="{w}" height="{h}"'
            i += 2 + size
    return ""


def file_size(rel: str) -> str:
    n = (ROOT / rel).stat().st_size
    return f"{n / 1048576:.1f} MB" if n >= 1048576 else f"{n // 1024} KB"


def author_line(authors: list[str], me: str) -> str:
    return ", ".join(f"<b>{e(a)}</b>" if a.strip() == me.strip() else e(a) for a in authors)


def pub_entry(p: dict, me: str, *, brief: bool = False) -> str:
    """一篇论文。brief 用在首页：不带摘要和 BibTeX。"""
    doi, pdf = p.get("doi", ""), p.get("pdf", "")
    href = (f"https://doi.org/{doi}" if doi else pdf if has_asset(pdf)
            else f"projects/{p['project']}.html" if p.get("project") else "")
    title = link(href, e(p["title"])) if href else e(p["title"])

    when = f'{MONTHS[int(p["month"]) - 1]} {p["year"]}' if p.get("month") else str(p.get("year", ""))
    where = [f'<i>{e(p.get("venue", ""))}</i>', e(p.get("place", "")), e(when)]
    if p.get("pages"):
        where.append(f'pp. {e(p["pages"])}')
    venue = ", ".join(x for x in where if x) + "."
    if p.get("award"):
        venue += f' <b>{e(p["award"].rstrip("."))}.</b>'

    links = []
    if has_asset(pdf):
        n = f'{p["pdf_pages"]} pages, ' if p.get("pdf_pages") else ""
        links.append(f'{link(pdf, "PDF")} ({n}{file_size(pdf)})')
    if doi:
        links.append(link(f"https://doi.org/{doi}", f"doi:{e(doi)}"))
    if p.get("project"):
        links.append(link(f"projects/{p['project']}.html", "project page"))

    extra = ""
    if not brief:
        if p.get("abstract"):
            extra += (f'<details><summary>Abstract</summary><p>{e(p["abstract"].strip())}</p></details>')
        if p.get("bibtex"):
            extra += (f'<details><summary>BibTeX</summary><div class="bib"><pre>{e(p["bibtex"].strip())}</pre></div></details>')

    fig = img(p.get("thumb", ""))
    fig = (f'<a class="pub__fig" href="{e(u(href))}" tabindex="-1" aria-hidden="true">{fig}</a>' if href and fig
           else f'<div class="pub__fig">{fig}</div>')
    return f"""<article class="pub">
  {fig}
  <div>
    <h3>{title}</h3>
    <p>{author_line(p.get("authors", []), me)}</p>
    <p>{venue}</p>
    {f'<p>{", ".join(links)}</p>' if links else ''}
    {extra}
  </div>
</article>"""


def project_path(p: dict) -> str:
    """详情页地址。没写 slug 就从名字生成一个。"""
    return f"projects/{p.get('slug') or slugify(p['name'])}.html"


def project_meta(p: dict) -> str:
    kind = KIND_LABEL.get(p.get("kind", "other"), "Project")
    return e(", ".join([str(p.get("year", "")), kind.lower(), *p.get("built", [])]))


def project_item(p: dict) -> str:
    """首页的作品索引：小图加一行说明，六个全列出来。"""
    href = e(u(project_path(p)))
    return (f'<li><a href="{href}" tabindex="-1" aria-hidden="true">{img(p.get("card", ""))}</a>'
            f'<div><h3><a href="{href}">{e(p["name"])}</a></h3><p>{e(p.get("tagline", ""))}</p>'
            f'<p class="small">{project_meta(p)}</p></div></li>')


def project_work(p: dict) -> str:
    """作品列表页：大图。"""
    href = e(u(project_path(p)))
    return (f'<article class="work"><a href="{href}" tabindex="-1" aria-hidden="true">{img(p.get("card", ""))}</a>'
            f'<h2><a href="{href}">{e(p["name"])}</a></h2><p>{e(p.get("tagline", ""))}</p>'
            f'<p class="small">{project_meta(p)}</p></article>')


def project_sections(p: dict) -> str:
    """正文各节。图和代码在一页内连续编号。"""
    out, fig_n, code_n = [], 0, 0
    for sec in p.get("section", []):
        parts = [f'<section id="{slugify(sec["heading"])}"><h2>{e(sec["heading"])}</h2>']
        # 正文第一段不写 <p>，后面的段落、表格直接写 HTML
        body = sec.get("body", "").strip()
        cut = re.search(r"<(p|div)\b", body)
        head, rest = (body[:cut.start()], body[cut.start():]) if cut else (body, "")
        parts.append(f"<p>{head.strip()}</p>{rest}")

        if sec.get("code"):
            code_n += 1
            parts.append(f'<figure><pre><code>{e(sec["code"].strip())}</code></pre>'
                         f'<figcaption><b>Listing {code_n}.</b> {e(sec.get("code_note", ""))}</figcaption></figure>')

        media = ""
        if has_asset(sec.get("video", "")):
            poster = sec.get("poster", "")
            ps = f' poster="{e(u(poster))}"{size_attrs(poster)}' if has_asset(poster) else ""
            # 自动循环的无声演示。开了「减少动效」的用户由 site.js 改成手动播放。
            media = (f'<video src="{e(u(sec["video"]))}"{ps} autoplay muted loop playsinline '
                     f'preload="metadata"></video>')
        elif has_asset(sec.get("image", "")):
            media = img(sec["image"], alt=sec.get("caption", ""))
        if media:
            fig_n += 1
            live = f' data-live="{e(sec["live"])}"' if sec.get("live") else ""
            cap = f'<span>{e(sec.get("caption", ""))}</span>'
            if live:
                cap += f'<span data-live-caption hidden>{e(sec.get("live_caption", ""))}</span>'
            parts.append(f'<figure{live}>{media}<figcaption><b>Figure {fig_n}.</b> {cap}</figcaption></figure>')
        parts.append("</section>")
        out.append("".join(parts))
    return "\n".join(out)


def play_entry(g: dict) -> str:
    bits = [g.get("platform", ""), str(g.get("year", "")),
            f'played {g["played"]}' if g.get("played") else "", *g.get("tags", [])]
    lesson = f'<p><b>Takeaway:</b> {e(g["lesson"])}</p>' if g.get("lesson") else ""
    return f"""<article class="pub">
  <div class="pub__fig">{img(g.get("cover", ""))}</div>
  <div>
    <h3>{e(g["title"])}</h3>
    <p class="small">{e(", ".join(b for b in bits if b))}</p>
    <p>{e(g.get("take", "").strip())}</p>
    {lesson}
  </div>
</article>"""


# ── 文章 ──────────────────────────────────────────────────────────────────

def read_posts() -> list[dict]:
    posts = []
    d = CONTENT / "posts"
    if not d.exists():
        return posts
    for path in sorted(d.glob("*.md"), reverse=True):
        raw = path.read_text(encoding="utf-8")
        meta, body = {}, raw
        if raw.lstrip().startswith("---"):
            parts = raw.lstrip().split("---", 2)
            if len(parts) >= 3:
                for line in parts[1].strip().splitlines():
                    if ":" in line:
                        k, v = line.split(":", 1)
                        meta[k.strip()] = v.strip()
                body = parts[2]
        posts.append({
            "title": meta.get("title", path.stem),
            "date": meta.get("date", ""),
            "excerpt": meta.get("excerpt", ""),
            "tags": [t.strip() for t in meta.get("tags", "").split(",") if t.strip()],
            "slug": re.sub(r"^\d{4}-\d{2}-\d{2}-", "", path.stem),
            "html": md_to_html(body),
        })
    posts.sort(key=lambda p: p["date"], reverse=True)
    return posts


# ── 各页面 ────────────────────────────────────────────────────────────────

def post_list(posts: list[dict]) -> str:
    items = "".join(f'<dt>{e(p["date"])}</dt><dd>{link("notes/" + p["slug"] + ".html", e(p["title"]))}<br>'
                    f'{e(p["excerpt"])}</dd>' for p in posts)
    return f'<dl class="dated">{items}</dl>'


def render_index(site, pubs, projects, posts, news) -> str:
    me = site["name"]
    links = [link(s["url"], SOCIAL_LABEL.get(s["kind"], e(s["kind"])))
             for s in site.get("social", []) if s.get("url")]
    pron = f'<p>{e(site["pronouns"])}</p>' if site.get("pronouns") else ""
    paras = "".join(f"<p>{p}</p>" for p in site.get("bio", []))

    rows = [row(img(site.get("photo", ""), alt=me, lazy=False, cls="me") + pron,
                f'{paras}<p class="links">{", ".join(links)}</p>', cls="row--me")]
    if site.get("research_interests", "").strip():
        rows.append(row("<h2>Research interests</h2>", f'<p>{site["research_interests"].strip()}</p>'))
    if news:
        items = "".join(f'<dt>{e(n["date"])}</dt><dd>{n["text"]}</dd>' for n in news)
        rows.append(row("<h2>News</h2>", f'<dl class="dated">{items}</dl>'))
    sel = [p for p in pubs if p.get("selected")][:3]
    if sel:
        rows.append(row(f'<h2>Publications</h2><p>{link("publications.html", f"All {len(pubs)} papers")}</p>',
                        "".join(pub_entry(p, me, brief=True) for p in sel)))
    if projects:
        rows.append(row(f'<h2>Projects</h2><p>{link("projects.html", "Larger pictures")}</p>',
                        f'<ul class="index">{"".join(project_item(p) for p in projects)}</ul>'))
    if posts:
        rows.append(row(f'<h2>Notes</h2><p>{link("notes.html", "All notes")}</p>', post_list(posts[:3])))
    return shell(site, title=me, active="index.html", body="\n".join(rows))


def render_publications(site, pubs) -> str:
    me = site["name"]
    rows = ['<h1 class="page-title">Publications</h1>']
    for y in sorted({p.get("year", 0) for p in pubs}, reverse=True):
        rows.append(row(f"<h2>{e(y)}</h2>", "".join(pub_entry(p, me) for p in pubs if p.get("year") == y)))
    return shell(site, title="Publications", active="publications.html", body="\n".join(rows))


def render_projects(site, projects) -> str:
    body = (f'<h1 class="page-title">Projects</h1>\n'
            f'<div class="works">{"".join(project_work(p) for p in projects)}</div>')
    return shell(site, title="Projects", active="projects.html", body=body)


def render_project(site, p) -> str:
    """单个作品的详情页：左栏是返回链接和目录，右边是正文。"""
    toc = "".join(f'<li><a href="#{slugify(s["heading"])}">{e(s["heading"])}</a></li>' for s in p.get("section", []))
    spec = [["Year", str(p.get("year", ""))],
            ["Type", KIND_LABEL.get(p.get("kind", "other"), "Project")], *p.get("spec", [])]
    table = "".join(f'<tr><th scope="row">{e(k)}</th><td>{e(v)}</td></tr>' for k, v in spec)
    links = ", ".join(link(v, e(LINK_LABEL.get(k, k))) for k, v in (p.get("links") or {}).items() if v)
    hero = img(p.get("image", ""), alt=p["name"], lazy=False)
    live = {s["live"] for s in p.get("section", []) if s.get("live")}

    body = f"""<div class="row doc">
  <nav class="doc__nav" aria-label="On this page"><a href="{u('projects.html')}">← All projects</a><ul>{toc}</ul></nav>
  <article>
    <h1>{e(p["name"])}</h1>
    <p>{p.get("lead", p.get("tagline", "")).strip()}</p>
    {f'<p>{links}</p>' if links else ''}
    {f'<div class="hero">{hero}</div>' if hero else ''}
    <table class="spec"><tbody>{table}</tbody></table>
    {project_sections(p)}
  </article>
</div>"""
    return shell(site, title=p["name"], active="projects.html", body=body,
                 desc=p.get("tagline", ""), path=project_path(p),
                 script=f"assets/js/{live.pop()}.js" if live else "")


def cv_logo(en: dict) -> str:
    logo, dark = en.get("logo", ""), en.get("logo_dark", "")
    if not has_asset(logo):
        return '<div class="cv__logo"></div>'
    if has_asset(dark):
        # 有官方反白版就按主题换文件，比 CSS 滤镜保真，
        # 也能做到「只翻文字、保留品牌色」这种混合处理。
        pics = (f'<img class="on-light" src="{e(u(logo))}" alt="" loading="lazy">'
                f'<img class="on-dark" src="{e(u(dark))}" alt="" loading="lazy">')
    else:
        pics = f'<img src="{e(u(logo))}" alt="" loading="lazy">'
    return f'<div class="cv__logo{" flip" if en.get("logo_invert_dark") else ""}">{pics}</div>'


def render_cv(site, cv) -> str:
    rows = ['<h1 class="page-title">Curriculum vitae</h1>']
    for sec in cv.get("section", []):
        entries = sec.get("entry", [])
        # 整个栏目里只要有一条带 logo，就给所有行加上 logo 列，保证左边缘对齐
        logos = any(has_asset(en.get("logo", "")) for en in entries)
        body = ""
        for en in entries:
            plain = not (en.get("where") or en.get("note"))     # 技能那种只有一行的
            text = f'<p>{e(en.get("what", ""))}</p>' if plain else f'<h3>{e(en.get("what", ""))}</h3>'
            if en.get("where"):
                text += f'<p>{e(en["where"])}</p>'
            if en.get("note"):
                text += f'<p class="small">{e(en["note"])}</p>'
            body += (f'<div class="cv{" cv--logo" if logos else ""}{" cv--plain" if plain else ""}">{cv_logo(en) if logos else ""}'
                     f'<div class="cv__when">{e(en.get("when", ""))}</div><div>{text}</div></div>')
        rows.append(row(f'<h2>{e(sec["title"])}</h2>', body))
    return shell(site, title="CV", active="cv.html", body="\n".join(rows))


def render_notes(site, posts) -> str:
    return shell(site, title="Notes", active="notes.html",
                 body='<h1 class="page-title">Notes</h1>\n' + row("", post_list(posts)))


def render_post(site, post) -> str:
    tags = f'<p>{e(", ".join(post["tags"]))}</p>' if post["tags"] else ""
    side = f'<p>{link("notes.html", "← All notes")}</p><p>{e(post["date"])}</p>{tags}'
    return shell(site, title=post["title"], active="notes.html",
                 body=row(side, f'<h1 class="page-title">{e(post["title"])}</h1><div class="prose">{post["html"]}</div>',
                          tag="article"),
                 desc=post["excerpt"], path=f"notes/{post['slug']}.html")


def render_404(site) -> str:
    links = ", ".join(link(h, e(l)) for l, h in NAV_ACTIVE)
    return shell(site, title="Page not found", active="", path="404.html",
                 body=f'<h1 class="page-title">Page not found</h1><p>There is nothing at this address. Try: {links}.</p>')


def favicon_svg(site: dict) -> str:
    """姓名首字母，强调色底白字，直角。颜色和 main.css 的 --accent 一致。"""
    initials = "".join(w[0] for w in site["name"].split()[:2]).upper() or "?"
    size = 30 if len(initials) > 1 else 38
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
        '<rect width="64" height="64" fill="#6a3da8"/>'
        f'<text x="32" y="32" fill="#fff" text-anchor="middle" '
        f'dominant-baseline="central" font-family="Verdana,Arial,sans-serif" '
        f'font-size="{size}" font-weight="700">{e(initials)}</text>'
        '</svg>\n'
    )


def render_sitemap(site: dict, pages: list[str], posts: list[dict],
                   projects: list[dict] | None = None) -> str | None:
    site_url = (site.get("url") or "").rstrip("/")
    if not site_url:
        return None
    today = date.today().isoformat()
    locs = []
    for name in pages:
        if name == "404.html":
            continue
        loc = f"{site_url}/{name}"
        if loc.endswith("/index.html"):
            loc = loc[: -len("index.html")]
        locs.append(loc)
    locs += [f"{site_url}/notes/{p['slug']}.html" for p in posts]
    for pr in (projects or []):
        locs.append(f"{site_url}/projects/{pr.get('slug') or slugify(pr['name'])}.html")

    entries = "\n".join(
        f"  <url><loc>{e(l)}</loc><lastmod>{today}</lastmod></url>" for l in locs)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            f"{entries}\n</urlset>\n")


def render_robots(site: dict) -> str:
    site_url = (site.get("url") or "").rstrip("/")
    txt = "User-agent: *\nAllow: /\n"
    if site_url:
        txt += f"\nSitemap: {site_url}/sitemap.xml\n"
    return txt


def render_games(site, plays) -> str:
    return shell(site, title="Play notes", active="games.html",
                 body='<h1 class="page-title">Play notes</h1>\n' + row("", "".join(play_entry(g) for g in plays)))


# ── 主流程 ────────────────────────────────────────────────────────────────

def main() -> int:
    global BASE

    site_data = load("site.toml")
    if not site_data:
        print("! 找不到 data/site.toml", file=sys.stderr)
        return 1

    site = site_data["site"]
    BASE = (site.get("base_url") or "").rstrip("/")
    news = site_data.get("news", [])
    pubs = load("publications.toml").get("pub", [])
    projects = load("projects.toml").get("project", [])
    cv = load("cv.toml")
    plays = load("games.toml").get("play", [])
    posts = read_posts()

    # 同年内按会议实际月份排；同年同月的保持 publications.toml 里的先后顺序
    pubs.sort(key=lambda p: (p.get("year", 0), p.get("month", 0)), reverse=True)

    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    (OUT / ".nojekyll").write_text("", encoding="utf-8")
    shutil.copytree(ASSETS, OUT / "assets")

    global NAV_ACTIVE
    empty = set()
    if not posts:
        empty.add("notes.html")
    if not plays:
        empty.add("games.html")
    NAV_ACTIVE = [(l, h) for l, h in NAV if h not in empty]

    pages = {
        "index.html": render_index(site, pubs, projects, posts, news),
        "publications.html": render_publications(site, pubs),
        "projects.html": render_projects(site, projects),
        "cv.html": render_cv(site, cv),
        "404.html": render_404(site),
    }
    if posts:
        pages["notes.html"] = render_notes(site, posts)
    if plays:
        pages["games.html"] = render_games(site, plays)
    for name, content in pages.items():
        (OUT / name).write_text(content, encoding="utf-8")

    (OUT / "projects").mkdir(exist_ok=True)
    for pr in projects:
        slug = pr.get("slug") or slugify(pr["name"])
        (OUT / "projects" / f"{slug}.html").write_text(render_project(site, pr), encoding="utf-8")

    (OUT / "notes").mkdir(exist_ok=True)
    for p in posts:
        (OUT / "notes" / f"{p['slug']}.html").write_text(render_post(site, p), encoding="utf-8")

    # 站点级附属文件
    (OUT / "favicon.svg").write_text(favicon_svg(site), encoding="utf-8")
    (OUT / "robots.txt").write_text(render_robots(site), encoding="utf-8")
    sitemap = render_sitemap(site, list(pages), posts, projects)
    if sitemap:
        (OUT / "sitemap.xml").write_text(sitemap, encoding="utf-8")

    # 自定义域名：GitHub Pages 要求发布目录里有 CNAME 文件。
    # 在网页上绑定域名时 GitHub 会自己提交一个，但 build.py 每次都会清空 docs/，
    # 下次构建就把它删了、域名随即失效。所以必须由生成器写出来。
    # 默认域名（*.github.io）不能写，写了反而会让 Pages 认成自定义域名。
    host = urlparse(site.get("url") or "").netloc
    if host and not host.endswith(".github.io"):
        (OUT / "CNAME").write_text(host + "\n", encoding="utf-8")

    total = len(pages) + len(posts) + len(projects)
    print(f"✓ 生成 {total} 个页面 → {OUT}")
    print(f"  论文 {len(pubs)} · 作品 {len(projects)} · 文章 {len(posts)} · 游戏 {len(plays)}")

    # 上线前的自检：缺什么直接说，别等推上去才发现
    warn = []
    if not (site.get("url") or "").strip():
        warn.append("data/site.toml 的 url 没填 → 没有 canonical / og:url / sitemap.xml")
    if not has_asset("assets/css/fonts.css"):
        warn.append("字体未自托管 → 先跑 python tools/fetch_fonts.py")
    if not has_asset("assets/img/og.png"):
        warn.append("缺 og:image → 跑 python tools/make_og.py")
    if not has_asset(site.get("photo", "")):
        warn.append(f"缺头像 → 放一张方图到 {site.get('photo', 'assets/img/profile.jpg')}")
    missing_img = [p["name"] for p in projects if not has_asset(p.get("image", ""))]
    if missing_img:
        warn.append(f"{len(missing_img)} 个作品没有配图 → Projects 页会显示占位块："
                    + "、".join(missing_img[:3]) + ("…" if len(missing_img) > 3 else ""))
    try:
        import markdown  # noqa: F401
    except ImportError:
        warn.append("未装 markdown 包，文章用内置精简解析器渲染（pip install markdown 可获得完整语法）")

    if warn:
        print("\n  上线前还缺：")
        for w in warn:
            print(f"   · {w}")
    return 0


if __name__ == "__main__":
    code = main()
    if code == 0 and "--serve" in sys.argv:
        import http.server
        import socketserver
        import functools
        port = 8000
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(OUT))
        print(f"→ http://localhost:{port}")
        with socketserver.TCPServer(("", port), handler) as httpd:
            httpd.serve_forever()
    sys.exit(code)
