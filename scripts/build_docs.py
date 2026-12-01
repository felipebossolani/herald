"""Render the reference docs (docs/**/*.md) into the project site under site/docs/.

    uv run python scripts/build_docs.py [--out DIR]

docs/ stays the source of truth: this writes one page per guide to <out>/docs/<slug>/index.html,
a /docs/ index, and the docs entries of <out>/sitemap.xml (default out: site/). The pages are
committed, so the Pages workflow publishes them as they are; tests/test_docs_site.py rebuilds
them into a temporary directory and fails when they no longer match the Markdown.

Links between guides become site URLs (`configuration.md#x` -> `/docs/configuration/#x`), links to
other repository files go to GitHub, brand images use the published /brand/ assets. Heading ids
follow GitHub's slugs, so the anchors used on GitHub keep working. No client JavaScript besides
the copy button (copy.js) on pages with code blocks.
"""

from __future__ import annotations

import argparse
import html
import json
import posixpath
import re
import shutil
import struct
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote

from markdown_it import MarkdownIt
from markdown_it.token import Token

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
SITE = ROOT / "site"
BASE = "https://herald.day/"
REPO = "https://github.com/felipebossolani/herald"
NOT_DOCS = {"briefings"}  # docs/briefings: static-site output of the daily run, not a guide

# The sidebar, in reading order (it also sets previous/next): (group, [(source, label)]).
# None is the generated /docs/ index. Every docs/**/*.md must be listed here.
NAV: list[tuple[str, list[tuple[str | None, str]]]] = [
    (
        "Start here",
        [
            (None, "Overview"),
            ("getting-started.md", "Getting started"),
            ("configuration.md", "Configuration"),
            ("providers.md", "AI providers"),
            ("scheduling.md", "Scheduling"),
        ],
    ),
    (
        "Delivery",
        [
            ("channels.md", "Channels"),
            ("email.md", "Email deliverability"),
            ("webhooks.md", "Receiving webhooks"),
            ("matrix.md", "Matrix end-to-end check"),
        ],
    ),
    ("Sources", [("sources.md", "Sources"), ("sources-report.md", "Sources report")]),
    (
        "Agents",
        [
            ("mcp.md", "MCP server"),
            ("integrations/README.md", "Agent platform recipes"),
            ("integrations/claude.md", "Claude Desktop and Code"),
            ("integrations/hermes.md", "Hermes Agent"),
            ("integrations/n8n.md", "n8n"),
            ("integrations/openbot.md", "OpenBot"),
            ("integrations/openclaw.md", "OpenClaw"),
        ],
    ),
    (
        "Project",
        [
            ("architecture.md", "Architecture"),
            ("privacy.md", "Privacy and LGPD"),
            ("development.md", "Development"),
            ("release-checklist.md", "Release checklist"),
            ("brand/README.md", "Brand guide"),
        ],
    ),
]

INDEX_TITLE = "Herald documentation: setup, channels, sources, agents"
INDEX_DESCRIPTION = (
    "Reference guides for Herald, the self-hosted AI news briefing: install, configuration, AI "
    "providers, channels, sources, the MCP server, architecture."
)
# The /docs/ Open Graph card, shared by every guide: scripts/og-cards.sh makes it from the index
# page (its kicker, h1 and line in og_cards.LINES) and writes this alt on the index.
SOCIAL_CARD = (
    BASE + "og/en/docs.png",
    "1200",
    "630",
    "Herald logo with the headline “Herald documentation” and the line “Every guide to install, "
    "configure and extend Herald.”",
)
DESCRIPTION_MAX = 155
# where the opening paragraphs do not summarize the guide: <!-- description: ... --> overrides them
DESCRIPTION = re.compile(r"<!--\s*description:\s*(.+?)\s*-->\s*$", re.S)
IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp"}


@dataclass
class Doc:
    source: str | None  # path under docs/, None for the index
    label: str
    group: str
    slug: str = ""
    title: str = ""
    description: str = ""
    head: str = ""  # the h1 (and, on the index, the standfirst)
    body: str = ""
    toc: list[tuple[int, str, str]] = field(default_factory=list)  # (level, id, html)
    has_code: bool = False

    @property
    def url(self) -> str:
        return f"/docs/{self.slug}/" if self.slug else "/docs/"


def slug_of(source: str) -> str:
    path = posixpath.splitext(source)[0]
    return posixpath.dirname(path) if posixpath.basename(path) == "README" else path


def github_slug(text: str) -> str:
    """GitHub's heading anchor: lowercase, punctuation dropped, spaces to hyphens."""
    text = unicodedata.normalize("NFC", text).lower()
    return "".join(c for c in text if c.isalnum() or c in " -_").replace(" ", "-")


def plain(inline: Token) -> str:
    parts = []
    for child in inline.children or []:
        if child.type in {"text", "code_inline"}:
            parts.append(child.content)
        elif child.type in {"softbreak", "hardbreak"}:
            parts.append(" ")
        elif child.type == "image":
            parts.append(plain(child))
    return re.sub(r"\s+", " ", "".join(parts)).strip()


def shorten(text: str, limit: int = DESCRIPTION_MAX) -> str:
    if len(text) <= limit:
        return text
    cut = text[: limit - 1].rsplit(" ", 1)[0].rstrip(" ,;:—-(")
    return cut + "…"


def image_size(path: Path) -> tuple[int, int] | None:
    if path.suffix == ".svg":
        box = re.search(r'viewBox="([\d.\s-]+)"', path.read_text(encoding="utf-8"))
        if box:
            _, _, w, h = (float(v) for v in box[1].split())
            return round(w), round(h)
    elif path.suffix == ".png":
        return struct.unpack(">II", path.read_bytes()[16:24])
    return None


class Builder:
    def __init__(self, out: Path) -> None:
        self.out = out
        self.md = MarkdownIt("commonmark", {"html": True}).enable(["table", "strikethrough"])
        self.md.add_render_rule("table_open", _table_open)
        self.md.add_render_rule("table_close", _table_close)
        self.md.add_render_rule("heading_open", _heading_open)
        self.md.add_render_rule("heading_close", _heading_close)
        self.docs = [Doc(src, label, group) for group, items in NAV for src, label in items]
        self.by_source = {d.source: d for d in self.docs if d.source}
        for doc in self.docs:
            doc.slug = slug_of(doc.source) if doc.source else ""
        self.assets: dict[Path, str] = {}  # docs images copied next to the pages

    # ---------- links ----------

    def link(self, url: str, source: str) -> str:
        """Where a link written in docs/<source> points on the site."""
        if re.match(r"^[a-z][a-z0-9+.-]*:", url, re.I) or url.startswith(("//", "#")):
            return url
        path, _, fragment = url.partition("#")
        frag = f"#{fragment}" if fragment else ""
        target = (DOCS / posixpath.dirname(source) / unquote(path)).resolve()
        if not target.exists():
            raise SystemExit(f"docs/{source}: broken link {url}")
        rel = target.relative_to(ROOT).as_posix()
        in_docs = target.is_relative_to(DOCS)
        doc_path = target.relative_to(DOCS).as_posix() if in_docs else ""
        if target.is_dir() and in_docs and f"{doc_path}/README.md" in self.by_source:
            doc_path += "/README.md"
        if doc_path in self.by_source:
            return self.by_source[doc_path].url + frag
        if rel.startswith("site/"):
            return "/" + rel.removeprefix("site/") + frag
        if rel.startswith("docs/brand/") and target.suffix in {".svg", ".json"}:
            return "/brand/" + target.name + frag  # published by pages.yml
        if in_docs and target.suffix in IMAGE_TYPES:
            self.assets[target] = "docs/" + doc_path
            return "/docs/" + doc_path
        kind = "tree" if target.is_dir() else "blob"
        return f"{REPO}/{kind}/main/{rel}" + frag

    def local_file(self, url: str) -> Path | None:
        if url.startswith("/brand/"):
            return DOCS / "brand" / url.removeprefix("/brand/")
        if url.startswith("/docs/"):
            return DOCS / url.removeprefix("/docs/")
        if url.startswith("/"):
            return SITE / url.lstrip("/")
        return None

    def raw_html(self, text: str, source: str) -> str:
        """Rewrites href/src in raw HTML and sizes <img> tags, like Markdown links and images."""

        def attr(m: re.Match[str]) -> str:
            return f'{m[1]}="{html.escape(self.link(html.unescape(m[2]), source))}"'

        def img(m: re.Match[str]) -> str:
            tag = re.sub(r'\b(src)="([^"]+)"', attr, m[0])
            src = re.search(r'\bsrc="([^"]+)"', tag)
            width = re.search(r'\bwidth="(\d+)"', tag)
            file = self.local_file(src[1]) if src else None
            size = image_size(file) if file else None
            if size and "height=" not in tag:
                w = int(width[1]) if width else size[0]
                h = round(w * size[1] / size[0])
                extra = f' height="{h}"' if width else f' width="{w}" height="{h}"'
                tag = tag[:-1].rstrip("/ ") + extra + ">"
            return tag

        text = re.sub(r"<img\b[^>]*>", img, text)
        return re.sub(r'\b(href)="([^"]+)"', attr, text)

    # ---------- pages ----------

    def render(self, doc: Doc) -> None:
        assert doc.source
        text = (DOCS / doc.source).read_text(encoding="utf-8")
        tokens = self.md.parse(text)
        if not (tokens and tokens[0].type == "heading_open" and tokens[0].tag == "h1"):
            raise SystemExit(f"docs/{doc.source}: must start with a # title")
        seen: dict[str, int] = {}
        description: list[str] = []
        override = ""
        for i, tok in enumerate(tokens):
            if tok.type == "heading_open":
                inline = tokens[i + 1]
                base = github_slug(plain(inline))
                n = seen.get(base, 0)
                seen[base] = n + 1
                anchor = base if n == 0 else f"{base}-{n}"
                tok.attrSet("id", anchor)
                linked = any(c.type == "link_open" for c in inline.children or [])
                tok.meta["anchor"] = "" if tok.tag == "h1" or linked else anchor
                if tok.tag in {"h2", "h3"}:
                    label = re.sub(
                        r"</?a\b[^>]*>",
                        "",
                        self.md.renderer.renderInline(inline.children or [], self.md.options, {}),
                    )
                    doc.toc.append((int(tok.tag[1]), anchor, label.strip()))
            elif tok.type == "paragraph_open" and tok.level == 0 and i > 2:
                if sum(len(p) for p in description) < 100:  # a short line is not enough
                    description.append(plain(tokens[i + 1]))
            elif tok.type in {"fence", "code_block"}:
                doc.has_code = True
            elif tok.type == "html_block":
                if match := DESCRIPTION.match(tok.content):
                    override, tok.content = match[1], ""  # metadata, not rendered
                    continue
                tok.content = self.raw_html(tok.content, doc.source)
            if tok.type == "inline":
                for child in tok.children or []:
                    if child.type == "link_open":
                        child.attrSet("href", self.link(str(child.attrGet("href")), doc.source))
                    elif child.type == "image":
                        src = self.link(str(child.attrGet("src")), doc.source)
                        child.attrSet("src", src)
                        file = self.local_file(src)
                        size = image_size(file) if file else None
                        if size:
                            child.attrSet("width", str(size[0]))
                            child.attrSet("height", str(size[1]))
                    elif child.type == "html_inline":
                        child.content = self.raw_html(child.content, doc.source)
        h1 = plain(tokens[1])
        doc.title = h1 if "Herald" in h1 else f"{h1} · Herald docs"
        doc.description = shorten(override or " ".join(description))
        doc.head = self.md.renderer.render(tokens[:3], self.md.options, {})
        doc.body = self.md.renderer.render(tokens[3:], self.md.options, {})

    def index_head(self) -> str:
        return (
            '<h1 id="herald-documentation">Herald documentation</h1>\n'
            '<p class="standfirst">How to install, configure and extend Herald. The same guides '
            f'live in <a href="{REPO}/tree/main/docs"><code>docs/</code> on GitHub</a>.</p>\n'
        )

    def index_body(self) -> str:
        parts = []
        for group, items in NAV:
            docs = [self.by_source[src] for src, _ in items if src]
            anchor = github_slug(group)
            parts.append(f'<h2 id="{anchor}"><a class="anchor" href="#{anchor}">{group}</a></h2>')
            parts.append('<dl class="doc-index">')
            for d in docs:
                parts.append(
                    f'<div><dt><a href="{d.url}">{html.escape(d.label)}</a></dt>'
                    f"<dd>{html.escape(d.description)}</dd></div>"
                )
            parts.append("</dl>")
        return "\n".join(parts) + "\n"

    def build(self) -> list[Path]:
        known = {d.source for d in self.docs if d.source}
        found = {
            p.relative_to(DOCS).as_posix()
            for p in DOCS.rglob("*.md")
            if p.relative_to(DOCS).parts[0] not in NOT_DOCS
        }
        if missing := found - known:
            raise SystemExit(f"add {sorted(missing)} to NAV in scripts/build_docs.py")
        if gone := known - found:
            raise SystemExit(f"remove {sorted(gone)} from NAV in scripts/build_docs.py")
        for doc in self.docs:
            if doc.source:
                self.render(doc)
        index = self.docs[0]
        index.title, index.description = INDEX_TITLE, INDEX_DESCRIPTION
        index.head, index.body = self.index_head(), self.index_body()  # no toc: the nav is it

        target = self.out / "docs"
        if target.exists():
            shutil.rmtree(target)
        written = []
        for i, doc in enumerate(self.docs):
            prev = self.docs[i - 1] if i else None
            nxt = self.docs[i + 1] if i + 1 < len(self.docs) else None
            path = target / doc.slug / "index.html" if doc.slug else target / "index.html"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(self.page(doc, prev, nxt), encoding="utf-8")
            written.append(path)
        for src, dest in sorted(self.assets.items()):
            (self.out / dest).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, self.out / dest)
            written.append(self.out / dest)
        sitemap = self.out / "sitemap.xml"
        sitemap.write_text(self.sitemap((SITE / "sitemap.xml").read_text("utf-8")), "utf-8")
        return written

    def sitemap(self, xml: str) -> str:
        """The static pages of the sitemap, then one entry per docs page."""
        xml = re.sub(
            r"\n  <url>\n    <loc>" + re.escape(BASE) + r"docs/.*?</url>", "", xml, flags=re.S
        )
        entries = "".join(
            f"  <url>\n    <loc>{BASE}{d.url[1:]}</loc>\n  </url>\n" for d in self.docs
        )
        return xml.replace("</urlset>", entries + "</urlset>")

    # ---------- template ----------

    def nav(self, current: Doc) -> str:
        groups = []
        for group, items in NAV:
            links = []
            for src, label in items:
                d = self.by_source[src] if src else self.docs[0]
                here = ' aria-current="page"' if d is current else ""
                links.append(f'<li><a href="{d.url}"{here}>{html.escape(label)}</a></li>')
            groups.append(f"<p>{group}</p>\n<ul>\n{chr(10).join(links)}\n</ul>")
        return "\n".join(groups)

    def page(self, doc: Doc, prev: Doc | None, nxt: Doc | None) -> str:
        url = BASE + doc.url[1:]
        title, description = html.escape(doc.title), html.escape(doc.description)
        image, width, height, alt = SOCIAL_CARD
        alt = html.escape(alt)
        crumbs = [("Herald", BASE), ("Documentation", BASE + "docs/")]
        parent = posixpath.dirname(doc.source or "")
        if parent and f"{parent}/README.md" in self.by_source and doc.slug != parent:
            up = self.by_source[f"{parent}/README.md"]
            crumbs.append((up.label, BASE + up.url[1:]))
        if doc.source:
            crumbs.append((doc.label, url))
        breadcrumbs = json.dumps(
            {
                "@context": "https://schema.org",
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": n, "name": name, "item": item}
                    for n, (name, item) in enumerate(crumbs, 1)
                ],
            },
            ensure_ascii=False,
        )
        script = '\n  <script src="/copy.js" defer></script>' if doc.has_code else ""
        nav = self.nav(doc)
        toc = ""
        if doc.toc:
            items, depth = [], 2
            for level, anchor, label in doc.toc:
                if level > depth:
                    items[-1] = items[-1].removesuffix("</li>") + "\n<ol>"
                elif level < depth:
                    items.append("</ol></li>")
                depth = level
                items.append(f'<li><a href="#{anchor}">{label}</a></li>')
            if depth == 3:
                items.append("</ol></li>")
            toc = (
                '<nav class="toc" aria-label="On this page">\n<p>On this page</p>\n<ol>\n'
                + "\n".join(items)
                + "\n</ol>\n</nav>"
            )
        pager = []
        if prev:
            pager.append(
                f'<a class="prev" href="{prev.url}" rel="prev"><span>Previous</span>'
                f"{html.escape(prev.label)}</a>"
            )
        if nxt:
            pager.append(
                f'<a class="next" href="{nxt.url}" rel="next"><span>Next</span>'
                f"{html.escape(nxt.label)}</a>"
            )
        edit = (
            f'<p class="edit"><a href="{REPO}/edit/main/docs/{doc.source}">'
            "Edit this page on GitHub</a></p>\n"
            if doc.source
            else ""
        )
        kicker = doc.group if doc.source else "Reference"
        return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  <meta name="description" content="{description}">
  <link rel="canonical" href="{url}">
  <meta property="og:type" content="article">
  <meta property="og:site_name" content="Herald">
  <meta property="og:title" content="{title}">
  <meta property="og:description" content="{description}">
  <meta property="og:url" content="{url}">
  <meta property="og:image" content="{image}">
  <meta property="og:image:type" content="image/png">
  <meta property="og:image:width" content="{width}">
  <meta property="og:image:height" content="{height}">
  <meta property="og:image:alt" content="{alt}">
  <meta property="og:locale" content="en_US">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{title}">
  <meta name="twitter:description" content="{description}">
  <meta name="twitter:image" content="{image}">
  <meta name="twitter:image:alt" content="{alt}">
  <meta name="theme-color" content="#f6f1e7">
  <link rel="icon" href="/favicon-32.png" sizes="32x32" type="image/png">
  <link rel="icon" href="/brand/favicon.svg" type="image/svg+xml">
  <link rel="apple-touch-icon" href="/apple-touch-icon.png">
  <link rel="manifest" href="/site.webmanifest">
  <link rel="stylesheet" href="/style.css">{script}
  <script type="application/ld+json">{breadcrumbs}</script>
</head>
<body class="docs-page">
  <a class="skip" href="#main">Skip to content</a>
  <div class="wrap">
    <div class="topline">
      <span class="edition">Documentation · English only · Open source</span>
      <details class="lang">
        <summary><svg class="globe" width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.3" aria-hidden="true" focusable="false"><circle cx="8" cy="8" r="6.5"/><path d="M1.5 8h13M8 1.5c2 2 2.8 4.2 2.8 6.5S10 12.5 8 14.5M8 1.5C6 3.5 5.2 5.7 5.2 8S6 12.5 8 14.5"/></svg><span class="visually-hidden">Language: </span><span class="code" aria-hidden="true">EN</span><span class="name">English</span><svg class="chevron" width="9" height="9" viewBox="0 0 10 10" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true" focusable="false"><path d="M2 3.5 5 6.5l3-3"/></svg></summary>
        <ul aria-label="Language">
          <li><a href="{doc.url}" hreflang="en" lang="en" aria-current="true"><span class="name">English</span><span class="code" aria-hidden="true">EN</span></a></li>
        </ul>
      </details>
    </div>
    <header class="masthead">
      <a class="logo" href="/"><img src="/brand/lockup.svg" alt="Herald" width="270" height="56"></a>
    </header>
    <hr class="rules">
    <nav aria-label="Sections">
      <ul class="sections">
      <li><a href="/">Home</a></li>
      <li><a href="/story/">The story</a></li>
      <li><a href="/how-it-works/">How it works</a></li>
      <li><a href="/get-started/">Get started</a></li>
      <li><a href="/docs/" aria-current="page">Docs</a></li>
      </ul>
    </nav>
    <div class="docs">
      <details class="docs-menu">
        <summary>All docs <span>{html.escape(doc.label)}</span></summary>
        <nav aria-label="Documentation">
{nav}
        </nav>
      </details>
      <nav class="docs-nav" aria-label="Documentation">
{nav}
      </nav>
      <main id="main" class="doc">
        <header class="doc-head">
          <p class="kicker">{kicker}</p>
{doc.head}        </header>
{toc}
        <div class="doc-body">
{doc.body}        </div>
        <footer class="doc-foot">
{edit}          <nav class="pager" aria-label="Previous and next">{"".join(pager)}</nav>
        </footer>
      </main>
    </div>
    <footer class="colophon">
      <img src="/brand/mark.svg" alt="" width="40" height="40">
      <div><p>Herald is open source under the MIT license. © Felipe Bossolani.</p><p>This site sets no cookies, has no analytics and loads nothing from other hosts.</p></div>
      <p><a href="{REPO}">Source on GitHub</a></p>
    </footer>
  </div>
</body>
</html>
"""


def _table_open(self, tokens, idx, options, env):
    return '<div class="table-wrap" tabindex="0">\n' + self.renderToken(tokens, idx, options, env)


def _table_close(self, tokens, idx, options, env):
    return self.renderToken(tokens, idx, options, env) + "</div>\n"


def _heading_open(self, tokens, idx, options, env):
    anchor = tokens[idx].meta.get("anchor")
    link = f'<a class="anchor" href="#{anchor}">' if anchor else ""
    return self.renderToken(tokens, idx, options, env) + link


def _heading_close(self, tokens, idx, options, env):
    opened = tokens[idx - 2].meta.get("anchor")
    return ("</a>" if opened else "") + self.renderToken(tokens, idx, options, env)


def build(out: Path = SITE) -> list[Path]:
    return Builder(out).build()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=SITE, help="site root (default: site/)")
    args = parser.parse_args(argv)
    written = build(args.out)
    print(f"{len(written)} files under {args.out / 'docs'}, sitemap updated", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
