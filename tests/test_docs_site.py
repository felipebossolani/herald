"""The reference docs on the site (site/docs, built from docs/*.md by scripts/build_docs.py).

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

GUIDES = sorted(
    p.relative_to(ROOT / "docs").as_posix()
    for p in (ROOT / "docs").rglob("*.md")
    if p.relative_to(ROOT / "docs").parts[0] != "briefings"
)
PAGES = sorted((SITE / "docs").rglob("index.html"))
ORDER = ["/docs/"] + [
    f"/docs/{build_docs.slug_of(src)}/" for _, items in build_docs.NAV for src, _ in items if src
]
REPO = "https://github.com/felipebossolani/herald"
REBUILD = "the docs pages are stale: run `uv run python scripts/build_docs.py` and commit site/"


def url_of(page: Path) -> str:
    return "/" + page.parent.relative_to(SITE).as_posix() + "/"


def nav_links(html: str, start: str) -> list[str]:
    block = html.split(start, 1)[1].split("</nav>", 1)[0]
    return re.findall(r'<a href="([^"]+)"', block)


def ids(path: Path) -> set[str]:
    return set(re.findall(r'\bid="([^"]+)"', path.read_text(encoding="utf-8")))


def test_Should_RenderEveryGuide_When_DocsSiteIsBuilt():
    assert GUIDES and len(PAGES) == len(GUIDES) + 1  # plus the /docs/ index
    for guide in GUIDES:
        page = SITE / "docs" / build_docs.slug_of(guide) / "index.html"
        assert page.is_file(), f"no page for docs/{guide}"


def test_Should_MatchAFreshBuild_When_DocsPagesAreCommitted(tmp_path):
    build_docs.build(tmp_path)
    built = sorted(p.relative_to(tmp_path) for p in (tmp_path / "docs").rglob("*") if p.is_file())
    committed = sorted(p.relative_to(SITE) for p in (SITE / "docs").rglob("*") if p.is_file())
    assert built == committed, REBUILD
    for rel in built + [Path("sitemap.xml")]:
        assert filecmp.cmp(tmp_path / rel, SITE / rel, shallow=False), f"{rel}: {REBUILD}"


@pytest.mark.parametrize("page", PAGES, ids=url_of)
def test_Should_ListEveryPageInReadingOrder_When_DocsNavIsRead(page):
    html = page.read_text(encoding="utf-8")
    here = url_of(page)
    assert nav_links(html, '<nav class="docs-nav"') == ORDER  # sidebar
    assert nav_links(html, '<details class="docs-menu">') == ORDER  # the same, on small screens
    current = re.findall(r'<a href="([^"]+)" aria-current="page">', html)
    assert current == ["/docs/", here, here]  # section nav, sidebar, mobile menu
    i = ORDER.index(here)
    prev = re.search(r'<a class="prev" href="([^"]+)" rel="prev">', html)
    nxt = re.search(r'<a class="next" href="([^"]+)" rel="next">', html)
    assert (prev[1] if prev else None) == (ORDER[i - 1] if i else None)
    assert (nxt[1] if nxt else None) == (ORDER[i + 1] if i + 1 < len(ORDER) else None)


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
    if url_of(page) != "/docs/":
        (edit,) = re.findall(r'href="' + re.escape(REPO) + r'/edit/main/(docs/[^"]+)"', html)
        assert url_of(page) == f"/docs/{build_docs.slug_of(edit.removeprefix('docs/'))}/"


@pytest.mark.parametrize("page", PAGES, ids=url_of)
def test_Should_HaveTitleDescriptionAndCanonical_When_DocsPageIsIndexed(page):
    p = parse(page)
    url = BASE + url_of(page).lstrip("/")
    assert p.lang == "en"
    assert 0 < len(p.title) <= 60, p.title
    description = p.meta.get("description", "")
    assert 50 < len(description) <= 155, description
    assert [u for tag, rel, u in p.links if rel == "canonical"] == [url]
    assert p.meta["og:url"] == url and p.meta["og:locale"] == "en_US"
    assert (p.meta["og:title"], p.meta["og:description"]) == (p.title, description)
    assert p.meta["twitter:title"] == p.title
    assert p.meta["twitter:description"] == description
    card = SITE / "og" / "en" / "docs.png"  # one card for the docs, made by scripts/og-cards.sh
    assert p.meta["og:image"] == p.meta["twitter:image"] == BASE + "og/en/docs.png"
    assert struct.unpack(">II", card.read_bytes()[16:24]) == (1200, 630)
    assert (p.meta["og:image:width"], p.meta["og:image:height"]) == ("1200", "630")
    assert "Herald documentation" in p.meta["og:image:alt"]  # the alt reads the card
    assert p.meta["twitter:image:alt"] == p.meta["og:image:alt"]
    (block,) = p.json_ld
    data = json.loads(block)
    assert data["@type"] == "BreadcrumbList"
    items = data["itemListElement"]
    assert [i["position"] for i in items] == list(range(1, len(items) + 1))
    assert items[0]["item"] == BASE and items[1]["item"] == BASE + "docs/"
    assert items[-1]["item"] == url and all(i["name"].strip() for i in items)


def test_Should_GiveEveryDocsPageItsOwnTitleAndDescription_When_SiteIsIndexed():
    pages = [parse(page) for page in PAGES] + [parse(page_file(*key)) for key in ALL]
    assert len({p.title for p in pages}) == len(pages)
    assert len({p.meta["description"] for p in pages}) == len(pages)


@pytest.mark.parametrize("page", PAGES, ids=url_of)
def test_Should_OfferEnglishOnly_When_DocsLanguageMenuIsOpened(page):
    p = parse(page)
    assert p.switch == {"en": url_of(page)}
    assert not p.hreflang and not p.locale_alternates  # no translation to point at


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
    assert resolve(source, docs) == (SITE / "docs" / "index.html").resolve()
    assert f'href="{docs}" hreflang="en"' in block or lang == "en"  # English-only target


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
