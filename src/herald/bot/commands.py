"""Platform-neutral chat bot commands: a command message in, a reply out.

A channel adapter (`bot/telegram.py`) passes each command sent in a private chat to
`Commands.handle` and delivers the `Reply`. Replies are Herald Markdown, so every channel
converts them with its own formatter.

Subscribers are stored per (channel, chat_id) in subscribers.db with the same consent,
export and erasure rules as email (docs/privacy.md). Double opt-in: `/start` explains and
keeps a pending record (chat id and language, deleted after 24 hours); only `/start confirm`
from that chat within the window records consent.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from ..config import Config
from ..i18n import BOT as TEXT
from ..i18n import BOT_LANGS as LANGS
from ..i18n import REGIONS
from ..onboarding import all_categories, enabled_ids, resolve
from ..pipeline.render import day_editions, labels
from ..profiles import Profile
from ..store import Store


@dataclass
class Reply:
    markdown: str
    buttons: list[str] = field(default_factory=list)  # suggested commands, one tap each


def parse(text: str) -> tuple[str, list[str]] | None:
    """`/follow@HeraldBot br-markets` -> ("follow", ["br-markets"]); None if not a command."""
    words = text.strip().split()
    if not words or not words[0].startswith("/") or len(words[0]) < 2:
        return None
    return words[0][1:].split("@", 1)[0].lower(), words[1:]


def echo(text: str) -> str:
    """User text quoted back in a reply: letters, digits, spaces, `-` and `_` only, so it can
    never become markup or a link in any channel."""
    return re.sub(r"[^\w\- ]", "", text)[:40].strip() or "?"


def enabled_categories(cfg: Config) -> dict[str, Profile]:
    """The categories this deployment publishes, in listing order."""
    cats = all_categories(cfg)
    return {c: cats[c] for c in enabled_ids(cfg, cats) if c in cats}


def personalize(
    md: str, lang: str, follow: list[str], cats: dict[str, Profile], empty_note: str = ""
) -> str:
    """Drop the sections of categories the subscriber does not follow (empty = all).
    The header, other sections (such as the calendar) and the footer stay."""
    if not follow:
        return md
    md = re.sub(r"\A---\n.*?\n---\n", "", md, flags=re.S)
    head, *blocks = re.split(r"(?m)^(?=## )", md)
    if not blocks:
        return md
    footer = ""
    end = re.search(r"(?m)^---$", blocks[-1])
    if end:
        blocks[-1], footer = blocks[-1][: end.start()], blocks[-1][end.start() :]
    names = {cid: p.name(lang) for cid, p in cats.items()}
    dropped = {name for cid, name in names.items() if cid not in follow}
    wanted = {names[c] for c in follow if c in names}
    kept = [b for b in blocks if b[3:].split("\n", 1)[0].strip() not in dropped]
    if empty_note and not any(b[3:].split("\n", 1)[0].strip() in wanted for b in kept):
        kept.insert(0, f"{empty_note}\n\n")
    return head + "".join(kept) + footer


def has_followed(md: str, lang: str, follow: list[str], cats: dict[str, Profile]) -> bool:
    """The briefing has a section of a followed category (following none means all)."""
    wanted = {cats[c].name(lang) for c in follow if c in cats}
    titles = re.findall(r"(?m)^## (.+)$", md)
    return not follow or any(title.strip() in wanted for title in titles)


def has_calendar(md: str, lang: str) -> bool:
    """The briefing carries the Upcoming section (calendar events), which every reader gets."""
    title = labels(lang)["upcoming"]
    return re.search(rf"(?m)^## {re.escape(title)}\s*$", md) is not None


class Commands:
    """One instance per channel (`telegram`, later `whatsapp`)."""

    def __init__(
        self, cfg: Config, store: Store, channel: str, privacy_url: str | None = None
    ) -> None:
        self.cfg = cfg
        self.store = store
        self.channel = channel
        self.privacy_url = privacy_url if privacy_url and "${" not in privacy_url else None

    def handle(self, chat_id: str, text: str, language_hint: str | None = None) -> Reply | None:
        parsed = parse(text)
        if parsed is None:
            return None
        cmd, args = parsed
        sub = self.store.chat_subscriber(self.channel, chat_id)
        active = sub if sub and sub["status"] == "active" else None
        lang = self._language(active, language_hint)
        t = TEXT[lang]
        handler = {
            "start": self._start,
            "stop": self._stop,
            "categories": self._categories,
            "follow": self._follow,
            "unfollow": self._unfollow,
            "today": self._today,
            "lang": self._lang,
            "privacy": self._privacy,
            "export": self._export,
            "delete": self._delete,
        }.get(cmd)
        if handler is None:
            prefix = "" if cmd in ("help", "settings") else t["unknown_command"] + "\n\n"
            return Reply(prefix + t["help"].format(options=self._options()))
        return handler(chat_id, args, active, lang)

    # helpers ----------------------------------------------------------------------------
    def _options(self) -> str:
        """What /lang accepts here: the short code of each offered language (pt|en|es...)."""
        offered = [x for x in self.cfg.output.languages if x in TEXT]
        return "|".join(x.split("-")[0].lower() for x in offered)

    def _language(self, sub: dict | None, hint: str | None) -> str:
        offered = [x for x in self.cfg.output.languages if x in TEXT]
        if sub and sub.get("language") in offered:
            return sub["language"]
        guess = LANGS.get((hint or "").lower()) or LANGS.get((hint or "").lower()[:2])
        if guess in offered:
            return guess
        primary = self.cfg.output.primary
        return primary if primary in TEXT else (offered or ["en"])[0]

    def _names(self, ids: list[str], cats: dict[str, Profile], lang: str) -> str:
        return ", ".join(f"{cats[c].name(lang)} ({c})" for c in ids if c in cats)

    # commands ---------------------------------------------------------------------------
    def _start(self, chat_id: str, args: list[str], sub, lang: str) -> Reply:
        t = TEXT[lang]
        if sub:
            return Reply(t["already"])
        # a deep link (t.me/<bot>?start=confirm) sends "/start confirm" straight away: it only
        # counts when this chat was shown the consent text (pending record) first
        if args[:1] == ["confirm"] and self.store.subscribe_chat(
            self.channel, chat_id, f"{self.channel} /start"
        ):
            row = self.store.chat_subscriber(self.channel, chat_id) or {}
            lang = row.get("language") or lang
            return Reply(TEXT[lang]["confirmed"].format(lang=lang))
        self.store.request_chat(self.channel, chat_id, lang)
        return Reply(t["start"], buttons=["/start confirm"])

    def _stop(self, chat_id: str, args: list[str], sub, lang: str) -> Reply:
        if not sub:
            return Reply(TEXT[lang]["not_subscribed"])
        self.store.unsubscribe_chat(self.channel, chat_id)
        return Reply(TEXT[lang]["stopped"])

    def _categories(self, chat_id: str, args: list[str], sub, lang: str) -> Reply:
        t = TEXT[lang]
        cats = enabled_categories(self.cfg)
        follow = (sub or {}).get("categories") or []
        if not sub:
            lines = [t["categories_public"]]
        elif follow:
            lines = [t["categories_some"].format(n=len(follow), total=len(cats))]
        else:
            lines = [t["categories_all"]]
        region = None
        for cid, prof in cats.items():
            if prof.category != region:
                region = prof.category
                label = REGIONS.get(region or "global", {}).get(lang, region or "global")
                lines += ["", f"**{label}**"]
            mark = "" if not sub else ("[x] " if not follow or cid in follow else "[ ] ")
            lines.append(f"{mark}{prof.name(lang)} — {cid}")
        if sub:
            lines += ["", t["categories_hint"]]
        return Reply("\n".join(lines))

    def _change(self, chat_id: str, args: list[str], sub, lang: str, add: bool) -> Reply:
        t = TEXT[lang]
        if not sub:
            return Reply(t["not_subscribed"])
        if not args:
            return Reply(t["usage_follow" if add else "usage_unfollow"])
        cats = enabled_categories(self.cfg)
        try:
            picked = resolve(args, cats)
        except ValueError:
            return Reply(t["unknown"].format(value=echo(" ".join(args))))
        current = sub["categories"]  # empty means "all"
        if add:  # following everything, the first /follow narrows to what was picked
            new = [c for c in cats if c in current or c in picked]
        else:
            new = [c for c in (current or list(cats)) if c not in picked]
            if not new:
                return Reply(t["last_category"])
        if set(cats) <= set(new):
            new = []
        self.store.update_chat(self.channel, chat_id, categories=new)
        return Reply(t["following"].format(names=self._names(new or list(cats), cats, lang)))

    def _follow(self, chat_id: str, args: list[str], sub, lang: str) -> Reply:
        return self._change(chat_id, args, sub, lang, add=True)

    def _unfollow(self, chat_id: str, args: list[str], sub, lang: str) -> Reply:
        return self._change(chat_id, args, sub, lang, add=False)

    def _today(self, chat_id: str, args: list[str], sub, lang: str) -> Reply:
        """Every edition of the latest day, in time order. An edition with none of the
        followed categories and no calendar is left out; when the day has none of them, the
        first edition says so."""
        t = TEXT[lang]
        editions = [p.read_text(encoding="utf-8") for _, p in day_editions(self.cfg, lang)]
        if not editions:
            return Reply(t["today_none"])
        follow = (sub or {}).get("categories") or []
        cats = enabled_categories(self.cfg)
        followed = [has_followed(md, lang, follow, cats) for md in editions]
        kept = [
            md for md, ok in zip(editions, followed, strict=True) if ok or has_calendar(md, lang)
        ] or editions[:1]
        note = "" if any(followed) else t["today_empty"]
        return Reply("\n\n".join(personalize(md, lang, follow, cats, note) for md in kept))

    def _lang(self, chat_id: str, args: list[str], sub, lang: str) -> Reply:
        t = TEXT[lang]
        offered = [x for x in self.cfg.output.languages if x in TEXT]
        if not sub:
            return Reply(t["not_subscribed"])
        new = LANGS.get(args[0].lower()) if args else None
        if new not in offered:
            return Reply(t["usage_lang"].format(options=self._options()))
        self.store.update_chat(self.channel, chat_id, language=new)
        return Reply(TEXT[new]["lang_set"].format(lang=new))

    def _privacy(self, chat_id: str, args: list[str], sub, lang: str) -> Reply:
        t = TEXT[lang]
        text = t["privacy"]
        if self.privacy_url:
            text += "\n\n" + t["privacy_url"].format(url=self.privacy_url)
        return Reply(text)

    def _export(self, chat_id: str, args: list[str], sub, lang: str) -> Reply:
        t = TEXT[lang]
        row = self.store.chat_subscriber(self.channel, chat_id)
        if row is None:
            return Reply(t["nothing"])
        return Reply(t["export"] + "\n\n" + json.dumps(row, indent=2, ensure_ascii=False))

    def _delete(self, chat_id: str, args: list[str], sub, lang: str) -> Reply:
        t = TEXT[lang]
        if not self.store.delete_chat_subscriber(self.channel, chat_id):
            return Reply(t["nothing"])
        return Reply(t["deleted"])
