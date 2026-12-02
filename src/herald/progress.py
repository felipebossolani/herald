"""Progress lines for long stages, so a run is never silent for more than a minute."""

from __future__ import annotations

import asyncio
import logging
import time
from contextlib import asynccontextmanager

log = logging.getLogger("herald.progress")

EVERY_S = 30.0  # at most one progress line per stage this often


class Progress:
    """Counts work done and logs `<stage>: done/total <unit>` at most every `every` seconds."""

    def __init__(self, stage: str, total: int, unit: str) -> None:
        self.stage, self.total, self.unit, self.every = stage, total, unit, EVERY_S
        self.done = 0
        self.detail = ""  # e.g. "1,234 items", appended to the line
        self.started = self._last = time.monotonic()

    def advance(self, n: int = 1) -> None:
        self.done += n
        self.tick()

    def tick(self) -> None:
        if time.monotonic() - self._last >= self.every:
            self._last = time.monotonic()
            log.info(
                "%s: %s/%s %s%s (%.0fs)",
                self.stage,
                f"{self.done:,}",
                f"{self.total:,}",
                self.unit,
                f", {self.detail}" if self.detail else "",
                self._last - self.started,
            )

    @asynccontextmanager
    async def ticking(self):
        """Keep logging while awaited work is slow to finish (a slow host, a long model call)."""

        async def loop() -> None:
            while True:
                await asyncio.sleep(self.every / 2)
                self.tick()

        task = asyncio.create_task(loop())
        try:
            yield self
        finally:
            task.cancel()
