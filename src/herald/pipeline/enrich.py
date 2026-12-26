"""Stage 8: one strong-model call per story, all output languages at once.

The call is split by language only when the languages would not fit the model's output budget
(`ai.enrichment.max_tokens`); every extra call shows in the run report."""

from __future__ import annotations

import asyncio
import logging

from ..ai.base import parse_json
from ..extract import extract_text
from ..http import redact
from ..models import Brief, BriefText, SourceRef, Story
from ..profiles import Profile
from ..progress import Progress
from ..sources.base import clean_text
from .context import RunContext
from .prompts import enrichment_system, enrichment_user

log = logging.getLogger(__name__)

# Generous output estimate for one language entry (headline + summary + why it matters, about
# 900 characters, plus JSON). Half of max_tokens stays free for reasoning on thinking models.
TOKENS_PER_LANGUAGE = 600
# Models split these into more tokens for the same story
MORE_TOKENS = {"pl": 900, "tr": 900, "ja": 1200, "ko": 1200}


def language_groups(languages: list[str], max_tokens: int) -> list[list[str]]:
    """Languages per enrichment call: all in one unless the output budget is too small."""
    groups: list[list[str]] = []
    left = 0
    for lang in languages:
        need = 2 * MORE_TOKENS.get(lang, TOKENS_PER_LANGUAGE)
        if not groups or need > left:
            groups.append([])
            left = max_tokens
        groups[-1].append(lang)
        left -= need
    return groups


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
    summary = clean_text(s.primary.lede, 400)  # cut at a word boundary, with an ellipsis
    text = BriefText(headline=s.primary.title, summary=summary, why_it_matters="")
    return Brief(
        story_id=s.id,
        profile=s.profile or "",
        score=s.score,
        text={lang: text for lang in languages},
        sources=source_refs(s),
        wire=s.primary.wire,
    )


async def enrich_story(ctx: RunContext, s: Story) -> Brief:
    settings = ctx.cfg.ai.enrichment
    p = ctx.profiles[s.profile or ""]
    it = s.primary
    text = it.text
    if not text and not it.paywall and it.meta.get("full_text", True) and ctx.cfg.sources.full_text:
        text = it.text = await extract_text(ctx.fetcher, it.url)
    history = ctx.store.search_history(it.title, days=30, profile=s.profile, limit=3)
    user = enrichment_user(s, (text or "")[: settings.max_chars] or None, history)
    texts: dict[str, BriefText] = {}
    for group in language_groups(ctx.cfg.output.languages, settings.max_tokens):
        texts.update(await _write(ctx, p, s, user, group))
    return Brief(
        story_id=s.id,
        profile=p.id,
        score=s.score,
        text=texts,
        sources=source_refs(s),
        wire=it.wire,
    )


async def _write(
    ctx: RunContext, p: Profile, s: Story, user: str, languages: list[str]
) -> dict[str, BriefText]:
    """One enrichment call for `languages`, retried once on an invalid reply."""
    system = enrichment_system(p, languages)
    last_error: Exception | None = None
    for _ in range(2):
        try:
            c = await ctx.writer.complete(system, user, json_schema={"type": "object"})
            ctx.meter.record("enrichment", c)
            data = parse_json(c.text)
            return {lang: BriefText.model_validate(data[lang]) for lang in languages}
        except Exception as e:
            last_error = e
            user += "\n\nYour previous reply was not valid. Reply with the JSON object only."
    raise RuntimeError(f"enrichment failed for {s.id}: {last_error}")


async def enrich(ctx: RunContext, stories: list[Story]) -> list[Brief]:
    languages = ctx.cfg.output.languages
    ctx.stats.languages = list(languages)
    if not ctx.enrichment_enabled:
        briefs = [fallback_brief(s, languages) for s in stories]
        ctx.stats.funnel["enriched"] = len(briefs)
        return briefs
    groups = language_groups(languages, ctx.cfg.ai.enrichment.max_tokens)
    ctx.stats.enrichment_calls_per_story = len(groups)
    sem = asyncio.Semaphore(ctx.cfg.ai.enrichment.concurrency)
    progress = Progress("enrich", len(stories), "stories")

    async def one(s: Story) -> Brief | None:
        async with sem:
            try:
                return await enrich_story(ctx, s)
            except Exception as e:
                msg = redact(f"{type(e).__name__}: {e}")
                log.warning("%s", msg)
                ctx.stats.failures.append(f"enrich {s.id} ({s.primary.title[:60]}): {msg}"[:300])
                return None
            finally:
                progress.advance()

    async with progress.ticking():
        results = await asyncio.gather(*(one(s) for s in stories))
    briefs = [b for b in results if b is not None]
    ctx.stats.funnel["enriched"] = len(briefs)
    return briefs
