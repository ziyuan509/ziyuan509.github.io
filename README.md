# ziyuanqu.dev

我的个人主页。`build.py` 读 `data/` 里的 TOML，输出纯静态 HTML 到 `docs/`，
GitHub Pages 从 `main` 分支的 `/docs` 发布。构建只需要 Python 3.11 以上（`tools/` 里处理图片的脚本要装 Pillow）。

```bash
python build.py            # 生成到 docs/
python build.py --serve    # 生成后起 http://localhost:8000
```

改内容动 `data/`，改样式动 `assets/css/main.css`，改完都要重新构建再提交。
`docs/` 每次会被清空重建，不要手改。网站正文用英文，TOML 里的注释用中文。

```
build.py                     生成器，全部模板都在这里
data/site.toml               姓名、简介、链接、News、域名
data/publications.toml       论文
data/projects.toml           作品
data/cv.toml                 简历
data/games.toml              游戏手记（空着就不生成页面）
content/posts/*.md           文章（空着就不生成页面）
assets/css/main.css          样式，配色 token 在最上面
assets/js/site.js            配色切换、复制 BibTeX
assets/js/highlife.js        news-tapestry 页的可运行画布
tools/fetch_fonts.py         下载字体到本地
tools/make_og.py             生成分享图和 iOS 图标
tools/make_project_images.py 从 projects/image/ 生成作品配图和视频
```

域名写在 `site.toml` 的 `url`，`docs/CNAME` 由它生成，不要手动建。

## 版式

2026 年 12 月改过一版，方向是把网站当技术文档来排。改样式前先看这几条：

- **一个骨架。** 左边窄栏放标签（栏目名、年份、目录），右边放内容，对应
  `build.py` 的 `row()`。新页面用它拼，不要另起一套卡片。
- **一款字体。** B612，空客为座舱屏幕委托设计的。它的圆括号太像方括号，所以从
  字体的字符范围里挖掉了，由 Verdana 补上（见 `tools/fetch_fonts.py`）。
  代码用系统等宽字体，等宽不用在代码以外的地方。
- **颜色只表示链接。** 强调色是紫色 `#6a3da8`（深色模式 `#b79bf0`），
  用在下划线链接上，没有色块、标签胶囊、图标。
  改配色只改 token，浅色一份、深色两份（系统深色和手动深色），要一起改；
  favicon 在 `build.py`、分享图在 `tools/make_og.py`，各有一处同样的色值。
- **直角，没有阴影、渐变、毛玻璃、入场动效。** hover 只加粗下划线。
- **详情页的图不裁。** 那些图带标注，裁了会丢信息。只有列表页的卡片图是 16:10。
- **校徽最高 2.5rem。**

字体自托管是因为 `fonts.googleapis.com` 在大陆打不开。演示用 MP4 不用 GIF，
体积差一个数量级；开了「减少动效」的访客会看到带播放键的视频。

## 写作

- 作品页讲系统怎么工作、交互为什么这样设计，不讲制作过程。
- 每个数字和说法都要能在代码或原始 PDF 里找到。写完对照图片再看一遍，
  图注和图对不上是最容易犯的错。
- 直接陈述。不用「不是 X，而是 Y」，不写警句，少用破折号。
- 论文摘要用原文，BibTeX 从 Crossref 取。
