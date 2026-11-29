"""Stage 8: one strong-model call per story, all output languages at once."""

from __future__ import annotations

import asyncio
import logging

from ..ai.base import parse_json
from ..extract import extract_text
from ..http import redact
from ..models import Brief, BriefText, SourceRef, Story
from .context import RunContext
from .prompts import enrichment_system, enrichment_user

log = logging.getLogger(__name__)


def source_refs(s: Story) -> list[SourceRef]:
    refs, seen = [], set()
    for m in s.members:
        name = m.source_name or m.source_id
        if name in seen:
            continue
        seen.add(name)
        refs.append(SourceRef(name=name, url=m.url, paywall=m.paywall))
    return refs


def fallback_brief(s: Story, languages: list[str]) -> Brief:
    """Brief without an LLM: headline + lede, untranslated (dry runs)."""
    text = BriefText(headline=s.primary.title, summary=s.primary.lede[:400], why_it_matters="")
    return Brief(
        story_id=s.id,
        profile=s.profile or "",
        score=s.score,
        text={lang: text for lang in languages},
        sources=source_refs(s),
        wire=s.primary.wire,
    )


async def enrich_story(ctx: RunContext, s: Story) -> Brief:
    languages = ctx.cfg.output.languages
    p = ctx.profiles[s.profile or ""]
    it = s.primary
    text = it.text
    if not text and not it.paywall and it.meta.get("full_text", True) and ctx.cfg.sources.full_text:
        text = it.text = await extract_text(ctx.fetcher, it.url)
    max_chars = ctx.cfg.ai.enrichment.max_chars
    history = ctx.store.search_history(it.title, days=30, profile=s.profile, limit=3)
    system = enrichment_system(p, languages)
    user = enrichment_user(s, (text or "")[:max_chars] or None, history)
    last_error: Exception | None = None
    for _ in range(2):
        try:
            c = await ctx.writer.complete(system, user, json_schema={"type": "object"})
            ctx.meter.record("enrichment", c)
            data = parse_json(c.text)
            texts = {lang: BriefText.model_validate(data[lang]) for lang in languages}
            return Brief(
                story_id=s.id,
                profile=p.id,
                score=s.score,
                text=texts,
                sources=source_refs(s),
                wire=it.wire,
            )
        except Exception as e:
            last_error = e
            user += "\n\nYour previous reply was not valid. Reply with the JSON object only."
    raise RuntimeError(f"enrichment failed for {s.id}: {last_error}")


async def enrich(ctx: RunContext, stories: list[Story]) -> list[Brief]:
    languages = ctx.cfg.output.languages
    if not ctx.enrichment_enabled:
        briefs = [fallback_brief(s, languages) for s in stories]
        ctx.stats.funnel["enriched"] = len(briefs)
        return briefs
    sem = asyncio.Semaphore(ctx.cfg.ai.enrichment.concurrency)

    async def one(s: Story) -> Brief | None:
        async with sem:
            try:
                return await enrich_story(ctx, s)
            except Exception as e:
                msg = redact(str(e))
                log.warning("%s", msg)
                ctx.stats.failures.append(f"enrich {s.id} ({s.primary.title[:60]}): {msg}"[:300])
                return None

    results = await asyncio.gather(*(one(s) for s in stories))
    briefs = [b for b in results if b is not None]
    ctx.stats.funnel["enriched"] = len(briefs)
    return briefs
