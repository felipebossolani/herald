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
    sent: int | None = None  # messages or recipients reached; None: one when ok

    @property
    def count(self) -> int:
        return self.sent if self.sent is not None else int(self.ok)

    @property
    def empty(self) -> bool:
        """It worked but reached nobody (no subscribers yet): a warning, not a failure."""
        return self.ok and self.count == 0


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

    @property
    def wants_alerts(self) -> bool:
        return bool(self.conf.get("alerts", self.type in ALERT_TYPES))

    async def alert(self, day: date, text: str, error: str = "") -> DeliveryResult:
        """Operator alert for a failed run; chat channels just post the text."""
        return await self.send(Briefing(day, self.languages[0], text, [], "Herald"))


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
    delivered = ctx.stats.deliveries = {}  # per channel type, for the run report
    for conf in ctx.cfg.notifiers:
        if not conf.get("enabled", False):
            continue
        cls = NOTIFIERS.get(conf.get("type", ""))
        if cls is None:
            out.append(DeliveryResult(conf.get("type", "?"), False, "unknown notifier type"))
            continue
        notifier = cls(conf, ctx)
        delivered.setdefault(cls.type, 0)
        for lang in notifier.languages:
            if lang not in result.markdown:
                continue
            title = labels(lang)["title"].format(date=long_date(day, lang))
            briefing = Briefing(day, lang, result.markdown[lang], result.briefs, title)
            try:
                res = await notifier.send(briefing)
            except Exception as e:
                res = DeliveryResult(cls.type, False, redact(f"{type(e).__name__}: {e}"))
            delivered[cls.type] += res.count if res.ok else 0
            if not res.ok:
                log.warning("delivery %s/%s failed: %s", cls.type, lang, res.detail)
                ctx.stats.failures.append(f"deliver {cls.type}/{lang}: {res.detail}"[:300])
            elif res.empty:
                log.warning("delivery %s/%s reached nobody: %s", cls.type, lang, res.detail)
                ctx.stats.warnings.append(f"deliver {cls.type}/{lang}: {res.detail}"[:300])
            out.append(res)
    return out


# Channels that get an operator alert by default. Email goes to the subscriber list, so it
# needs `"alerts": true`; the webhook decides through its `events` filter (`run.failed`).
ALERT_TYPES = {"telegram", "slack", "discord", "matrix", "ntfy", "pushover", "teams", "google_chat"}


async def alert_all(
    ctx: RunContext, day: date, text: str | dict[str, str], error: str = ""
) -> list[DeliveryResult]:
    """Send a short operator alert (a failed run) to the channels that want alerts. `text` can
    be one text per language; each channel then gets the one in its first language."""
    from ..i18n import pick

    _load_plugins()
    out: list[DeliveryResult] = []
    for conf in ctx.cfg.notifiers:
        if not conf.get("enabled", False):
            continue
        cls = NOTIFIERS.get(conf.get("type", ""))
        if cls is None:
            continue
        notifier = cls(conf, ctx)
        if not notifier.wants_alerts:
            continue
        try:
            body = pick(text, notifier.languages[0]) if isinstance(text, dict) else text
            res = await notifier.alert(day, body, error)
        except Exception as e:
            res = DeliveryResult(cls.type, False, redact(f"{type(e).__name__}: {e}"))
        if not res.ok:
            log.warning("alert %s failed: %s", cls.type, res.detail)
        out.append(res)
    return out
