"""The reference docs on the site, built from docs/**/*.md by scripts/build_docs.py: the English
guides in site/docs and their Brazilian Portuguese translation (docs/pt-BR) in site/pt/docs.

The rest of the site checks in test_pages_site.py run over these pages too: one h1, sized
images, no script but copy.js and JSON-LD, nothing loaded from other hosts, no trackers.
"""

from __future__ import annotations

import filecmp
import importlib.util
import json
import re
import struct
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pytest

from tests.test_pages_site import ALL, BASE, SITE, page_file, parse, resolve

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("build_docs", ROOT / "scripts" / "build_docs.py")
assert _spec and _spec.loader
build_docs = importlib.util.module_from_spec(_spec)
sys.modules["build_docs"] = build_docs  # dataclasses look their module up
_spec.loader.exec_module(build_docs)

LANGS = build_docs.LANGS
EN, PT = build_docs.EN, build_docs.PT
GUIDES = {lang.code: sorted(build_docs.guides(lang)) for lang in LANGS}
PAGES = sorted(p for lang in LANGS for p in (SITE / lang.prefix / "docs").rglob("index.html"))
NAV = [path for _, items in build_docs.NAV for path, _ in items if path]
REPO = "https://github.com/felipebossolani/herald"
REBUILD = "the docs pages are stale: run `uv run python scripts/build_docs.py` and commit site/"


def url_of(page: Path) -> str:
    return "/" + page.parent.relative_to(SITE).as_posix() + "/"


def lang_of(page: Path) -> build_docs.Lang:
    return next(
        lang for lang in reversed(LANGS) if page.is_relative_to(SITE / lang.prefix / "docs")
    )


def doc_url(lang: build_docs.Lang, path: str | None) -> str:
    return f"/{lang.prefix}docs/{build_docs.slug_of(path)}/" if path else f"/{lang.prefix}docs/"


def twin(page: Path, lang: build_docs.Lang) -> str:
    """The URL of the same page in another language (it may not exist)."""
    return "/" + lang.prefix + url_of(page).removeprefix("/" + lang_of(page).prefix)


def sidebar(lang: build_docs.Lang) -> list[str]:
    """The sidebar of a language: its own guide, or the English one where it has none."""
    return [doc_url(lang, None)] + [
        doc_url(lang if path in GUIDES[lang.code] else EN, path) for path in NAV
    ]


def reading(lang: build_docs.Lang) -> list[str]:
    """Previous/next order: the pages of that language only."""
    return [doc_url(lang, None)] + [doc_url(lang, p) for p in NAV if p in GUIDES[lang.code]]


def nav_links(html: str, start: str) -> list[str]:
    block = html.split(start, 1)[1].split("</nav>", 1)[0]
    return re.findall(r'<a href="([^"]+)"', block)


def ids(path: Path) -> set[str]:
    return set(re.findall(r'\bid="([^"]+)"', path.read_text(encoding="utf-8")))


@pytest.mark.parametrize("lang", LANGS, ids=lambda lang: lang.code)
def test_Should_RenderEveryGuide_When_DocsSiteIsBuilt(lang):
    pages = [p for p in PAGES if lang_of(p) is lang]
    assert GUIDES[EN.code] and len(pages) == len(GUIDES[lang.code]) + 1  # plus the index
    for guide in GUIDES[lang.code]:
        page = SITE / lang.prefix / "docs" / build_docs.slug_of(guide) / "index.html"
        assert page.is_file(), f"no page for docs/{lang.folder}{guide}"


@pytest.mark.parametrize("lang", LANGS, ids=lambda lang: lang.code)
def test_Should_ServeTheMarkdownNextToThePage_When_AnAgentAsksForDocsPageMd(lang):
    for guide in GUIDES[lang.code]:
        slug = build_docs.slug_of(guide)
        twin = SITE / lang.prefix / "docs" / f"{slug}.md"
        assert twin.is_file(), f"no /{lang.prefix}docs/{slug}.md"
        assert twin.read_bytes() == (ROOT / "docs" / lang.folder / guide).read_bytes()
        page = (SITE / lang.prefix / "docs" / slug / "index.html").read_text(encoding="utf-8")
        link = f'<link rel="alternate" type="text/markdown" href="/{lang.prefix}docs/{slug}.md">'
        assert link in page


def test_Should_MatchAFreshBuild_When_DocsPagesAreCommitted(tmp_path):
    build_docs.build(tmp_path)

    def files(root: Path) -> list[Path]:
        trees = [root / lang.prefix / "docs" for lang in LANGS]
        return sorted(p.relative_to(root) for tree in trees for p in tree.rglob("*") if p.is_file())

    built = files(tmp_path)
    assert built == files(SITE), REBUILD
    for rel in built + [Path("sitemap.xml")]:
        assert filecmp.cmp(tmp_path / rel, SITE / rel, shallow=False), f"{rel}: {REBUILD}"


@pytest.mark.parametrize("page", PAGES, ids=url_of)
def test_Should_ListEveryPageInReadingOrder_When_DocsNavIsRead(page):
    html = page.read_text(encoding="utf-8")
    lang, here = lang_of(page), url_of(page)
    assert nav_links(html, '<nav class="docs-nav"') == sidebar(lang)
    assert nav_links(html, '<details class="docs-menu">') == sidebar(lang)  # on small screens
    current = re.findall(r'<a href="([^"]+)" aria-current="page">', html)
    assert current == [doc_url(lang, None), here, here]  # section nav, sidebar, mobile menu
    order = reading(lang)
    i = order.index(here)
    prev = re.search(r'<a class="prev" href="([^"]+)" rel="prev">', html)
    nxt = re.search(r'<a class="next" href="([^"]+)" rel="next">', html)
    assert (prev[1] if prev else None) == (order[i - 1] if i else None)
    assert (nxt[1] if nxt else None) == (order[i + 1] if i + 1 < len(order) else None)


@pytest.mark.parametrize("page", [p for p in PAGES if lang_of(p) is not EN], ids=url_of)
def test_Should_MarkTheEnglishGuide_When_SidebarLinksAnUntranslatedGuide(page):
    html = page.read_text(encoding="utf-8")
    lang = lang_of(page)
    block = html.split('<nav class="docs-nav"', 1)[1].split("</nav>", 1)[0]
    for url, attrs, label in re.findall(r'<a href="([^"]+)"([^>]*)>([^<]+)</a>', block):
        english = not url.startswith(f"/{lang.prefix}")
        assert english == ('hreflang="en"' in attrs), url
        assert english == label.endswith(lang.text["in_english"]), label


@pytest.mark.parametrize("page", PAGES, ids=url_of)
def test_Should_ResolveEveryLinkAndAnchor_When_DocsPageIsServed(page):
    own = ids(page)
    for _, _, url in parse(page).links:
        parts = urlsplit(url)
        if parts.scheme:
            continue
        fragment = unquote(parts.fragment)
        if not parts.path:
            assert fragment in own, f"{url_of(page)}: no #{fragment}"
            continue
        target = resolve(page, url)
        assert target.is_file(), f"{url_of(page)}: {url}"
        if fragment:
            assert fragment in ids(target), f"{url_of(page)}: {url}"


@pytest.mark.parametrize("page", PAGES, ids=url_of)
def test_Should_LinkTheRepositoryOnlyToExistingFiles_When_DocsPageLinksGitHub(page):
    html = page.read_text(encoding="utf-8")
    for kind, path in re.findall(re.escape(REPO) + r'/(blob|tree|edit)/main/([^"#?]+)', html):
        target = ROOT / path
        assert target.is_dir() if kind == "tree" else target.is_file(), f"{kind}/{path}"
    lang = lang_of(page)
    if url_of(page) != doc_url(lang, None):
        (edit,) = re.findall(r'href="' + re.escape(REPO) + r'/edit/main/(docs/[^"]+)"', html)
        source = edit.removeprefix(f"docs/{lang.folder}")
        assert edit == f"docs/{lang.folder}{source}"  # the file in this language
        assert url_of(page) == doc_url(lang, source)


@pytest.mark.parametrize("page", PAGES, ids=url_of)
def test_Should_HaveTitleDescriptionAndCanonical_When_DocsPageIsIndexed(page):
    p = parse(page)
    lang = lang_of(page)
    url = BASE + url_of(page).lstrip("/")
    assert p.lang == lang.code
    assert 0 < len(p.title) <= 60, p.title
    description = p.meta.get("description", "")
    assert 50 < len(description) <= 155, description
    assert [u for tag, rel, u in p.links if rel == "canonical"] == [url]
    assert p.meta["og:url"] == url and p.meta["og:locale"] == lang.locale
    assert (p.meta["og:title"], p.meta["og:description"]) == (p.title, description)
    assert p.meta["twitter:title"] == p.title
    assert p.meta["twitter:description"] == description
    # one card per language for all its guides, made by scripts/og-cards.sh from its index
    card = SITE / "og" / lang.code.split("-")[0] / "docs.png"
    assert p.meta["og:image"] == p.meta["twitter:image"] == BASE + card.relative_to(SITE).as_posix()
    assert struct.unpack(">II", card.read_bytes()[16:24]) == (1200, 630)
    assert (p.meta["og:image:width"], p.meta["og:image:height"]) == ("1200", "630")
    assert lang.text["index_h1"] in p.meta["og:image:alt"]  # the alt reads the card
    assert p.meta["twitter:image:alt"] == p.meta["og:image:alt"]
    (block,) = p.json_ld
    data = json.loads(block)
    assert data["@type"] == "BreadcrumbList"
    items = data["itemListElement"]
    assert [i["position"] for i in items] == list(range(1, len(items) + 1))
    assert items[0]["item"] == BASE + lang.prefix
    assert items[1]["item"] == BASE + doc_url(lang, None).lstrip("/")
    assert items[-1]["item"] == url and all(i["name"].strip() for i in items)


def test_Should_GiveEveryDocsPageItsOwnTitleAndDescription_When_SiteIsIndexed():
    pages = [parse(page) for page in PAGES] + [parse(page_file(*key)) for key in ALL]
    assert len({p.title for p in pages}) == len(pages)
    assert len({p.meta["description"] for p in pages}) == len(pages)


@pytest.mark.parametrize("page", PAGES, ids=url_of)
def test_Should_OfferTheSamePageInTheOtherLanguage_When_DocsLanguageMenuIsOpened(page):
    p = parse(page)
    here = lang_of(page)
    pair = {
        lang.code: twin(page, lang) for lang in LANGS if (resolve(page, twin(page, lang))).is_file()
    }
    assert p.switch == pair
    for url in pair.values():
        assert resolve(page, url).is_file()
    if len(pair) == 1:  # an English-only page, such as the sources report
        assert not p.hreflang and not p.locale_alternates
        return
    expected = {code: BASE + url.lstrip("/") for code, url in pair.items()}
    assert p.hreflang == expected | {"x-default": expected[EN.code]}
    assert p.locale_alternates == [lang.locale for lang in LANGS if lang is not here]


def test_Should_TranslateTheDocsIndex_When_PortugueseDocsAreBuilt():
    for lang in LANGS:
        p = parse(SITE / lang.prefix / "docs" / "index.html")
        assert p.h1 == lang.text["index_h1"]
        assert p.switch == {other.code: doc_url(other, None) for other in LANGS}


@pytest.mark.parametrize("page", PAGES, ids=url_of)
def test_Should_OfferACopyButton_When_DocsPageHasACodeBlock(page):
    p = parse(page)
    assert bool(p.code_blocks) == (("/copy.js", "") in p.scripts)
    html = page.read_text(encoding="utf-8")
    assert html.count("<pre>") == html.count("<pre><code")  # copy.js targets pre > code


def test_Should_ListEveryDocsPage_When_SitemapIsRead():
    sitemap = (SITE / "sitemap.xml").read_text(encoding="utf-8")
    for page in PAGES:
        assert f"<loc>{BASE}{url_of(page).lstrip('/')}</loc>" in sitemap


@pytest.mark.parametrize(("lang", "page"), ALL)
def test_Should_LinkTheDocs_When_SiteSectionNavIsRead(lang, page):
    source = page_file(lang, page)
    html = source.read_text(encoding="utf-8")
    block = html.split('<ul class="sections">', 1)[1].split("</ul>", 1)[0]
    (docs,) = [url for url in re.findall(r'href="([^"]+)"', block) if url.endswith("docs/")]
    translated = next((d for d in LANGS if d.code == lang), EN)  # the docs in that language
    assert resolve(source, docs) == (SITE / translated.prefix / "docs" / "index.html").resolve()
    english_only = translated is EN and lang != "en"
    assert (f'href="{docs}" hreflang="en"' in block) == english_only


@pytest.mark.parametrize(
    ("link", "source", "expected"),
    [
        (
            "configuration.md#output-languages",
            "channels.md",
            "/docs/configuration/#output-languages",
        ),
        ("#categories", "configuration.md", "#categories"),
        ("integrations/", "getting-started.md", "/docs/integrations/"),
        ("README.md#common-ground", "integrations/n8n.md", "/docs/integrations/#common-ground"),
        ("../webhooks.md", "integrations/n8n.md", "/docs/webhooks/"),
        (
            "../CONTRIBUTING.md#secrets-in-tests",
            "development.md",
            f"{REPO}/blob/main/CONTRIBUTING.md#secrets-in-tests",
        ),
        (
            "schemas/herald-event-v1.json",
            "webhooks.md",
            f"{REPO}/blob/main/docs/schemas/herald-event-v1.json",
        ),
        ("mark.svg", "brand/README.md", "/brand/mark.svg"),
        ("../../site/social-card.png", "brand/README.md", "/social-card.png"),
        ("https://herald.day/", "privacy.md", "https://herald.day/"),
        # from docs/pt-BR/: the Portuguese guide, or the English one when the link leaves pt-BR/
        (
            "configuration.md#categorias",
            "pt-BR/getting-started.md",
            "/pt/docs/configuration/#categorias",
        ),
        ("../sources-report.md", "pt-BR/sources.md", "/docs/sources-report/"),
        ("../../brand/mark.svg", "pt-BR/brand/README.md", "/brand/mark.svg"),
        (
            "../../README.pt-BR.md",
            "pt-BR/getting-started.md",
            f"{REPO}/blob/main/README.pt-BR.md",
        ),
        (
            "../schemas/herald-event-v1.json",
            "pt-BR/webhooks.md",
            f"{REPO}/blob/main/docs/schemas/herald-event-v1.json",
        ),
    ],
)
def test_Should_PointAtTheSiteOrGitHub_When_DocsLinkIsRewritten(link, source, expected):
    assert build_docs.Builder(SITE).link(link, source) == expected


def test_Should_FailTheBuild_When_DocsLinkIsBroken():
    with pytest.raises(SystemExit, match="broken link"):
        build_docs.Builder(SITE).link("no-such-guide.md", "configuration.md")


@pytest.mark.parametrize(
    ("heading", "anchor"),
    [
        (
            "Using a Claude or ChatGPT subscription (claude-code, codex)",
            "using-a-claude-or-chatgpt-subscription-claude-code-codex",
        ),
        ("`config.json` reference", "configjson-reference"),
        ("Começo rápido", "começo-rápido"),
    ],
)
def test_Should_UseGitHubAnchors_When_HeadingIsRendered(heading, anchor):
    assert build_docs.github_slug(heading.replace("`", "")) == anchor
