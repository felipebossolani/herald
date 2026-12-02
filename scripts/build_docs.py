"""Render the reference docs (docs/**/*.md) into the project site under site/docs/.

    uv run python scripts/build_docs.py [--out DIR]

docs/ stays the source of truth: this writes one page per guide to <out>/docs/<slug>/index.html,
the guide's Markdown as is next to it at <out>/docs/<slug>.md (for agents and other tools that
read Markdown better than HTML), a /docs/ index, and the docs entries of <out>/sitemap.xml
(default out: site/). The Brazilian
Portuguese translation in docs/pt-BR/ (same file names) goes to <out>/pt/docs/ the same way; a
guide with no translation (the generated sources report) is linked from the Portuguese sidebar in
English. The pages are committed, so the Pages workflow publishes them as they are;
tests/test_docs_site.py rebuilds them into a temporary directory and fails when they no longer
match the Markdown.

Links between guides become site URLs (`configuration.md#x` -> `/docs/configuration/#x`, or
`/pt/docs/...` from docs/pt-BR/), links to other repository files go to GitHub, brand images use
the published /brand/ assets. Heading ids follow GitHub's slugs, so the anchors used on GitHub
keep working. No client JavaScript besides the copy button (copy.js) on pages with code blocks.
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
            ("install-with-an-agent.md", "Install with an agent"),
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


@dataclass
class Lang:
    """A language of the docs: where its guides live, where its pages go, its page chrome."""

    code: str  # <html lang> and hreflang
    name: str  # in the language menu
    folder: str  # its guides under docs/ ("" for the English originals)
    prefix: str  # its pages under the site root
    locale: str  # og:locale
    sections: tuple[str, str, str, str, str]  # the site's section menu: home ... docs
    text: dict[str, str]
    labels: dict[str, str] = field(default_factory=dict)  # NAV groups and labels, translated

    def label(self, english: str) -> str:
        return self.labels.get(english, english)


EN = Lang(
    code="en",
    name="English",
    folder="",
    prefix="",
    locale="en_US",
    sections=("Home", "The story", "How it works", "Get started", "Docs"),
    text={
        "title": "{h1} · Herald docs",
        "index_title": "Herald documentation: setup, channels, sources, agents",
        "index_description": (
            "Reference guides for Herald, the self-hosted AI news briefing: install, "
            "configuration, AI providers, channels, sources, the MCP server, architecture."
        ),
        "index_h1": "Herald documentation",
        "index_standfirst": (
            "How to install, configure and extend Herald. The same guides live in "
            '<a href="{tree}"><code>{path}</code> on GitHub</a>.'
        ),
        "index_kicker": "Reference",
        # what the /docs/ card shows: scripts/og-cards.sh draws it from the index page (its
        # kicker, h1 and line in og_cards.LINES) and writes this same alt on the index
        "card_alt": (
            "Herald logo with the headline “Herald documentation” and the line “Every guide to "
            "install, configure and extend Herald.”"
        ),
        "documentation": "Documentation",
        "edition": "Documentation · English and Portuguese · Open source",
        "language": "Language",
        "skip": "Skip to content",
        "sections_label": "Sections",
        "all_docs": "All docs",
        "on_this_page": "On this page",
        "previous": "Previous",
        "next": "Next",
        "pager": "Previous and next",
        "edit": "Edit this page on GitHub",
        "in_english": "",
        "license": "Herald is open source under the MIT license. © Felipe Bossolani.",
        "privacy": "This site sets no cookies, has no analytics and loads nothing from other hosts.",
        "source": "Source on GitHub",
    },
)
PT = Lang(
    code="pt-BR",
    name="Português",
    folder="pt-BR/",
    prefix="pt/",
    locale="pt_BR",
    sections=("Início", "A história", "Como funciona", "Comece", "Documentação"),
    text={
        "title": "{h1} · Docs do Herald",
        "index_title": "Documentação do Herald: instalação, canais, fontes, agentes",
        "index_description": (
            "Guias de referência do Herald, o briefing de notícias com IA na sua máquina: "
            "instalação, configuração, provedores de IA, canais, fontes, MCP e arquitetura."
        ),
        "index_h1": "Documentação do Herald",
        "index_standfirst": (
            "Como instalar, configurar e estender o Herald. Os mesmos guias estão em "
            '<a href="{tree}"><code>{path}</code> no GitHub</a>.'
        ),
        "index_kicker": "Referência",
        "card_alt": (
            "Logo do Herald com o título “Documentação do Herald” e a frase “Todos os guias para "
            "instalar, configurar e estender o Herald.”"
        ),
        "documentation": "Documentação",
        "edition": "Documentação · Português e inglês · Código aberto",
        "language": "Idioma",
        "skip": "Pular para o conteúdo",
        "sections_label": "Seções",
        "all_docs": "Todos os guias",
        "on_this_page": "Nesta página",
        "previous": "Anterior",
        "next": "Próximo",
        "pager": "Anterior e próximo",
        "edit": "Editar esta página no GitHub",
        "in_english": " (em inglês)",  # after a guide that has no translation
        "license": "O Herald é código aberto, sob a licença MIT. © Felipe Bossolani.",
        "privacy": (
            "Este site não grava cookies, não tem analytics e não carrega nada de outros "
            "servidores."
        ),
        "source": "Código no GitHub",
    },
    labels={
        "Start here": "Comece aqui",
        "Overview": "Visão geral",
        "Getting started": "Primeiros passos",
        "Install with an agent": "Instalar com um agente",
        "Configuration": "Configuração",
        "AI providers": "Provedores de IA",
        "Scheduling": "Agendamento",
        "Delivery": "Entrega",
        "Channels": "Canais",
        "Email deliverability": "Entregabilidade de email",
        "Receiving webhooks": "Recebendo webhooks",
        "Matrix end-to-end check": "Matrix: teste ponta a ponta",
        "Sources": "Fontes",
        "Sources report": "Relatório de fontes",
        "Agents": "Agentes",
        "MCP server": "Servidor MCP",
        "Agent platform recipes": "Receitas para plataformas de agentes",
        "Claude Desktop and Code": "Claude Desktop e Code",
        "Project": "Projeto",
        "Architecture": "Arquitetura",
        "Privacy and LGPD": "Privacidade e LGPD",
        "Development": "Desenvolvimento",
        "Release checklist": "Checklist de lançamento",
        "Brand guide": "Guia de marca",
    },
)
LANGS = [EN, PT]  # English first: the original, and x-default

DESCRIPTION_MAX = 155
# where the opening paragraphs do not summarize the guide: <!-- description: ... --> overrides them
DESCRIPTION = re.compile(r"<!--\s*description:\s*(.+?)\s*-->\s*$", re.S)
IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp"}
CARD_SIZE = ("1200", "630")
GLOBE = '<svg class="globe" width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.3" aria-hidden="true" focusable="false"><circle cx="8" cy="8" r="6.5"/><path d="M1.5 8h13M8 1.5c2 2 2.8 4.2 2.8 6.5S10 12.5 8 14.5M8 1.5C6 3.5 5.2 5.7 5.2 8S6 12.5 8 14.5"/></svg>'
CHEVRON = '<svg class="chevron" width="9" height="9" viewBox="0 0 10 10" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true" focusable="false"><path d="M2 3.5 5 6.5l3-3"/></svg>'


@dataclass
class Doc:
    lang: Lang
    path: str | None  # path under the language's folder (= under docs/ in English), None: index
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
    def source(self) -> str | None:
        """The Markdown file under docs/."""
        return self.lang.folder + self.path if self.path else None

    @property
    def url(self) -> str:
        return f"/{self.lang.prefix}docs/{self.slug}/" if self.slug else f"/{self.lang.prefix}docs/"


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


def guides(lang: Lang) -> set[str]:
    """The guides found on disk for a language, as paths under its folder."""
    folder = DOCS / lang.folder
    skip = NOT_DOCS | {other.folder.rstrip("/") for other in LANGS if other.folder}
    return {
        p.relative_to(folder).as_posix()
        for p in folder.rglob("*.md")
        if lang.folder or p.relative_to(folder).parts[0] not in skip
    }


class Builder:
    def __init__(self, out: Path) -> None:
        self.out = out
        self.md = MarkdownIt("commonmark", {"html": True}).enable(["table", "strikethrough"])
        self.md.add_render_rule("table_open", _table_open)
        self.md.add_render_rule("table_close", _table_close)
        self.md.add_render_rule("heading_open", _heading_open)
        self.md.add_render_rule("heading_close", _heading_close)
        found = {lang.code: guides(lang) for lang in LANGS}
        # per language, its own pages in reading order; English has every guide
        self.docs: dict[str, list[Doc]] = {
            lang.code: [
                Doc(lang, path, lang.label(label), lang.label(group), slug_of(path) if path else "")
                for group, items in NAV
                for path, label in items
                if path is None or lang is EN or path in found[lang.code]
            ]
            for lang in LANGS
        }
        self.by_source = {d.source: d for docs in self.docs.values() for d in docs if d.source}
        self.found = found
        self.assets: dict[Path, str] = {}  # docs images copied next to the pages

    def index(self, lang: Lang) -> Doc:
        return self.docs[lang.code][0]

    def counterparts(self, doc: Doc) -> list[Doc]:
        """The same page in every language that has it, English first."""
        if doc.path is None:
            return [self.index(lang) for lang in LANGS]
        found = (self.by_source.get(lang.folder + doc.path) for lang in LANGS)
        return [d for d in found if d]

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
        doc.title = h1 if "Herald" in h1 else doc.lang.text["title"].format(h1=h1)
        doc.description = shorten(override or " ".join(description))
        doc.head = self.md.renderer.render(tokens[:3], self.md.options, {})
        doc.body = self.md.renderer.render(tokens[3:], self.md.options, {})

    def index_head(self, lang: Lang) -> str:
        h1 = lang.text["index_h1"]
        tree = f"{REPO}/tree/main/docs/{lang.folder}".rstrip("/")
        standfirst = lang.text["index_standfirst"].format(tree=tree, path=f"docs/{lang.folder}")
        return f'<h1 id="{github_slug(h1)}">{h1}</h1>\n<p class="standfirst">{standfirst}</p>\n'

    def index_body(self, lang: Lang) -> str:
        parts = []
        for group, items in NAV:
            label = lang.label(group)
            anchor = github_slug(label)
            parts.append(f'<h2 id="{anchor}"><a class="anchor" href="#{anchor}">{label}</a></h2>')
            parts.append('<dl class="doc-index">')
            for path, _ in items:
                if path is None:
                    continue
                d, english = self.entry(lang, path)
                hreflang = f' hreflang="{EN.code}"' if english else ""
                dd_lang = f' lang="{EN.code}"' if english else ""
                parts.append(
                    f'<div><dt><a href="{d.url}"{hreflang}>{html.escape(self.nav_label(lang, path))}'
                    f"</a></dt><dd{dd_lang}>{html.escape(d.description)}</dd></div>"
                )
            parts.append("</dl>")
        return "\n".join(parts) + "\n"

    def entry(self, lang: Lang, path: str) -> tuple[Doc, bool]:
        """The page a sidebar entry opens: the guide in this language, else the English one."""
        doc = self.by_source.get(lang.folder + path)
        return (doc, False) if doc else (self.by_source[path], True)

    def nav_label(self, lang: Lang, path: str | None) -> str:
        label = next(lbl for _, items in NAV for p, lbl in items if p == path)
        english = path is not None and lang.folder + path not in self.by_source
        return lang.label(label) + (lang.text["in_english"] if english else "")

    def build(self) -> list[Path]:
        known = {src for _, items in NAV for src, _ in items if src}
        found = self.found[EN.code]
        if missing := found - known:
            raise SystemExit(f"add {sorted(missing)} to NAV in scripts/build_docs.py")
        if gone := known - found:
            raise SystemExit(f"remove {sorted(gone)} from NAV in scripts/build_docs.py")
        for lang in LANGS[1:]:
            if extra := self.found[lang.code] - known:
                names = [f"docs/{lang.folder}{p}" for p in sorted(extra)]
                raise SystemExit(f"{names}: no English guide of that name in docs/")
        for docs in self.docs.values():
            for doc in docs:
                if doc.source:
                    self.render(doc)
        for lang in LANGS:
            index = self.index(lang)
            index.title = lang.text["index_title"]
            index.description = lang.text["index_description"]
            index.head, index.body = self.index_head(lang), self.index_body(lang)  # no toc

        written = []
        for lang in LANGS:
            target = self.out / lang.prefix / "docs"
            if target.exists():
                shutil.rmtree(target)
            docs = self.docs[lang.code]
            for i, doc in enumerate(docs):
                prev = docs[i - 1] if i else None
                nxt = docs[i + 1] if i + 1 < len(docs) else None
                path = target / doc.slug / "index.html" if doc.slug else target / "index.html"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(self.page(doc, prev, nxt), encoding="utf-8")
                written.append(path)
                if doc.source:  # the Markdown twin: /docs/<slug>.md
                    shutil.copyfile(DOCS / doc.source, target / f"{doc.slug}.md")
                    written.append(target / f"{doc.slug}.md")
        for src, dest in sorted(self.assets.items()):
            (self.out / dest).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, self.out / dest)
            written.append(self.out / dest)
        sitemap = self.out / "sitemap.xml"
        sitemap.write_text(self.sitemap((SITE / "sitemap.xml").read_text("utf-8")), "utf-8")
        return written

    def alternates(self, doc: Doc) -> list[tuple[str, str]]:
        """(hreflang, url) of a page and its translations, plus x-default; none if it has none."""
        pages = self.counterparts(doc)
        if len(pages) < 2:
            return []
        links = [(d.lang.code, BASE + d.url[1:]) for d in pages]
        return links + [("x-default", links[0][1])]

    def sitemap(self, xml: str) -> str:
        """The static pages of the sitemap, then one entry per docs page, with its translations."""
        prefixes = "|".join(re.escape(lang.prefix) for lang in LANGS)
        xml = re.sub(
            r"\n  <url>\n    <loc>" + re.escape(BASE) + rf"(?:{prefixes})docs/.*?</url>",
            "",
            xml,
            flags=re.S,
        )
        entries = []
        for docs in self.docs.values():
            for d in docs:
                links = "".join(
                    f'    <xhtml:link rel="alternate" hreflang="{code}" href="{url}"/>\n'
                    for code, url in self.alternates(d)
                )
                entries.append(f"  <url>\n    <loc>{BASE}{d.url[1:]}</loc>\n{links}  </url>\n")
        return xml.replace("</urlset>", "".join(entries) + "</urlset>")

    # ---------- template ----------

    def nav(self, current: Doc) -> str:
        lang = current.lang
        groups = []
        for group, items in NAV:
            links = []
            for path, _ in items:
                d, english = (self.index(lang), False) if path is None else self.entry(lang, path)
                here = ' aria-current="page"' if d is current else ""
                hreflang = f' hreflang="{EN.code}"' if english else ""
                label = html.escape(self.nav_label(lang, path))
                links.append(f'<li><a href="{d.url}"{here}{hreflang}>{label}</a></li>')
            groups.append(f"<p>{lang.label(group)}</p>\n<ul>\n{chr(10).join(links)}\n</ul>")
        return "\n".join(groups)

    def switcher(self, doc: Doc) -> str:
        """The language menu: this page in each language that has it."""
        lang = doc.lang
        items = []
        for d in self.counterparts(doc):
            current = ' aria-current="true"' if d is doc else ""
            code = d.lang.code
            items.append(
                f'          <li><a href="{d.url}" hreflang="{code}" lang="{code}"{current}>'
                f'<span class="name">{d.lang.name}</span>'
                f'<span class="code" aria-hidden="true">{code[:2].upper()}</span></a></li>'
            )
        return (
            '      <details class="lang">\n'
            f'        <summary>{GLOBE}<span class="visually-hidden">{lang.text["language"]}: </span>'
            f'<span class="code" aria-hidden="true">{lang.code[:2].upper()}</span>'
            f'<span class="name">{lang.name}</span>{CHEVRON}</summary>\n'
            f'        <ul aria-label="{lang.text["language"]}">\n'
            + "\n".join(items)
            + "\n        </ul>\n      </details>"
        )

    def page(self, doc: Doc, prev: Doc | None, nxt: Doc | None) -> str:
        lang, t = doc.lang, doc.lang.text
        url = BASE + doc.url[1:]
        title, description = html.escape(doc.title), html.escape(doc.description)
        image = f"{BASE}og/{lang.code.split('-')[0]}/docs.png"
        width, height = CARD_SIZE
        alt = html.escape(t["card_alt"])
        index = self.index(lang)
        crumbs = [("Herald", BASE + lang.prefix), (t["documentation"], BASE + index.url[1:])]
        parent = posixpath.dirname(doc.path or "")
        if (
            parent
            and doc.slug != parent
            and (up := self.by_source.get(f"{doc.lang.folder}{parent}/README.md"))
        ):
            crumbs.append((up.label, BASE + up.url[1:]))
        if doc.path:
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
        alternates = self.alternates(doc)
        hreflang = "".join(
            f'\n  <link rel="alternate" hreflang="{code}" href="{href}">'
            for code, href in alternates
        )
        locales = "".join(
            f'\n  <meta property="og:locale:alternate" content="{d.lang.locale}">'
            for d in self.counterparts(doc)
            if alternates and d is not doc
        )
        script = '\n  <script src="/copy.js" defer></script>' if doc.has_code else ""
        if doc.source:
            markdown = f"/{lang.prefix}docs/{doc.slug}.md"
            hreflang += f'\n  <link rel="alternate" type="text/markdown" href="{markdown}">'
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
                f'<nav class="toc" aria-label="{t["on_this_page"]}">\n<p>{t["on_this_page"]}</p>\n'
                "<ol>\n" + "\n".join(items) + "\n</ol>\n</nav>"
            )
        pager = []
        if prev:
            pager.append(
                f'<a class="prev" href="{prev.url}" rel="prev"><span>{t["previous"]}</span>'
                f"{html.escape(prev.label)}</a>"
            )
        if nxt:
            pager.append(
                f'<a class="next" href="{nxt.url}" rel="next"><span>{t["next"]}</span>'
                f"{html.escape(nxt.label)}</a>"
            )
        edit = (
            f'<p class="edit"><a href="{REPO}/edit/main/docs/{doc.source}">{t["edit"]}</a></p>\n'
            if doc.source
            else ""
        )
        kicker = doc.group if doc.path else t["index_kicker"]
        pages = ("", "story/", "how-it-works/", "get-started/", "docs/")
        sections = "\n".join(
            f'      <li><a href="/{lang.prefix}{page}"'
            + (' aria-current="page"' if page == "docs/" else "")
            + f">{name}</a></li>"
            for page, name in zip(pages, lang.sections, strict=True)
        )
        return f"""<!doctype html>
<html lang="{lang.code}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  <meta name="description" content="{description}">
  <link rel="canonical" href="{url}">{hreflang}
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
  <meta property="og:locale" content="{lang.locale}">{locales}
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
  <a class="skip" href="#main">{t["skip"]}</a>
  <div class="wrap">
    <div class="topline">
      <span class="edition">{t["edition"]}</span>
{self.switcher(doc)}
    </div>
    <header class="masthead">
      <a class="logo" href="/{lang.prefix}"><img src="/brand/lockup.svg" alt="Herald" width="270" height="56"></a>
    </header>
    <hr class="rules">
    <nav aria-label="{t["sections_label"]}">
      <ul class="sections">
{sections}
      </ul>
    </nav>
    <div class="docs">
      <details class="docs-menu">
        <summary>{t["all_docs"]} <span>{html.escape(doc.label)}</span></summary>
        <nav aria-label="{t["documentation"]}">
{nav}
        </nav>
      </details>
      <nav class="docs-nav" aria-label="{t["documentation"]}">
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
{edit}          <nav class="pager" aria-label="{t["pager"]}">{"".join(pager)}</nav>
        </footer>
      </main>
    </div>
    <footer class="colophon">
      <img src="/brand/mark.svg" alt="" width="40" height="40">
      <div><p>{t["license"]}</p><p>{t["privacy"]}</p></div>
      <p><a href="{REPO}">{t["source"]}</a></p>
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
    where = " and ".join(str(args.out / lang.prefix / "docs") for lang in LANGS)
    print(f"{len(written)} files under {where}, sitemap updated", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
