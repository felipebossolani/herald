"""Stage 9: Markdown briefing per language."""

from __future__ import annotations

import re
from datetime import date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

from ..i18n import RENDER, long_date, pick, short_date
from ..models import Brief, CalendarEvent, RunStats
from ..profiles import Profile

DRY_RUN = "dry-run"  # a dry run writes <date>.<lang>.dry-run.md, beside the real briefing
# <date>[.<HHMM>].<lang>.md: the HHMM part names an edition of `run --scheduled`
BRIEFING_NAME = re.compile(
    r"^(\d{4}-\d{2}-\d{2})(?:\.(\d{2})(\d{2}))?\.([A-Za-z]{2,3}(?:-[A-Za-z0-9]+)*)\.md$"
)


def briefing_name(day: date, lang: str, edition: str | None = None, dry_run: bool = False) -> str:
    """`<date>.<lang>.md`. An edition other than the default one adds its start time
    (`<date>.2000.<lang>.md`) and a dry run `.dry-run`, so neither overwrites another file."""
    slot = f".{edition.replace(':', '')}" if edition else ""
    return f"{day.isoformat()}{slot}.{lang}{f'.{DRY_RUN}' if dry_run else ''}.md"


def briefing_files(cfg) -> list[Path]:
    """Briefings of real runs, newest first (data/briefings/<date>.<lang>.md); a dry run's
    file is left out, so the bot, the MCP server and the preview never serve it."""
    out_dir = cfg.path(cfg.data_dir) / "briefings"
    if not out_dir.exists():
        return []
    files = (f for f in out_dir.glob("*.md") if not f.name.endswith(f".{DRY_RUN}.md"))
    return sorted(files, reverse=True)


def day_editions(cfg, lang: str, day: str | None = None) -> list[tuple[str | None, Path]]:
    """Every edition of the latest day (or of `day`, YYYY-MM-DD) in `lang`, in time order:
    (None, the default edition's file) and ("20:00", <date>.2000.<lang>.md) for the others.
    The default edition sorts at `schedule.time`."""
    days: dict[str, list[tuple[str | None, Path]]] = {}
    for f in briefing_files(cfg):
        m = BRIEFING_NAME.match(f.name)
        if m and m[4] == lang and (day is None or m[1] == day):
            days.setdefault(m[1], []).append((f"{m[2]}:{m[3]}" if m[2] else None, f))
    if not days:
        return []
    default = cfg.schedule.time or ""
    return sorted(days[max(days)], key=lambda e: e[0] or default)


def labels(lang: str) -> dict[str, str]:
    return pick(RENDER, lang)


def briefing_title(day: date, lang: str, edition: str | None = None) -> str:
    """The title (H1, email subject); an edition other than the default one adds its time."""
    title = labels(lang)["title"].format(date=long_date(day, lang))
    return f"{title} · {edition}" if edition else title


def localize(ev: CalendarEvent, tz: str) -> CalendarEvent:
    """Convert an event's date/time from its own timezone to the briefing's."""
    if not ev.time or ev.tz == tz:
        return ev
    h, m = (int(x) for x in ev.time.split(":"))
    local = datetime.combine(ev.date, time(h, m), ZoneInfo(ev.tz)).astimezone(ZoneInfo(tz))
    return ev.model_copy(update={"date": local.date(), "time": local.strftime("%H:%M"), "tz": tz})


def _esc(text: str) -> str:
    return text.replace("[", "\\[").replace("]", "\\]")


def render_brief(b: Brief, lang: str) -> str:
    L = labels(lang)
    t = b.text[lang]
    lines = [f"### {t.headline.strip()}", "", t.summary.strip()]
    if t.why_it_matters.strip():
        lines += ["", f"**{L['why']}:** {t.why_it_matters.strip()}"]
    if b.sources:
        first = b.sources[0]
        pw = f" ({L['paywall']})" if first.paywall else ""
        src = f"[{_esc(first.name)}]({first.url}){pw}"
        if len(b.sources) > 1:
            others = ", ".join(f"[{_esc(s.name)}]({s.url})" for s in b.sources[1:6])
            more = f" +{len(b.sources) - 6}" if len(b.sources) > 6 else ""
            src += f" · {L['also']}: {others}{more}"
        if b.wire:
            src += f" · {L['wire']}: {b.wire}"
        lines += ["", f"*{L['sources']}:* {src}"]
    return "\n".join(lines)


def render(
    day: date,
    lang: str,
    briefs: list[Brief],
    profiles: dict[str, Profile],
    order: list[str],
    stats: RunStats,
    upcoming: list[CalendarEvent] | None = None,
    tz: str = "America/Sao_Paulo",
    edition: str | None = None,
) -> str:
    L = labels(lang)
    out = [f"# {briefing_title(day, lang, edition)}", ""]
    ok_sources = sum(1 for s in stats.sources if s.status in ("ok", "empty"))
    out += [
        L["counts"].format(
            stories=len(briefs), items=stats.funnel.get("fetched", 0), sources=ok_sources
        ),
        "",
    ]
    if not briefs:
        out += [L["empty"], ""]
    sequence = [p for p in order if p in profiles] + [p for p in profiles if p not in order]
    for pid in sequence:
        section = [b for b in briefs if b.profile == pid]
        if not section:
            continue
        out += [f"## {profiles[pid].name(lang)}", ""]
        for b in section:
            out += [render_brief(b, lang), ""]
    if upcoming:
        out += [f"## {L['upcoming']}", ""]
        for ev in sorted((localize(e, tz) for e in upcoming), key=lambda e: (e.date, e.time or "")):
            when = short_date(ev.date, lang) + (f" {ev.time}" if ev.time else "")
            title = f"[{_esc(ev.title)}]({ev.source_url})" if ev.source_url else ev.title
            out.append(f"- {when} · {ev.country} · {title}")
        out.append("")
    out += ["---", f"*{L['footer']}*", ""]
    return "\n".join(out)
