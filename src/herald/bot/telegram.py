"""`herald bot telegram`: answer bot commands over long polling (no public endpoint).

Only messages that are bot commands sent in private chats reach the command core; anything
else is skipped unread and acknowledged through the update offset, which is persisted in the
store so a restart neither replays nor drops commands. SIGINT/SIGTERM stop the loop after the
update being handled.
"""

from __future__ import annotations

import asyncio
import logging
import signal
import sqlite3
from typing import Any

import httpx

from ..config import Config, require
from ..http import redact
from ..notify import telegram as tg
from ..store import Store
from .commands import Commands

log = logging.getLogger(__name__)

POLL_TIMEOUT = 50  # seconds the Bot API holds getUpdates open when there is nothing new
OFFSET_KEY = "telegram.offset"
BACKOFF_S = 1.0  # doubles per consecutive error, capped at 60 s


def bot_conf(cfg: Config) -> dict[str, Any]:
    """The telegram notifier block with `"subscribers": true` holds the bot settings."""
    for conf in cfg.notifiers:
        if conf.get("type") == "telegram" and conf.get("subscribers"):
            return conf
    raise ValueError('add `"subscribers": true` to the telegram notifier in config.json')


def is_command(message: dict[str, Any]) -> bool:
    """A private-chat message whose text starts with a bot_command entity."""
    if (message.get("chat") or {}).get("type") != "private":
        return False
    entities = message.get("entities") or []
    return bool(
        entities
        and entities[0].get("type") == "bot_command"
        and entities[0].get("offset") == 0
        and str(message.get("text") or "").startswith("/")
    )


async def handle_update(api: tg.TelegramAPI, commands: Commands, update: dict[str, Any]) -> bool:
    """Answer one update; True when it was a command."""
    message = update.get("message") or {}
    if not is_command(message):
        return False
    chat_id = str(message["chat"]["id"])
    hint = (message.get("from") or {}).get("language_code")
    try:
        reply = commands.handle(chat_id, message["text"], hint)
    except sqlite3.OperationalError:  # "database is locked": poll() retries this update
        raise
    except Exception as e:  # a bad update must not wedge the loop on the same offset
        log.error("bot command failed: %s", redact(f"{type(e).__name__}: {e}"))
        return False
    if reply is None:
        return False
    try:
        await api.send(chat_id, reply.markdown, reply.buttons or None)
    except tg.TelegramError as e:  # one chat failing (blocked bot) must not stop the loop
        log.warning("telegram reply failed: %s", redact(e.description))
    return True


async def poll(api: tg.TelegramAPI, commands: Commands, store: Store, stop: asyncio.Event) -> None:
    offset = int(store.get_state(OFFSET_KEY) or 0)
    stopper = asyncio.create_task(stop.wait())
    errors = 0
    try:
        while not stop.is_set():
            payload = {"timeout": POLL_TIMEOUT, "allowed_updates": ["message"], "limit": 100}
            if offset:
                payload["offset"] = offset
            call = asyncio.create_task(
                api.call("getUpdates", payload, timeout=POLL_TIMEOUT + 15, idempotent=True)
            )
            await asyncio.wait({call, stopper}, return_when=asyncio.FIRST_COMPLETED)
            if not call.done():
                call.cancel()
                break
            try:
                updates = call.result() or []
                errors = 0
            except tg.TelegramError as e:
                if e.status in (401, 404):  # bad token: retrying will not help
                    raise ValueError(f"telegram rejected the bot token: {e.description}") from None
                if e.status == 409:  # webhook set or another poller running
                    raise ValueError(f"telegram getUpdates conflict: {e.description}") from None
                errors += 1
                log.warning("telegram getUpdates failed: %s", redact(e.description))
                await asyncio.wait({stopper}, timeout=min(BACKOFF_S * 2**errors, 60))
                continue
            if not isinstance(updates, list):
                updates = []
            try:
                for update in updates:
                    await handle_update(api, commands, update)
                    after = int(update["update_id"]) + 1
                    store.set_state(OFFSET_KEY, str(after))
                    offset = after
            except sqlite3.OperationalError as e:  # transient lock: refetch from the offset
                errors += 1
                log.warning("store busy, retrying: %s", e)
                await asyncio.wait({stopper}, timeout=min(BACKOFF_S * 2**errors, 60))
    finally:
        stopper.cancel()


async def serve(cfg: Config, store: Store, client: httpx.AsyncClient | None = None) -> None:
    conf = bot_conf(cfg)
    token = require(conf.get("bot_token"), "telegram bot_token")
    commands = Commands(cfg, store, "telegram", conf.get("privacy_url"))
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except (NotImplementedError, RuntimeError):  # not on the main thread / platform
            pass
    own = client is None
    client = client or httpx.AsyncClient(
        timeout=httpx.Timeout(30.0),
        headers={"User-Agent": cfg.sources.user_agent},
        follow_redirects=False,
    )
    log.info("telegram bot polling; Ctrl+C to stop")
    try:
        await poll(tg.TelegramAPI(client, token), commands, store, stop)
    finally:
        if own:
            await client.aclose()
    log.info("telegram bot stopped")
