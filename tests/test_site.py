"""Static site: HTML pages, index and the RSS 2.0 / Atom 1.0 / JSON Feed 1.1 feeds."""

import json
import xml.etree.ElementTree as ET
from datetime import UTC, date, datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path

import jsonschema

from herald.site import publish_site, rebuild
from tests.conftest import make_config

ATOM = "{http://www.w3.org/2005/Atom}"
BASE = "https://me.github.io/herald/"
CONTRACT = json.loads((Path(__file__).parent / "contracts" / "jsonfeed-1.1.json").read_text())


def briefing(day: date, lang: str = "en", extra: str = "") -> str:
    return (
        f"# Herald — {day.isoformat()}\n\n2 stories selected.\n\n## Markets\n\n"
        f"### Copom holds the Selic at 15% & signals a pause <b>{extra}</b>\n\n"
        "Summary with [the source](https://example.com/a?x=1&y=2) and "
        "[a trap](javascript:alert(1)).\n"
    )


def site(tmp_path, days: int = 3, langs=("pt-BR", "en"), **site_cfg):
    cfg = make_config(tmp_path, site={"enabled": True, "dir": "out", "base_url": BASE, **site_cfg})
    start = date(2026, 11, 1)
    for i in range(days):
        day = start + timedelta(days=i)
        publish_site(cfg, day, {lang: briefing(day, lang) for lang in langs})
    return cfg, tmp_path / "out"


def test_Should_WriteFeedsPerLanguage_When_BaseUrlIsSet(tmp_path):
    _, out = site(tmp_path)
    for lang in ("pt-BR", "en"):
        for name in ("feed.xml", "atom.xml", "feed.json"):
            assert (out / lang / name).is_file()


def test_Should_PublishEachEditionOnItsOwnPage_When_ADayHasSeveral(tmp_path):
    """An edition of `run --scheduled` never overwrites the day's earlier one on the site."""
    cfg, out = site(tmp_path, days=1, langs=("en",))
    day = date(2026, 11, 1)
    evening = briefing(day).replace(day.isoformat(), f"{day.isoformat()} · 20:00", 1)

    publish_site(cfg, day, {"en": evening}, "20:00")

    assert (out / "2026-11-01.en.html").is_file() and (out / "2026-11-01.2000.en.html").is_file()
    assert "· 20:00" in (out / "2026-11-01.2000.en.html").read_text()
    index = (out / "index.html").read_text()
    assert '<a href="2026-11-01.2000.en.html" hreflang="en">20:00 en</a>' in index
    items = ET.parse(out / "en" / "feed.xml").getroot().find("channel").findall("item")
    assert [i.findtext("link") for i in items] == [
        BASE + "2026-11-01.2000.en.html",
        BASE + "2026-11-01.en.html",
    ]
    assert parsedate_to_datetime(items[0].findtext("pubDate")).hour == 20


def test_Should_CoverTheLatestDays_When_DaysHaveSeveralEditions(tmp_path):
    """`feed_days` counts days, not entries: a day with three editions does not push the
    oldest days out."""
    cfg, out = site(tmp_path, days=3, langs=("en",), feed_days=2)
    day = date(2026, 11, 3)
    for at in ("07:00", "20:00"):
        publish_site(cfg, day, {"en": briefing(day)}, at)

    items = ET.parse(out / "en" / "feed.xml").getroot().find("channel").findall("item")

    assert [i.findtext("link") for i in items] == [
        BASE + "2026-11-03.2000.en.html",
        BASE + "2026-11-03.0700.en.html",
        BASE + "2026-11-03.en.html",
        BASE + "2026-11-02.en.html",
    ]


def test_Should_WriteNoFeeds_When_BaseUrlIsMissing(tmp_path):
    _, out = site(tmp_path, base_url=None)
    assert (out / "2026-11-01.en.html").is_file()
    assert not (out / "en").exists()
    assert "feed.xml" not in (out / "index.html").read_text()


def test_Should_ProduceValidRss2_When_Published(tmp_path):
    _, out = site(tmp_path)
    root = ET.parse(out / "en" / "feed.xml").getroot()
    assert root.tag == "rss" and root.get("version") == "2.0"
    channel = root.find("channel")
    for required in ("title", "link", "description"):  # RSS 2.0 required channel elements
        assert channel.findtext(required)
    assert channel.findtext("link") == BASE
    assert channel.find(f"{ATOM}link").get("href") == BASE + "en/feed.xml"
    items = channel.findall("item")
    assert [i.findtext("link") for i in items] == [
        BASE + f"2026-11-0{d}.en.html" for d in (3, 2, 1)
    ]
    first = items[0]
    assert first.find("guid").get("isPermaLink") == "true"
    assert parsedate_to_datetime(first.findtext("pubDate")).date() == date(2026, 11, 3)
    assert "Copom holds the Selic at 15% &amp; signals" in first.findtext("description")


def test_Should_ProduceValidAtom_When_Published(tmp_path):
    _, out = site(tmp_path)
    root = ET.parse(out / "pt-BR" / "atom.xml").getroot()
    assert root.tag == f"{ATOM}feed"
    for required in ("id", "title", "updated"):  # RFC 4287 §4.1.1
        assert root.findtext(f"{ATOM}{required}")
    assert root.findtext(f"{ATOM}author/{ATOM}name") == "Herald"
    self_link = [x for x in root.findall(f"{ATOM}link") if x.get("rel") == "self"]
    assert self_link[0].get("href") == BASE + "pt-BR/atom.xml"
    entries = root.findall(f"{ATOM}entry")
    assert len(entries) == 3
    for entry in entries:
        for required in ("id", "title", "updated"):  # RFC 4287 §4.1.2
            assert entry.findtext(f"{ATOM}{required}")
        assert entry.find(f"{ATOM}link").get("href").startswith(BASE)
        assert entry.find(f"{ATOM}content").get("type") == "html"
    assert root.findtext(f"{ATOM}updated") == entries[0].findtext(f"{ATOM}updated")
    assert root.findtext(f"{ATOM}updated").startswith("2026-11-03T00:00:00-03:00")


def test_Should_MatchJsonFeed11Contract_When_Published(tmp_path):
    _, out = site(tmp_path)
    feed = json.loads((out / "en" / "feed.json").read_text())
    jsonschema.validate(feed, CONTRACT)
    assert feed["feed_url"] == BASE + "en/feed.json"
    assert feed["home_page_url"] == BASE
    assert feed["items"][0]["id"] == BASE + "2026-11-03.en.html"


def test_Should_KeepOnlyTheLatestDays_When_FeedDaysIsSet(tmp_path):
    _, out = site(tmp_path, days=5, feed_days=2)
    feed = json.loads((out / "en" / "feed.json").read_text())
    assert [i["date_published"][:10] for i in feed["items"]] == ["2026-11-05", "2026-11-04"]
    rss_items = ET.parse(out / "en" / "feed.xml").getroot().findall("channel/item")
    assert len(rss_items) == 2
    assert (out / "2026-11-01.en.html").is_file()  # pages stay; only feeds are trimmed


def test_Should_EscapeMarkupAndUnsafeLinks_When_RenderingContent(tmp_path):
    cfg = make_config(tmp_path, site={"enabled": True, "dir": "out", "base_url": BASE})
    day = date(2026, 11, 2)
    publish_site(cfg, day, {"en": briefing(day, extra="<script>x</script>\x07")})
    out = tmp_path / "out"
    page = (out / "2026-11-02.en.html").read_text()
    assert "<script>" not in page and "&lt;script&gt;" in page
    assert "javascript:" not in page
    assert 'href="https://example.com/a?x=1&amp;y=2"' in page
    content = ET.parse(out / "en" / "atom.xml").getroot().find(f"{ATOM}entry/{ATOM}content")
    assert "&lt;script&gt;" in content.text  # escaped HTML inside an escaped XML text node
    item = json.loads((out / "en" / "feed.json").read_text())["items"][0]
    assert "<script>" not in item["content_html"] and "javascript:" not in item["content_html"]


def test_Should_ProduceIdenticalOutput_When_RebuiltTwice(tmp_path):
    cfg, out = site(tmp_path)
    before = {p: p.read_bytes() for p in sorted(out.rglob("*")) if p.is_file()}
    rebuild(cfg)
    after = {p: p.read_bytes() for p in sorted(out.rglob("*")) if p.is_file()}
    assert before == after


def test_Should_LinkFeedsFromHead_When_RenderingPages(tmp_path):
    _, out = site(tmp_path)
    page = (out / "2026-11-01.pt-BR.html").read_text()
    head = page.split("</head>")[0]
    assert '<html lang="pt-BR">' in page
    assert 'type="application/rss+xml" hreflang="pt-BR"' in head
    assert f'href="{BASE}pt-BR/atom.xml"' in head
    assert 'type="application/feed+json" hreflang="pt-BR" ' in head
    assert "en/feed.xml" not in head  # a page links only its own language
    index_head = (out / "index.html").read_text().split("</head>")[0]
    assert f'href="{BASE}en/feed.json"' in index_head
    assert f'href="{BASE}pt-BR/feed.xml"' in index_head


def test_Should_MigrateFrontMatterSources_When_Rebuilding(tmp_path):
    cfg = make_config(tmp_path, site={"enabled": True, "dir": "out", "base_url": BASE})
    out = tmp_path / "out"
    out.mkdir()
    (out / "2026-10-30.en.md").write_text(
        '---\ntitle: "Herald — Friday"\ndate: 2026-10-30\nlang: en\n---\n\nBody.\n'
    )
    (out / "index.md").write_text("---\ntitle: Herald\n---\n")
    rebuild(cfg)
    assert (out / "2026-10-30.en.md").read_text().startswith("# Herald — Friday\n")
    assert not (out / "index.md").exists()
    feed = json.loads((out / "en" / "feed.json").read_text())
    assert feed["items"][0]["title"] == "Herald — Friday"


def test_Should_WriteNoJekyll_When_Published(tmp_path):
    _, out = site(tmp_path, days=1)
    assert (out / ".nojekyll").is_file()  # Pages' Jekyll would render the .md over the .html


def test_Should_KeepHandWrittenIndexMd_When_Rebuilding(tmp_path):
    cfg = make_config(tmp_path, site={"enabled": True, "dir": "out", "base_url": BASE})
    out = tmp_path / "out"
    out.mkdir()
    (out / "index.md").write_text("# My own landing page\n")
    rebuild(cfg)
    assert (out / "index.md").read_text() == "# My own landing page\n"


def test_Should_MoveUpdatedButKeepId_When_EntryTextChanges(tmp_path):
    cfg = make_config(tmp_path, site={"enabled": True, "dir": "out", "base_url": BASE})
    out = tmp_path / "out"
    out.mkdir()
    src = out / "2026-11-02.en.md"
    src.write_text(briefing(date(2026, 11, 2)))
    first = datetime(2026, 11, 2, 9, 0, tzinfo=UTC)  # 06:00 in São Paulo, the same day
    rebuild(cfg, now=first)

    def entry():
        atom_entry = ET.parse(out / "en" / "atom.xml").getroot().find(f"{ATOM}entry")
        item = json.loads((out / "en" / "feed.json").read_text())["items"][0]
        return (
            atom_entry.findtext(f"{ATOM}id"),
            atom_entry.findtext(f"{ATOM}updated"),
            item["date_modified"],
        )

    entry_id, updated, modified = entry()
    assert updated == modified == "2026-11-02T06:00:00-03:00"
    rebuild(cfg, now=first + timedelta(hours=5))  # same text: nothing moves
    assert entry() == (entry_id, updated, modified)
    src.write_text(briefing(date(2026, 11, 2), extra="correction"))
    rebuild(cfg, now=first + timedelta(hours=8))
    new_id, new_updated, new_modified = entry()
    assert new_id == entry_id
    assert new_updated == new_modified == "2026-11-02T14:00:00-03:00"
    published = ET.parse(out / "en" / "atom.xml").getroot().find(f"{ATOM}entry/{ATOM}published")
    assert published.text == "2026-11-02T00:00:00-03:00"


def test_Should_DeleteOrphanPages_When_SourceIsRemoved(tmp_path):
    cfg, out = site(tmp_path, days=2)
    (out / "2026-11-01.en.md").unlink()
    rebuild(cfg)
    assert not (out / "2026-11-01.en.html").exists()
    assert (out / "2026-11-01.pt-BR.html").exists()
    assert "2026-11-01.en.html" not in (out / "index.html").read_text()


def test_Should_RemoveStaleFeeds_When_BaseUrlIsUnset(tmp_path):
    cfg, out = site(tmp_path, days=1)
    (out / "en" / "notes.txt").write_text("mine")  # not ours: stays, and so does the folder
    cfg.site.base_url = None
    rebuild(cfg)
    assert not (out / "pt-BR").exists()
    assert sorted(p.name for p in (out / "en").iterdir()) == ["notes.txt"]
