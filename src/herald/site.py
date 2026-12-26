"""Static site output for GitHub Pages or any static host (off by default).

`site.dir` holds, per briefing, the Markdown source (`YYYY-MM-DD.<lang>.md`) and an HTML page
(`YYYY-MM-DD.<lang>.html`), plus `index.html` and `.nojekyll` (Jekyll would otherwise render the
`.md` files onto the same `.html` paths when the folder is the Pages source). With
`site.base_url` set, each language also gets `<lang>/feed.xml` (RSS 2.0), `<lang>/atom.xml`
(Atom 1.0) and `<lang>/feed.json` (JSON Feed 1.1) with the briefings of the latest
`site.feed_days` days (every edition of each).
It also holds the PNG logos the email template loads (`email-logo.png`, `email-logo-dark.png`;
Gmail does not show SVG). Everything is rebuilt from the Markdown sources on each publish. `.feed-state.json` keeps a hash
and a modified time per source, so an entry's `updated` moves only when its text changes and
unchanged sources rebuild byte for byte.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from email.utils import format_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from . import __version__
from .config import Config
from .i18n import CJK_FONTS, SITE, pick
from .notify.markup import to_html_fragment
from .pipeline.render import BRIEFING_NAME, briefing_name

ATOM_NS = "http://www.w3.org/2005/Atom"
JSON_FEED_VERSION = "https://jsonfeed.org/version/1.1"
INDEX_DAYS = 120
_SOURCE = BRIEFING_NAME  # <date>[.<HHMM>].<lang>.md; HHMM: an edition of `run --scheduled`
_PAGE = re.compile(r"^(\d{4}-\d{2}-\d{2})(?:\.\d{4})?\.([A-Za-z]{2,3}(?:-[A-Za-z0-9]+)*)\.html$")
_LANG_DIR = re.compile(r"^[A-Za-z]{2,3}(?:-[A-Za-z0-9]+)*$")
FEED_FILES = ("feed.xml", "atom.xml", "feed.json")
STATE = ".feed-state.json"
ASSETS = Path(__file__).parent / "assets"
EMAIL_LOGOS = ("email-logo.png", "email-logo-dark.png")  # hosted for the email notifier
LEGACY_INDEX = "---\ntitle: Herald\n---"  # header of the index.md written before 1.0
_XML_INVALID = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]")

STYLE = """
:root { --ink: #1a1a1a; --paper: #f6f1e7; --sunrise: #e2572b; --ember: #b8431c;
        --press: #5c574f; --serif: "Source Serif 4", Georgia, "Times New Roman", serif;
        --sans: "IBM Plex Sans", system-ui, -apple-system, "Segoe UI", sans-serif; }
body { background: var(--paper); color: var(--ink); font: 18px/1.6 var(--serif);
       max-width: 42rem; margin: 0 auto; padding: 1.5rem 1rem 4rem; }
nav, footer, .meta { font: 0.85rem/1.5 var(--sans); color: var(--press); }
nav { border-bottom: 3px solid var(--sunrise); padding-bottom: 0.5rem; }
h1 { font-weight: 600; line-height: 1.15; font-size: 2rem; margin: 1.5rem 0 0.5rem; }
h2 { font: 600 0.8rem/1.4 var(--sans); letter-spacing: 0.08em; text-transform: uppercase;
     border-top: 1px solid var(--ink); padding-top: 0.5rem; margin-top: 2.5rem; }
h3 { font-size: 1.2rem; line-height: 1.3; margin: 1.5rem 0 0.25rem; }
a { color: var(--ember); } ul { padding-left: 1.2rem; } hr { border: 0; border-top: 1px solid var(--press); }
"""
# Japanese and Korean: their own fonts, no slanted text (neither script has italics), and line
# breaks by their rules (Korean between words, not syllables)
STYLE += "".join(
    f""":lang({lang}) {{ --serif: "Source Serif 4", Georgia, {serif}, serif;
  --sans: "IBM Plex Sans", {sans}, system-ui, sans-serif; }}
:lang({lang}) em {{ font-style: normal; }}
"""
    for lang, (serif, sans) in CJK_FONTS.items()
)
STYLE += ":lang(ja) { line-break: strict; } :lang(ko) { word-break: keep-all; }\n"


@dataclass(frozen=True)
class Entry:
    day: date
    lang: str
    name: str  # the source's file name without `.md`, also the page's
    title: str
    body: str  # Markdown without the H1
    published: datetime  # the day at 00:00 in `timezone` (an edition: at its start time)
    modified: datetime  # `published`, or the run that last changed the text


def text(lang: str) -> dict[str, str]:
    return pick(SITE, lang)


def publish_site(
    cfg: Config, day: date, markdown: dict[str, str], edition: str | None = None
) -> None:
    root = cfg.path(cfg.site.dir)
    root.mkdir(parents=True, exist_ok=True)
    for lang, md in markdown.items():
        (root / briefing_name(day, lang, edition)).write_text(md, encoding="utf-8")
    rebuild(cfg)


def rebuild(cfg: Config, now: datetime | None = None) -> None:
    """Render every page, the index and the feeds from the Markdown sources in `site.dir`."""
    root = cfg.path(cfg.site.dir)
    tz = ZoneInfo(cfg.timezone)
    now = (now or datetime.now(UTC)).astimezone(tz).replace(microsecond=0)
    state_path = root / STATE
    old = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    state: dict[str, dict[str, str]] = {}
    entries = []
    for path in sorted(root.glob("*.md")):
        if m := _SOURCE.match(path.name):
            entries.append(_read(path, m, tz, old.get(path.name), now, state))
    entries.sort(key=lambda e: (e.published, e.lang), reverse=True)
    base = (cfg.site.base_url or "").rstrip("/")
    langs = sorted({e.lang for e in entries}, reverse=True)
    pages = {f"{e.name}.html" for e in entries}
    for e in entries:
        (root / f"{e.name}.html").write_text(_page(e, base), encoding="utf-8")
    for orphan in root.glob("*.html"):  # its Markdown source was removed
        if _PAGE.match(orphan.name) and orphan.name not in pages:
            orphan.unlink()
    (root / "index.html").write_text(_index(entries, langs, base), encoding="utf-8")
    (root / ".nojekyll").touch()
    for name in EMAIL_LOGOS:
        logo = (ASSETS / name).read_bytes()
        target = root / name
        if not target.exists() or target.read_bytes() != logo:
            target.write_bytes(logo)
    legacy = root / "index.md"
    if legacy.exists() and legacy.read_text(encoding="utf-8").startswith(LEGACY_INDEX):
        legacy.unlink()  # replaced by index.html; a hand-written index.md stays
    state_path.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    feed_langs = langs if base else []  # feeds need absolute URLs
    _remove_stale_feeds(root, set(feed_langs))
    for lang in feed_langs:
        items = [e for e in entries if e.lang == lang]
        # the latest `feed_days` days, however many editions each one has
        days = sorted({e.day for e in items}, reverse=True)[: cfg.site.feed_days]
        items = [e for e in items if e.day in days]
        out = root / lang
        out.mkdir(exist_ok=True)
        (out / "feed.xml").write_text(rss(items, lang, base), encoding="utf-8")
        (out / "atom.xml").write_text(atom(items, lang, base), encoding="utf-8")
        (out / "feed.json").write_text(json_feed(items, lang, base), encoding="utf-8")


def _remove_stale_feeds(root: Path, keep: set[str]) -> None:
    for d in root.iterdir():
        if d.is_dir() and _LANG_DIR.match(d.name) and d.name not in keep:
            for name in FEED_FILES:
                (d / name).unlink(missing_ok=True)
            if not any(d.iterdir()):
                d.rmdir()


def _read(
    path: Path,
    m: re.Match[str],
    tz: ZoneInfo,
    seen: dict[str, str] | None,
    now: datetime,
    state: dict[str, dict[str, str]],
) -> Entry:
    raw = path.read_text(encoding="utf-8")
    if raw.startswith("---\n"):  # written before 1.0: front matter, H1 moved into `title`
        _, front, body = raw.split("---\n", 2)
        found = re.search(r'^title: "(.*)"$', front, re.MULTILINE)
        title = found.group(1) if found else "Herald"
        raw = f"# {title}\n{body}"
        path.write_text(raw, encoding="utf-8")
    head, _, body = raw.partition("\n")
    title = head[2:].strip() if head.startswith("# ") else "Herald"
    day = date.fromisoformat(m.group(1))
    published = datetime.combine(day, time(int(m[2] or 0), int(m[3] or 0)), tz)
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    if seen is None:  # first time this source is published
        modified = max(published, now) if day == now.date() else published
    elif seen.get("sha256") == digest:
        modified = datetime.fromisoformat(seen["modified"])
    else:  # the text changed since the last run
        modified = max(published, now)
    state[path.name] = {"sha256": digest, "modified": modified.isoformat()}
    return Entry(day, m[4], path.stem, title, body.strip("\n") + "\n", published, modified)


# --- URLs ---------------------------------------------------------------------------------


def page_url(base: str, e: Entry) -> str:
    return f"{base}/{e.name}.html"


def feed_urls(base: str, lang: str) -> dict[str, tuple[str, str]]:
    return {
        "RSS": (f"{base}/{lang}/feed.xml", "application/rss+xml"),
        "Atom": (f"{base}/{lang}/atom.xml", "application/atom+xml"),
        "JSON Feed": (f"{base}/{lang}/feed.json", "application/feed+json"),
    }


# --- HTML -----------------------------------------------------------------------------------


def _feed_links(base: str, langs: list[str]) -> str:
    if not base:
        return ""
    out = []
    for lang in langs:
        title = html.escape(f"{text(lang)['feed_title']} ({lang})")
        for name, (url, mime) in feed_urls(base, lang).items():
            out.append(
                f'<link rel="alternate" type="{mime}" hreflang="{lang}" '
                f'title="{title} · {name}" href="{html.escape(url)}">'
            )
    return "\n".join(out) + "\n"


def _shell(lang: str, title: str, description: str, head: str, body: str) -> str:
    return (
        f'<!doctype html>\n<html lang="{html.escape(lang)}">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{html.escape(title)}</title>\n"
        f'<meta name="description" content="{html.escape(description)}">\n'
        f'<meta name="generator" content="Herald {__version__}">\n'
        f"{head}<style>{STYLE}</style>\n</head>\n<body>\n{body}</body>\n</html>\n"
    )


def _page(e: Entry, base: str) -> str:
    t = text(e.lang)
    head = f'<link rel="canonical" href="{html.escape(page_url(base, e))}">\n' if base else ""
    head += _feed_links(base, [e.lang])
    feeds = (
        f' · {t["feeds"]}: <a href="{e.lang}/feed.xml">RSS</a> · '
        f'<a href="{e.lang}/atom.xml">Atom</a> · <a href="{e.lang}/feed.json">JSON Feed</a>'
        if base
        else ""
    )
    body = (
        f'<nav><a href="index.html">{t["archive"]}</a>{feeds}</nav>\n<main>\n'
        f"<h1>{html.escape(e.title)}</h1>\n{to_html_fragment(e.body)}\n</main>\n"
    )
    return _shell(e.lang, e.title, t["description"], head, body)


def _index(entries: list[Entry], langs: list[str], base: str) -> str:
    by_day: dict[date, list[Entry]] = {}
    for e in entries:
        by_day.setdefault(e.day, []).append(e)
    rows = []
    for day, day_entries in list(by_day.items())[:INDEX_DAYS]:
        links = " · ".join(  # an edition of `run --scheduled` adds its time to the link
            f'<a href="{e.name}.html" hreflang="{e.lang}">'
            f"{f'{e.published:%H:%M} ' if e.name.count('.') == 2 else ''}{e.lang}</a>"
            for e in sorted(day_entries, key=lambda e: (e.published, e.lang), reverse=True)
        )
        rows.append(f"<li><time>{day.isoformat()}</time> · {links}</li>")
    feeds = ""
    if base:
        feeds = "".join(
            f'<p class="meta" lang="{lang}">{text(lang)["feeds"]} ({lang}): '
            f'<a href="{lang}/feed.xml">RSS</a> · <a href="{lang}/atom.xml">Atom</a> · '
            f'<a href="{lang}/feed.json">JSON Feed</a></p>\n'
            for lang in langs
        )
    head = f'<link rel="canonical" href="{html.escape(base)}/">\n' if base else ""
    head += _feed_links(base, langs)
    body = f"<main>\n<h1>Herald</h1>\n{feeds}<ul>\n" + "\n".join(rows) + "\n</ul>\n</main>\n"
    lang = langs[0] if len(langs) == 1 else "mul"
    return _shell(lang, "Herald", text("en")["description"], head, body)


# --- feeds ----------------------------------------------------------------------------------


def _clean(s: str) -> str:
    return _XML_INVALID.sub("", s)


def _sub(parent: ET.Element, tag: str, value: str | None = None, **attrs: str) -> ET.Element:
    el = ET.SubElement(parent, tag, attrs)
    if value is not None:
        el.text = _clean(value)
    return el


def _xml(root: ET.Element) -> str:
    ET.indent(root)
    return '<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(root, "unicode") + "\n"


def rss(items: list[Entry], lang: str, base: str) -> str:
    t = text(lang)
    root = ET.Element("rss", {"version": "2.0", "xmlns:atom": ATOM_NS})
    ch = _sub(root, "channel")
    _sub(ch, "title", t["feed_title"])
    _sub(ch, "link", f"{base}/")
    _sub(ch, "description", t["description"])
    _sub(ch, "language", lang.lower())
    _sub(ch, "generator", f"Herald {__version__}")
    _sub(ch, "lastBuildDate", format_datetime(max(e.modified for e in items)))
    url, mime = feed_urls(base, lang)["RSS"]
    _sub(ch, "atom:link", href=url, rel="self", type=mime)
    for e in items:
        it = _sub(ch, "item")
        _sub(it, "title", e.title)
        _sub(it, "link", page_url(base, e))
        _sub(it, "guid", page_url(base, e), isPermaLink="true")
        _sub(it, "pubDate", format_datetime(e.published))
        _sub(it, "description", to_html_fragment(e.body))
    return _xml(root)


def atom(items: list[Entry], lang: str, base: str) -> str:
    t = text(lang)
    url, mime = feed_urls(base, lang)["Atom"]
    root = ET.Element("feed", {"xmlns": ATOM_NS, "xml:lang": lang})
    _sub(root, "id", url)
    _sub(root, "title", t["feed_title"])
    _sub(root, "subtitle", t["description"])
    _sub(root, "updated", max(e.modified for e in items).isoformat())  # items never empty
    _sub(root, "link", href=url, rel="self", type=mime)
    _sub(root, "link", href=f"{base}/", rel="alternate", type="text/html")
    author = _sub(root, "author")
    _sub(author, "name", "Herald")
    _sub(root, "generator", "Herald", version=__version__)
    for e in items:
        en = _sub(root, "entry")
        _sub(en, "id", page_url(base, e))
        _sub(en, "title", e.title)
        _sub(en, "updated", e.modified.isoformat())
        _sub(en, "published", e.published.isoformat())
        _sub(en, "link", href=page_url(base, e), rel="alternate", type="text/html")
        _sub(en, "content", to_html_fragment(e.body), type="html")
    return _xml(root)


def json_feed(items: list[Entry], lang: str, base: str) -> str:
    t = text(lang)
    feed = {
        "version": JSON_FEED_VERSION,
        "title": t["feed_title"],
        "home_page_url": f"{base}/",
        "feed_url": feed_urls(base, lang)["JSON Feed"][0],
        "description": t["description"],
        "language": lang,
        "authors": [{"name": "Herald"}],
        "items": [
            {
                "id": page_url(base, e),
                "url": page_url(base, e),
                "title": e.title,
                "content_html": to_html_fragment(e.body),
                "date_published": e.published.isoformat(),
                "date_modified": e.modified.isoformat(),
                "language": e.lang,
            }
            for e in items
        ],
    }
    return json.dumps(feed, ensure_ascii=False, indent=2) + "\n"
