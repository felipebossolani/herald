"""Stage 6: batched LLM scoring of cluster representatives, per profile."""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict

from ..ai.base import parse_json
from ..models import Story
from ..progress import Progress
from .context import RunContext
from .prompts import scoring_system, scoring_user

log = logging.getLogger(__name__)


async def _score_batch(
    ctx: RunContext, pid: str, batch: list[Story], retry: bool = True
) -> dict[str, tuple[float | None, str]]:
    p = ctx.profiles[pid]
    rows = [(f"s{n}", s) for n, s in enumerate(batch, 1)]
    by_sid = {sid: s for sid, s in rows}
    system, user = scoring_system(p), scoring_user(rows, p)
    result: dict[str, tuple[float | None, str]] = {}
    for attempt in range(2):
        try:
            c = await ctx.scorer.complete(
                system,
                user,
                json_schema={"type": "object"},
                max_tokens=ctx.cfg.ai.scoring.max_tokens,
            )
            ctx.meter.record("scoring", c)
            data = parse_json(c.text)
            for row in data.get("scores", []) if isinstance(data, dict) else data:
                sid = str(row.get("id", ""))
                if sid in by_sid:
                    score = float(row["score"])
                    result[by_sid[sid].id] = (
                        max(0.0, min(10.0, score)),
                        str(row.get("reason", ""))[:200],
                    )
            break
        except Exception as e:  # invalid JSON, provider error
            log.warning("scoring batch %s failed (attempt %d): %s", pid, attempt + 1, e)
            user += "\n\nYour previous reply was not valid. Reply with the JSON object only."
    missing = [s for s in batch if s.id not in result]
    if missing and retry and len(missing) < len(batch):
        result.update(await _score_batch(ctx, pid, missing, retry=False))
    elif missing and retry and len(batch) > 1:
        half = len(batch) // 2
        for part in (batch[:half], batch[half:]):
            result.update(await _score_batch(ctx, pid, part, retry=False))
    return result


def _cache_key(ctx: RunContext, pid: str) -> str:
    return f"{ctx.profiles[pid].prompt_hash}:{ctx.scorer.model}"


async def score(ctx: RunContext, stories: list[Story]) -> list[Story]:
    if not ctx.scoring_enabled:
        for s in stories:
            pid = s.primary.profiles[0]
            s.profile, s.score = pid, round(s.primary.relevance.get(pid, 0) * 10, 2)
            s.reason = "pre-filter relevance (LLM scoring disabled)"
        ctx.stats.funnel["scored"] = len(stories)
        return stories

    by_profile: dict[str, list[Story]] = defaultdict(list)
    for s in stories:
        for pid in s.primary.profiles:
            by_profile[pid].append(s)

    # cache lookup
    scores: dict[tuple[str, str], tuple[float | None, str]] = {}
    keys = [(s.id, pid, _cache_key(ctx, pid)) for pid, ss in by_profile.items() for s in ss]
    scores.update(ctx.store.cached_scores(keys))

    size = ctx.cfg.ai.scoring.batch_size
    sem = asyncio.Semaphore(ctx.cfg.ai.scoring.concurrency)
    jobs = []
    for pid, ss in by_profile.items():
        todo = [s for s in ss if (s.id, pid) not in scores]
        for i in range(0, len(todo), size):
            jobs.append((pid, todo[i : i + size]))

    progress = Progress("score", len(jobs), "batches")

    async def run(pid: str, batch: list[Story]) -> None:
        async with sem:
            got = await _score_batch(ctx, pid, batch)
        for sid, val in got.items():
            scores[(sid, pid)] = val
        ctx.store.cache_scores(
            [(sid, pid, _cache_key(ctx, pid), v[0], v[1]) for sid, v in got.items()]
        )
        progress.advance()

    async with progress.ticking():
        await asyncio.gather(*(run(pid, b) for pid, b in jobs))

    for s in stories:
        best: tuple[float, str, str] | None = None
        for pid in s.primary.profiles:
            val = scores.get((s.id, pid))
            if val and val[0] is not None and (best is None or val[0] > best[0]):
                best = (val[0], pid, val[1])
        if best:
            s.score, s.profile, s.reason = best
        else:
            s.profile = s.primary.profiles[0]
    ctx.stats.funnel["scored"] = sum(1 for s in stories if s.score is not None)
    return stories
