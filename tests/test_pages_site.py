"""The GitHub Pages site under site/: every language, working links, metadata, no tracking."""

import hashlib
import json
import re
import struct
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

import pytest

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
BRAND = ROOT / "docs" / "brand"  # copied to brand/ in the Pages artifact by pages.yml
PAGES = ["", "story/", "how-it-works/", "get-started/"]
BASE = "https://herald.day/"
LANGS = {"en": "", "pt-BR": "pt/", "es": "es/", "fr": "fr/", "it": "it/", "de": "de/"}
LOCALES = {
    "en": "en_US",
    "pt-BR": "pt_BR",
    "es": "es_ES",
    "fr": "fr_FR",
    "it": "it_IT",
    "de": "de_DE",
}
TRACKERS = [
    "google-analytics.com",
    "googletagmanager.com",
    "doubleclick.net",
    "fonts.googleapis.com",
    "fonts.gstatic.com",
    "facebook.net",
    "connect.facebook",
    "hotjar",
    "plausible.io",
    "segment.com",
    "segment.io",
    "mixpanel",
    "clarity.ms",
    "cloudflareinsights",
    "umami",
    "matomo",
    "posthog",
]


class Page(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.lang = ""
        self.title = ""  # the document title; inline SVGs have <title>s of their own
        self.meta: dict[str, str] = {}
        self.meta_keys: list[str] = []  # every <meta property|name>, to catch duplicates
        self.locale_alternates: list[str] = []
        self.hreflang: dict[str, str] = {}  # <link rel="alternate" hreflang> -> href
        self.links: list[tuple[str, str, str]] = []  # (tag, rel, url)
        self.switch: dict[str, str] = {}  # hreflang -> href inside details.lang
        self.scripts: list[tuple[str, str]] = []  # (src, type) of each <script>
        self.json_ld: list[str] = []  # body of each <script type="application/ld+json">
        self.headings: list[str] = []  # h1..h6 in document order
        self.h1 = ""
        self.images: list[dict[str, str | None]] = []
        self.code_blocks = 0
        self._in_head = False
        self._in_title = False
        self._in_switch = False
        self._in_json_ld = False
        self._in_h1 = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang", "")
        elif tag == "head":
            self._in_head = True
        elif tag == "title":
            self._in_title = self._in_head
        elif tag == "meta":
            key = a.get("property") or a.get("name")
            if key:
                self.meta_keys.append(key)
            if key == "og:locale:alternate":
                self.locale_alternates.append(a.get("content", ""))
            elif key:
                self.meta[key] = a.get("content", "")
        elif tag == "link" and a.get("rel") == "alternate" and a.get("hreflang"):
            self.hreflang[a["hreflang"]] = a.get("href", "")
        elif tag == "details" and "lang" in a.get("class", "").split():
            self._in_switch = True
        elif tag == "script":
            self.scripts.append((a.get("src") or "", a.get("type") or ""))
            if a.get("type") == "application/ld+json":
                self._in_json_ld = True
                self.json_ld.append("")
        elif tag == "pre":
            self.code_blocks += 1
        elif tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self.headings.append(tag)
            self._in_h1 = tag == "h1"
        elif tag == "img":
            self.images.append(a)
        if tag == "a" and self._in_switch and a.get("hreflang"):
            self.switch[a["hreflang"]] = a["href"]
        for attr in ("href", "src"):
            if a.get(attr):
                self.links.append((tag, a.get("rel") or "", a[attr]))

    def handle_endtag(self, tag):
        if tag == "head":
            self._in_head = False
        elif tag == "title":
            self._in_title = False
        elif tag == "details":
            self._in_switch = False
        elif tag == "script":
            self._in_json_ld = False
        elif tag == "h1":
            self._in_h1 = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self._in_h1:
            self.h1 += data
        if self._in_json_ld:
            self.json_ld[-1] += data


def parse(path: Path) -> Page:
    p = Page()
    p.feed(path.read_text(encoding="utf-8"))
    return p


def page_file(lang: str, page: str) -> Path:
    return SITE / LANGS[lang] / page / "index.html"


def resolve(source: Path, url: str) -> Path:
    path = urlsplit(url).path
    base = SITE if path.startswith("/") else source.parent  # root-relative, as in 404.html
    target = (base / path.lstrip("/")).resolve()
    rel = target.relative_to(SITE.resolve()) if target.is_relative_to(SITE.resolve()) else None
    if rel is not None and rel.parts and rel.parts[0] == "brand":
        target = BRAND.joinpath(*rel.parts[1:])
    return target / "index.html" if url.endswith("/") or target.is_dir() else target


# the sample briefing exists in the languages the run was written in
SAMPLE, SAMPLE_LANGS = "sample/", ["en", "pt-BR"]
ALL = [(lang, page) for lang in LANGS for page in PAGES]
ALL += [(lang, SAMPLE) for lang in SAMPLE_LANGS]


def langs_of(page: str) -> list[str]:
    return [lang for lang, other in ALL if other == page]


@pytest.mark.parametrize(("lang", "page"), ALL)
def test_Should_ExistInEveryLanguage_When_SiteIsBuilt(lang, page):
    assert page_file(lang, page).is_file()
    assert parse(page_file(lang, page)).lang == lang


@pytest.mark.parametrize(("lang", "page"), ALL)
def test_Should_FitInSearchResults_When_TitleAndDescriptionAreShown(lang, page):
    p = parse(page_file(lang, page))
    assert 0 < len(p.title) <= 60, p.title
    assert 50 < len(p.meta.get("description", "")) <= 155, p.meta.get("description")


def test_Should_GiveEveryPageItsOwnTitleAndDescription_When_SiteIsIndexed():
    pages = [parse(page_file(lang, page)) for lang, page in ALL]
    assert len({p.title for p in pages}) == len(ALL)
    assert len({p.meta["description"] for p in pages}) == len(ALL)


@pytest.mark.parametrize(("lang", "page"), ALL)
def test_Should_HaveTitleDescriptionAndOpenGraph_When_PageIsShared(lang, page):
    p = parse(page_file(lang, page))
    for key in ("og:title", "og:description", "og:url", "og:image", "og:type", "og:locale"):
        assert p.meta.get(key), key
    assert (p.meta["og:title"], p.meta["og:description"]) == (p.title, p.meta["description"])
    assert p.meta["og:url"] == BASE + LANGS[lang] + page
    assert p.meta["og:locale"] == LOCALES[lang]
    assert sorted(p.locale_alternates) == sorted(LOCALES[k] for k in langs_of(page) if k != lang)
    image = p.meta["og:image"]
    assert image.startswith(BASE) and (SITE / image.removeprefix(BASE)).is_file()
    assert (p.meta["og:image:width"], p.meta["og:image:height"]) == ("1200", "630")
    assert p.meta["og:image:type"] == "image/png"
    assert p.meta["og:image:alt"].strip()
    assert p.meta["twitter:card"] == "summary_large_image"
    assert p.meta["twitter:title"] == p.meta["og:title"]
    assert p.meta["twitter:description"] == p.meta["og:description"]
    assert p.meta["twitter:image"] == image
    assert p.meta["twitter:image:alt"] == p.meta["og:image:alt"]
    duplicates = {k for k in p.meta_keys if k != "og:locale:alternate" and p.meta_keys.count(k) > 1}
    assert not duplicates


OG_CARDS = SITE / "og"  # scripts/og-cards.sh: one card per page and language
OG_CARD_MAX_BYTES = 150_000


def card_file(lang: str, page: str) -> Path:
    return OG_CARDS / lang.split("-")[0] / f"{page.strip('/') or 'home'}.png"


@pytest.mark.parametrize(("lang", "page"), ALL)
def test_Should_ShowItsOwnCard_When_PageIsShared(lang, page):
    p = parse(page_file(lang, page))
    card = card_file(lang, page)
    assert p.meta["og:image"] == BASE + card.relative_to(SITE).as_posix()
    assert p.meta["twitter:image"] == p.meta["og:image"]
    data = card.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR"
    assert struct.unpack(">II", data[16:24]) == (1200, 630)
    assert len(data) < OG_CARD_MAX_BYTES
    assert p.h1.strip() in p.meta["og:image:alt"], "the alt reads the card's headline"


def test_Should_GiveEveryPageAndLanguageADifferentCard_When_SiteIsShared():
    pages = {(lang, page): parse(page_file(lang, page)) for lang, page in ALL}
    assert len({p.meta["og:image"] for p in pages.values()}) == len(ALL)
    digests = {hashlib.sha256(card_file(lang, page).read_bytes()).digest() for lang, page in ALL}
    assert len(digests) == len(ALL)
    for page in [*PAGES, SAMPLE]:  # one alt per language, not the English one everywhere
        langs = langs_of(page)
        assert len({pages[lang, page].meta["og:image:alt"] for lang in langs}) == len(langs)
    docs = {OG_CARDS / "en" / "docs.png", OG_CARDS / "pt" / "docs.png"}  # see test_docs_site.py
    assert {card_file(lang, page) for lang, page in ALL} | docs == set(OG_CARDS.rglob("*.png"))


def test_Should_OfferNoShareCard_When_PageIsNotFound():
    keys = parse(SITE / "404.html").meta_keys
    assert not [k for k in keys if k.startswith(("og:", "twitter:"))]


@pytest.mark.parametrize(("lang", "page"), ALL)
def test_Should_DescribeTheSiteAsStructuredData_When_SearchEngineReadsThePage(lang, page):
    url = BASE + LANGS[lang] + page
    (block,) = parse(page_file(lang, page)).json_ld
    data = json.loads(block)
    assert data["@context"] == "https://schema.org"
    if page:  # inner pages: Herald > this page
        assert data["@type"] == "BreadcrumbList"
        items = data["itemListElement"]
        assert [i["position"] for i in items] == [1, 2]
        assert [i["item"] for i in items] == [BASE + LANGS[lang], url]
        assert all(i["name"].strip() for i in items)
        return
    nodes = {}
    for node in data["@graph"]:
        kinds = [node["@type"]] if isinstance(node["@type"], str) else node["@type"]
        nodes.update(dict.fromkeys(kinds, node))
    assert nodes["WebSite"]["url"] == BASE
    app = nodes["SoftwareApplication"]
    assert (app["name"], app["url"]) == ("Herald", url)
    assert app["offers"]["price"] == "0"
    assert app["license"] == "https://opensource.org/licenses/MIT"
    assert app["codeRepository"] == "https://github.com/felipebossolani/herald"
    assert app["inLanguage"] == list(LANGS)
    assert app["description"] == parse(page_file(lang, page)).meta["description"]
    assert app["image"] == parse(page_file(lang, page)).meta["og:image"]
    assert nodes["Person"]["name"] == "Felipe Bossolani"


@pytest.mark.parametrize(
    "source", sorted(SITE.rglob("*.html")), ids=lambda s: str(s.relative_to(SITE))
)
def test_Should_HaveOneH1AndSizedDescribedImages_When_PageIsRendered(source):
    p = parse(source)
    assert p.headings.count("h1") == 1 and p.headings[0] == "h1"
    levels = [int(h[1]) for h in p.headings]
    assert all(b <= a + 1 for a, b in zip(levels, levels[1:], strict=False)), levels
    for img in p.images:
        assert img.get("alt") is not None and img.get("width") and img.get("height"), img


@pytest.mark.parametrize(("lang", "page"), ALL)
def test_Should_ListEveryLanguageAsAlternate_When_SearchEngineReadsThePage(lang, page):
    p = parse(page_file(lang, page))
    expected = {other: BASE + LANGS[other] + page for other in langs_of(page)}
    expected["x-default"] = BASE + page
    assert p.hreflang == expected
    canonical = [url for tag, rel, url in p.links if tag == "link" and rel == "canonical"]
    assert canonical == [BASE + LANGS[lang] + page]


@pytest.mark.parametrize(("lang", "page"), ALL)
def test_Should_KeepTheCodeBlocksOfTheEnglishPage_When_PageIsTranslated(lang, page):
    def blocks(path: Path) -> list[str]:
        text = path.read_text(encoding="utf-8")
        return [part.split("</pre>")[0] for part in text.split("<pre>")[1:]]

    assert blocks(page_file(lang, page)) == blocks(page_file("en", page))


@pytest.mark.parametrize(("lang", "page"), ALL)
def test_Should_SwitchToTheSamePageInTheOtherLanguage_When_LanguageLinkIsFollowed(lang, page):
    source = page_file(lang, page)
    switch = parse(source).switch
    assert set(switch) == set(langs_of(page))
    for other in switch:
        assert resolve(source, switch[other]) == page_file(other, page).resolve()


SWITCH_LINK = re.compile(
    r'<a href="[^"]*" hreflang="(?P<hreflang>[^"]+)" lang="(?P<lang>[^"]+)"(?P<current> aria-current="true")?>'
    r'<span class="name">(?P<name>[^<]+)</span>'
    r'<span class="code" aria-hidden="true">(?P<code>[A-Z]{2})</span></a>'
)
SWITCH_SUMMARY = re.compile(
    r'<summary><svg class="globe"[^>]* aria-hidden="true"[^>]*>.*?</svg>'
    r'<span class="visually-hidden">(?P<label>[^<]+): </span>'
    r'<span class="code" aria-hidden="true">(?P<code>[A-Z]{2})</span>'
    r'<span class="name">(?P<name>[^<]+)</span>'
    r'<svg class="chevron"[^>]* aria-hidden="true"[^>]*>.*?</svg></summary>'
)


@pytest.mark.parametrize(("lang", "page"), ALL)
def test_Should_OpenAMenuOfEveryLanguage_When_LanguageSummaryIsActivated(lang, page):
    html = page_file(lang, page).read_text(encoding="utf-8")
    block = html.split('<details class="lang">', 1)[1].split("</details>", 1)[0]
    summary = SWITCH_SUMMARY.search(block)
    assert summary, "summary names the current language and hides its icons"
    assert f'<ul aria-label="{summary["label"]}">' in block
    links = list(SWITCH_LINK.finditer(block))
    (current,) = [m for m in links if m["current"]]
    assert (summary["code"], summary["name"]) == (current["code"], current["name"])
    assert [m["hreflang"] for m in links] == langs_of(page)
    for m in links:
        assert m["lang"] == m["hreflang"]
        assert m["code"] == m["hreflang"][:2].upper()
        assert m["name"].strip()
        assert bool(m["current"]) == (m["hreflang"] == lang)


@pytest.mark.parametrize(("lang", "page"), ALL)
def test_Should_ResolveEveryInternalLink_When_PageIsServed(lang, page):
    source = page_file(lang, page)
    for _, _, url in parse(source).links:
        parts = urlsplit(url)
        if parts.scheme or url.startswith("#"):
            continue
        assert resolve(source, url).is_file(), f"{source.relative_to(SITE)}: {url}"


def test_Should_LoadNothingFromOtherHosts_When_PageIsOpened():
    for source in sorted(SITE.rglob("*.html")):
        p = parse(source)
        for src, kind in p.scripts:  # the only JavaScript is the local copy button
            if not src and kind == "application/ld+json":  # structured data, not code
                continue
            assert src and resolve(source, src) == (SITE / "copy.js").resolve(), (
                f"{source}: {src!r} {kind!r}"
            )
        for tag, rel, url in p.links:
            if tag != "a" and rel not in {"canonical", "alternate"}:  # loaded: local only
                assert not urlsplit(url).scheme, f"{source}: {url}"


def test_Should_ContainNoTrackerHosts_When_AnyFileIsScanned():
    for source in sorted(SITE.rglob("*")):
        if source.suffix not in {".html", ".css", ".js"}:
            continue
        text = source.read_text(encoding="utf-8").lower()
        for host in TRACKERS:
            assert host not in text, f"{source}: {host}"
        assert "document.cookie" not in text and "localstorage" not in text


def test_Should_OfferACopyButton_When_PageHasACodeBlock():
    script = (SITE / "copy.js").read_text(encoding="utf-8")
    assert "navigator.clipboard" in script and "fetch(" not in script
    for lang in LANGS:  # a localized label for every site language
        assert f"  {lang.split('-')[0]}: [" in script, lang
    pages = [parse(source) for source in sorted(SITE.rglob("*.html"))]
    assert any(p.code_blocks for p in pages)
    for source, p in zip(sorted(SITE.rglob("*.html")), pages, strict=True):
        if p.code_blocks:
            assert p.scripts, f"{source}: code block without copy.js"


@pytest.mark.parametrize("lang", LANGS)
def test_Should_LinkTheSampleBriefing_When_HomePageIsRead(lang):
    """In the page's language when there is one, else the English one, marked as English."""
    source = page_file(lang, "")
    target = page_file(lang if lang in SAMPLE_LANGS else "en", SAMPLE)
    links = [
        tag
        for tag, url in re.findall(r'(<a [^>]*href="([^"]+)"[^>]*>)', source.read_text("utf-8"))
        if not urlsplit(url).scheme and resolve(source, url) == target.resolve()
    ]
    assert len(links) == 2, "the first screen and the sample section"
    assert all(('hreflang="en"' in tag) == (lang not in SAMPLE_LANGS) for tag in links)


def test_Should_ShowTheSameStoriesWithTheirSources_When_SampleIsReadInEitherLanguage():
    pages = [page_file(lang, SAMPLE).read_text(encoding="utf-8") for lang in SAMPLE_LANGS]
    shown = []
    for text in pages:
        stories = text.split('<div class="story">')[1:]
        assert stories and all('<p class="src">' in s and 'href="http' in s for s in stories)
        shown.append([re.findall(r'href="(http[^"]+)"', s.split("</div>")[0]) for s in stories])
        assert "<img" not in text.split('<article class="sheet')[1].split("</article>")[0]
    assert shown[0] == shown[1]


SITEMAP = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9", "x": "http://www.w3.org/1999/xhtml"}


def test_Should_ListEveryPageWithItsAlternates_When_SitemapIsRead():
    urls = ET.parse(SITE / "sitemap.xml").getroot().findall("s:url", SITEMAP)
    by_loc = {u.findtext("s:loc", namespaces=SITEMAP): u for u in urls}
    assert len(by_loc) == len(urls)
    docs = {  # the reference docs and their Portuguese translation, built by scripts/build_docs.py
        BASE + p.parent.relative_to(SITE).as_posix() + "/": p
        for root in (SITE / "docs", SITE / "pt" / "docs")
        for p in root.rglob("index.html")
    }
    assert set(by_loc) == {BASE + LANGS[lang] + page for lang, page in ALL} | set(docs)
    for url, page in docs.items():  # a pair lists both languages; an English-only page none
        links = by_loc[url].findall("x:link", SITEMAP)
        alternates = {link.get("hreflang"): link.get("href") for link in links}
        assert alternates == parse(page).hreflang, url
    for lang, page in ALL:
        links = by_loc[BASE + LANGS[lang] + page].findall("x:link", SITEMAP)
        assert all(link.get("rel") == "alternate" for link in links)
        alternates = {link.get("hreflang"): link.get("href") for link in links}
        assert alternates == parse(page_file(lang, page)).hreflang


def test_Should_AllowCrawlingAndPointAtTheSitemap_When_RobotsTxtIsRead():
    lines = (SITE / "robots.txt").read_text(encoding="utf-8").splitlines()
    assert "User-agent: *" in lines and "Allow: /" in lines
    assert all(line.strip() == "Disallow:" for line in lines if line.startswith("Disallow"))
    assert f"Sitemap: {BASE}sitemap.xml" in lines


def test_Should_PointAtExistingIcons_When_ManifestIsRead():
    manifest = json.loads((SITE / "site.webmanifest").read_text(encoding="utf-8"))
    assert manifest["name"] == "Herald" and manifest["start_url"] == "/"
    sizes = {icon["sizes"] for icon in manifest["icons"]}
    assert {"192x192", "512x512"} <= sizes
    for icon in manifest["icons"]:
        assert resolve(SITE / "site.webmanifest", icon["src"]).is_file(), icon["src"]
    for name in ("favicon.ico", "favicon-32.png", "apple-touch-icon.png"):
        assert (SITE / name).is_file(), name


def test_Should_OfferEveryLanguageHome_When_PageIsNotFound():
    source = SITE / "404.html"
    p = parse(source)
    assert p.meta["robots"] == "noindex"
    assert not [url for tag, rel, url in p.links if rel in {"canonical", "alternate"}]
    homes = {url for tag, _, url in p.links if tag == "a" and url.startswith("/")}
    assert homes == {"/" + LANGS[lang] for lang in LANGS}
    for _, _, url in p.links:  # served at any depth, so every local link is root-relative
        if not urlsplit(url).scheme and not url.startswith("#"):
            assert url.startswith("/") and resolve(source, url).is_file(), url
