"""A long briefing in every output language, for chunking and size-limit checks.

Built with the real renderer (`pipeline.render.render`) from the bundled preview sample, so it
has the exact Markdown shape notifiers receive: 60 stories in 24 sections plus an upcoming
calendar, over 50 KB per language (production briefings run 25-40 KB). It also carries the
inputs that trip converters: brackets, `&`, `<` and `>` in source names, a 300-character URL,
an emoji (two UTF-16 code units in Telegram's count) and source lists past the six shown.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from herald import i18n
from herald.models import Brief, BriefText, CalendarEvent, RunStats, SourceOutcome, SourceRef
from herald.pipeline.render import render
from herald.preview import PreviewData, sample_data
from herald.profiles import parse_profile

LANGUAGES = list(i18n.LANGUAGES)
STORIES = 60
SECTIONS = 24
PROFILES = Path(__file__).resolve().parents[1] / "profiles"
LONG_URL = "https://news.example.org/" + "/".join(f"segment-{i:02d}" for i in range(25))


def _text(base: BriefText, i: int) -> BriefText:
    mark = " 📈" if i % 10 == 0 else ""
    return BriefText(
        headline=f"{base.headline} (#{i + 1:02d}){mark}",  # the marker tests look for
        summary=" ".join([base.summary] * 3),
        why_it_matters=" ".join([base.why_it_matters] * 2),
    )


def _sources(i: int) -> list[SourceRef]:
    out = [
        SourceRef(name=f"Wire & Co [{i}] <live>", url=f"https://wire.example.com/{i}?a=1&b=2"),
        SourceRef(name="Long URL Daily", url=LONG_URL, paywall=i % 2 == 0),
    ]
    out += [
        SourceRef(name=f"Outlet {j}", url=f"https://outlet{j}.example.com/story-{i}")
        for j in range(i % 9)
    ]
    return out


def long_briefing() -> PreviewData:
    sample = sample_data()
    files = sorted(f for f in PROFILES.glob("*.md") if not f.name.startswith("_"))[:SECTIONS]
    profiles = {f.stem: parse_profile(f.read_text(encoding="utf-8"), PROFILES) for f in files}
    ids = list(profiles)
    briefs = [
        Brief(
            story_id=f"long-{i + 1}",
            profile=ids[i % SECTIONS],
            score=9.0 - i / 10,
            text={lang: _text(sample.briefs[i % 3].text[lang], i) for lang in LANGUAGES},
            sources=_sources(i),
            wire="Reuters" if i % 4 == 0 else None,
        )
        for i in range(STORIES)
    ]
    started = datetime(2026, 11, 30, 6, 45, tzinfo=UTC)
    stats = RunStats(run_id="long", started_at=started, window_hours=24)
    stats.funnel["fetched"] = 2400
    stats.sources = [SourceOutcome(source_id=f"s{i}", status="ok") for i in range(180)]
    upcoming = [
        CalendarEvent(
            date=sample.day + timedelta(days=1 + i // 4),
            time=f"{8 + i % 10:02d}:30",
            tz="UTC",
            country=["BR", "US", "DE", "FR", "IT", "ES"][i % 6],
            kind="release",
            title=f"Release [{i}] & data <preliminary>",
            source_url=f"https://stats.example.org/calendar/{i}",
        )
        for i in range(12)
    ]
    markdown = {
        lang: render(sample.day, lang, briefs, profiles, ids, stats, upcoming, tz="UTC")
        for lang in LANGUAGES
    }
    return PreviewData(sample.day, markdown, briefs, "long fixture")
