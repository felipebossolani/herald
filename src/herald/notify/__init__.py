"""Notifiers: one class per channel, registered by `type`, configured in config.notifiers."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING, Any, ClassVar

from ..http import redact
from ..models import Brief

if TYPE_CHECKING:
    from ..pipeline.context import RunContext
    from ..pipeline.run import RunResult

log = logging.getLogger(__name__)


@dataclass
class Briefing:
    day: date
    lang: str
    markdown: str
    briefs: list[Brief]
    title: str


@dataclass
class DeliveryResult:
    notifier: str
    ok: bool
    detail: str = ""


class Notifier:
    type: ClassVar[str]

    def __init__(self, conf: dict[str, Any], ctx: RunContext) -> None:
        self.conf = conf
        self.ctx = ctx

    @property
    def languages(self) -> list[str]:
        return self.conf.get("languages") or [self.ctx.cfg.output.primary]

    async def send(self, briefing: Briefing) -> DeliveryResult:
        raise NotImplementedError


NOTIFIERS: dict[str, type[Notifier]] = {}


def register(cls: type[Notifier]) -> type[Notifier]:
    NOTIFIERS[cls.type] = cls
    return cls


def _load_plugins() -> None:
    import importlib
    import pkgutil

    for mod in pkgutil.iter_modules(__path__):
        importlib.import_module(f"{__name__}.{mod.name}")


async def deliver_all(ctx: RunContext, day: date, result: RunResult) -> list[DeliveryResult]:
    from ..pipeline.render import labels, long_date

    _load_plugins()
    out: list[DeliveryResult] = []
    for conf in ctx.cfg.notifiers:
        if not conf.get("enabled", False):
            continue
        cls = NOTIFIERS.get(conf.get("type", ""))
        if cls is None:
            out.append(DeliveryResult(conf.get("type", "?"), False, "unknown notifier type"))
            continue
        notifier = cls(conf, ctx)
        for lang in notifier.languages:
            if lang not in result.markdown:
                continue
            title = labels(lang)["title"].format(date=long_date(day, lang))
            briefing = Briefing(day, lang, result.markdown[lang], result.briefs, title)
            try:
                res = await notifier.send(briefing)
            except Exception as e:
                res = DeliveryResult(cls.type, False, redact(f"{type(e).__name__}: {e}"))
            if not res.ok:
                log.warning("delivery %s/%s failed: %s", cls.type, lang, res.detail)
                ctx.stats.failures.append(f"deliver {cls.type}/{lang}: {res.detail}"[:300])
            out.append(res)
    return out


# Channels that can carry an operator alert. Email goes to the subscriber list and the
# webhook has a briefing schema, so neither gets alerts unless `"alerts": true` is set.
ALERT_TYPES = {"telegram", "slack", "discord"}


async def alert_all(ctx: RunContext, day: date, text: str) -> list[DeliveryResult]:
    """Send a short operator alert (a failed run) to the enabled chat channels."""
    _load_plugins()
    out: list[DeliveryResult] = []
    for conf in ctx.cfg.notifiers:
        if not conf.get("enabled", False):
            continue
        if not conf.get("alerts", conf.get("type") in ALERT_TYPES):
            continue
        cls = NOTIFIERS.get(conf.get("type", ""))
        if cls is None:
            continue
        lang = (conf.get("languages") or [ctx.cfg.output.primary])[0]
        try:
            res = await cls(conf, ctx).send(Briefing(day, lang, text, [], "Herald"))
        except Exception as e:
            res = DeliveryResult(cls.type, False, redact(f"{type(e).__name__}: {e}"))
        if not res.ok:
            log.warning("alert %s failed: %s", cls.type, res.detail)
        out.append(res)
    return out
