"""Onboarding and config edits: categories, delivery times, languages, channels and time zone.

Choices are written to config.json (`profiles.enabled`, `schedule`, `output`,
`notifiers[].enabled`, `timezone`); the AI provider goes to `.env`. The raw JSON is edited (not the interpolated
config), so ${VAR} placeholders and key order survive.
"""

from __future__ import annotations

import json
import re
import shutil
from collections.abc import Callable
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .catalog import load_catalog, select_sources
from .config import (
    Config,
    check_languages,
    herald_command,
    load_config,
    parse_clock,
    parse_weekdays,
)
from .i18n import LANGUAGES, REGIONS
from .pipeline.prefilter import candidates
from .profiles import Profile, parse_profile

# Shortcuts accepted wherever category ids are: a region selects all its categories.
SHORTCUTS = {"br": "brazil", "eu": "europe", "ca": "canada", "world": "global"}
PROVIDERS = [
    "anthropic", "openai", "openrouter", "opencode", "gemini", "ollama", "claude-code", "codex",
    "none",
]  # fmt: skip

Ask = Callable[[str], str]


def all_categories(cfg: Config) -> dict[str, Profile]:
    """Every profile shipped in profiles/, regardless of what is enabled."""
    pdir = cfg.path(cfg.profiles.dir)
    out = {}
    for f in sorted(pdir.glob("*.md")):
        if not f.name.startswith("_"):
            prof = parse_profile(f.read_text(encoding="utf-8"), pdir)
            out[prof.id] = prof
    return out


def require_categories(cfg: Config, config_path: Path) -> dict[str, Profile]:
    """all_categories, or a clear error when the profiles folder is missing or has none."""
    cats = all_categories(cfg)
    if not cats:
        pdir = cfg.path(cfg.profiles.dir)
        problem = "has no category profiles" if pdir.is_dir() else "does not exist"
        raise ValueError(
            f"no categories found: {pdir} {problem}. Set `profiles.dir` in {config_path} "
            "to the profiles folder (a relative path starts at the config file's folder)"
        )
    return cats


def enabled_ids(cfg: Config, cats: dict[str, Profile]) -> list[str]:
    return list(cfg.profiles.enabled) or list(cats)  # empty list means "all"


def resolve(tokens: list[str], cats: dict[str, Profile]) -> list[str]:
    """Expand ids, numbers (1-based, listing order), regions, 'sports' and 'all'."""
    order = list(_ordered(cats))
    out: list[str] = []
    for raw in tokens:
        for tok in re.split(r"[,\s]+", raw.strip().lower()):
            if not tok:
                continue
            region = SHORTCUTS.get(tok, tok)
            if tok == "all":
                picked = order
            elif tok == "sports":
                picked = [c for c in order if c.endswith("-sports")]
            elif region in REGIONS:
                picked = [c for c in order if cats[c].category == region]
            elif tok.isdigit() and 1 <= int(tok) <= len(order):
                picked = [order[int(tok) - 1]]
            elif tok in cats:
                picked = [tok]
            else:
                raise ValueError(
                    f"unknown category {tok!r} (see `{herald_command()} categories list`)"
                )
            out += [c for c in picked if c not in out]
    return out


def _ordered(cats: dict[str, Profile]) -> list[str]:
    rank = {r: n for n, r in enumerate(REGIONS)}
    return sorted(cats, key=lambda c: (rank.get(cats[c].category or "global", 99), c))


def render_list(cats: dict[str, Profile], enabled: list[str], lang: str = "pt-BR") -> str:
    lines, region = [], None
    for n, cid in enumerate(_ordered(cats), 1):
        prof = cats[cid]
        if prof.category != region:
            region = prof.category
            lines.append(f"\n{REGIONS.get(region or 'global', {}).get(lang, region)}")
        mark = "x" if cid in enabled else " "
        name = prof.names.get(lang) or prof.names.get("en") or cid
        lines.append(f"  [{mark}] {n:>2}. {name:<36} {cid}")
    return "\n".join(lines).lstrip("\n")


def read_config(config_path: Path) -> dict:
    return json.loads(config_path.read_text(encoding="utf-8"))


def write_config(config_path: Path, raw: dict) -> None:
    config_path.write_text(json.dumps(raw, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def save_categories(config_path: Path, ids: list[str]) -> None:
    raw = read_config(config_path)
    raw.setdefault("profiles", {})["enabled"] = ids
    write_config(config_path, raw)


def set_env(env_path: Path, key: str, value: str) -> None:
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    for i, line in enumerate(lines):
        if re.match(rf"\s*{re.escape(key)}\s*=", line):
            lines[i] = f"{key}={value}"
            break
    else:
        lines.append(f"{key}={value}")
    env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def shown(path: Path) -> str:
    """A path as the user sees it: relative to the working folder when inside it. In the Docker
    image that folder is /app, mounted from the user's Herald folder, so `/app/.env` is `.env`."""
    try:
        return str(path.resolve().relative_to(Path.cwd().resolve()))
    except ValueError:
        return str(path)


def source_count(config_path: Path) -> int:
    """Sources the next run will fetch for the enabled categories."""
    cfg = load_config(config_path)
    cats = all_categories(cfg)
    enabled = {c: cats[c] for c in enabled_ids(cfg, cats) if c in cats}
    return sum(
        1 for s in select_sources(cfg, load_catalog(cfg)) if candidates(s.route, enabled, s.region)
    )


def ensure_config(config_path: Path) -> bool:
    """Create config.json from config.example.json when missing. Returns True if created."""
    if config_path.exists():
        return False
    example = config_path.parent / "config.example.json"
    if not example.exists():
        example = Path(__file__).resolve().parents[2] / "config.example.json"
    shutil.copyfile(example, config_path)
    env_example, env = example.parent / ".env.example", config_path.parent / ".env"
    if not env.exists() and env_example.exists():
        shutil.copyfile(env_example, env)
    return True


def init(
    config_path: Path,
    ask: Ask = input,
    say: Callable[[str], None] = print,
    categories: list[str] | None = None,
    provider: str | None = None,
) -> int:
    """Interactive onboarding. Flags skip the matching questions (non-interactive use)."""
    if ensure_config(config_path):
        say(f"created {shown(config_path)} from config.example.json")
    env_path = config_path.parent / ".env"
    cfg = load_config(config_path)
    cats = require_categories(cfg, config_path)

    if provider is None:
        say("\nAI provider: " + ", ".join(PROVIDERS))
        say(
            "  (claude-code/codex use your signed-in CLI subscription; none = no AI: stories stay"
            " in their source's language, untranslated)"
        )
        provider = ask("provider [anthropic]: ").strip() or "anthropic"
    if provider not in PROVIDERS:
        raise ValueError(f"unknown provider {provider!r}; choose one of {', '.join(PROVIDERS)}")
    set_env(env_path, "HERALD_AI_PROVIDER", provider)

    if categories is None:
        say(
            "\nCategories (choose numbers, ids or groups: "
            "br, latam, us, eu, apac, oceania, mea, ca, global, topics, sports, all)\n"
        )
        say(render_list(cats, enabled_ids(cfg, cats)))
        answer = ask("\nselect [Enter keeps the marked ones]: ").strip()
        categories = [answer] if answer else enabled_ids(cfg, cats)
    ids = resolve(categories, cats)
    if not ids:
        raise ValueError("choose at least one category")
    save_categories(config_path, ids)

    say(f"\nprovider: {provider} (HERALD_AI_PROVIDER in {shown(env_path)})")
    say(f"categories ({len(ids)}): {', '.join(ids)}")
    say(f"sources to fetch: {source_count(config_path)}")
    herald = herald_command()
    if provider == "none":
        say(
            f"next: `{herald} --dry-run` builds a briefing from the feed text, free; nothing is sent"
        )
    else:
        say(
            f"next: the provider's key in {shown(env_path)} (if it needs one). "
            f"`HERALD_AI_PROVIDER=none {herald} --dry-run` checks the setup for free; a plain "
            f"`{herald} --dry-run` calls the AI provider and spends tokens"
        )
    return 0


CONFIG_KEYS = ("languages", "channels", "timezone", "provider")


def config_command(config_path: Path, key: str, values: list[str]) -> int:
    """`herald config set KEY VALUE...`: the briefing languages, the enabled channels, the
    time zone, or the AI provider (in .env, like `init`). Values are checked before anything
    is written."""
    if not config_path.exists():
        raise ValueError(f"{config_path} not found: run `{herald_command()} init` first")
    raw = read_config(config_path)
    tokens = [t for v in values for t in re.split(r"[,\s]+", v.strip()) if t]
    if not tokens:
        raise ValueError(f"give a value for {key}")
    if key == "provider":
        if len(tokens) != 1 or tokens[0] not in PROVIDERS:
            raise ValueError(
                f"unknown provider {' '.join(tokens)!r}; choose one of {', '.join(PROVIDERS)}"
            )
        env_path = config_path.parent / ".env"
        set_env(env_path, "HERALD_AI_PROVIDER", tokens[0])
        print(f"provider: {tokens[0]} (HERALD_AI_PROVIDER in {shown(env_path)})")
        return 0
    if key == "languages":
        by_lower = {code.lower(): code for code in LANGUAGES}
        langs = list(dict.fromkeys(by_lower.get(t.lower(), t) for t in tokens))
        check_languages(langs, "languages")
        output = raw.setdefault("output", {})
        output["languages"], output["primary"] = langs, langs[0]
        for conf in raw.get("notifiers", []):  # a channel skips a language that isn't written
            conf["languages"] = langs
        done = f"languages: {', '.join(langs)} (primary {langs[0]}, on every channel)"
    elif key == "channels":
        from .notify import NOTIFIERS, _load_plugins

        _load_plugins()
        wanted = list(dict.fromkeys(t.lower() for t in tokens))
        wanted = [] if wanted == ["none"] else wanted
        unknown = [t for t in wanted if t not in NOTIFIERS]
        if unknown:
            raise ValueError(
                f"unknown channel {', '.join(map(repr, unknown))}; "
                f"choose from {', '.join(sorted(NOTIFIERS))}, or none"
            )
        notifiers = raw.get("notifiers", [])
        absent = [t for t in wanted if not any(n.get("type") == t for n in notifiers)]
        if absent:
            raise ValueError(
                f"{config_path} has no {', '.join(absent)} block in `notifiers`; "
                "copy it from config.example.json"
            )
        for conf in notifiers:
            conf["enabled"] = conf.get("type") in wanted
        done = f"channels: {', '.join(wanted) or 'none'}"
    else:
        zone = " ".join(tokens)
        try:
            ZoneInfo(zone)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError(
                f"unknown time zone {zone!r}; use an IANA name such as America/Sao_Paulo "
                "or Europe/Lisbon"
            ) from None
        raw["timezone"] = zone
        done = f"timezone: {zone}"
    write_config(config_path, raw)
    print(done)
    return 0


def render_schedule(cfg: Config, cats: dict[str, Profile]) -> str:
    """`herald schedule`: every category, whether it is on, its time (own or the default)
    and the days, which apply to every edition. Nothing runs without a default time, nor a
    category that is off, so those rows show no days."""
    sched, enabled = cfg.schedule, set(enabled_ids(cfg, cats))
    herald, days = herald_command(), sched.days or "every day"
    if not sched.time:
        days = "not scheduled"
    lines = [f"{'category':<24} {'on/off':<7} {'time':<16} days"]
    for cid in _ordered(cats):
        own = sched.categories.get(cid)
        at = own or (f"{sched.time} (default)" if sched.time else "- (default)")
        on = cid in enabled
        lines.append(f"{cid:<24} {'on' if on else 'off':<7} {at:<16} {days if on else '-'}")
    if not sched.time:
        lines.append(
            "\nnothing is scheduled: no default time yet, set it with "
            f"`{herald} schedule set HH:MM`"
        )
    lines.append(
        f"\ntimes are in {cfg.timezone}; they need a cron entry that calls "
        f"`{herald} run --scheduled` every 15 min"
    )
    return "\n".join(lines)


def schedule_command(config_path: Path, action: str, values: list[str]) -> int:
    """`herald schedule [list|set|reset|days]`: the start times of `run --scheduled`, saved in
    `schedule` in config.json. Turning categories on and off stays with `herald categories`; a
    category that is off keeps its own time for when it is turned back on."""
    if not config_path.exists():
        raise ValueError(f"{config_path} not found: run `{herald_command()} init` first")
    cfg = load_config(config_path)
    cats = require_categories(cfg, config_path)
    herald = herald_command()
    if action == "list":
        if values:
            raise ValueError(f"`{herald} schedule` takes no values; to change it: set, reset, days")
        print(render_schedule(cfg, cats))
        return 0
    if not values:
        usage = {
            "set": f"{herald} schedule set [categories] HH:MM",
            "reset": f"{herald} schedule reset br-sports",
            "days": f"{herald} schedule days 1-5 (or all)",
        }
        raise ValueError(f"missing value: {usage[action]}")
    raw = read_config(config_path)
    sched = raw.setdefault("schedule", {})
    if action == "days":
        value = " ".join(values).strip()
        if value.lower() in ("all", "*"):
            sched.pop("days", None)
            done = "days: every day"
        else:
            try:
                parse_weekdays(value)
            except ValueError:
                raise ValueError(
                    f"use cron weekdays such as 1-5 or 0,6, or all (got {value!r})"
                ) from None
            sched["days"] = value
            done = f"days: {value}"
    elif action == "set":
        *who, at = values
        clock = f"{parse_clock(at):%H:%M}"
        if not who:
            sched["time"] = clock
            done = f"default time: {clock} {cfg.timezone}"
        else:
            picked = resolve(who, cats)
            own = sched.setdefault("categories", {})
            own.update(dict.fromkeys(picked, clock))
            done = f"{', '.join(picked)}: {clock} {cfg.timezone}"
            off = [c for c in picked if c not in enabled_ids(cfg, cats)]
            if off:
                done += (
                    f"\nsaved, but off: {', '.join(off)}; the time applies once turned on "
                    f"(`{herald} categories add`)"
                )
    else:  # reset
        picked = resolve(values, cats)
        own = sched.get("categories") or {}
        for cid in picked:
            own.pop(cid, None)
        if not own:
            sched.pop("categories", None)
        default = sched.get("time") or "not set yet"
        done = f"{', '.join(picked)}: the default time ({default})"
    write_config(config_path, raw)
    print(done)
    if not sched.get("time"):
        print(f"next: the default time, `{herald} schedule set HH:MM`")
    return 0


def categories_command(config_path: Path, action: str, values: list[str], lang: str) -> int:
    if not config_path.exists():
        raise ValueError(f"{config_path} not found: run `{herald_command()} init` first")
    cfg = load_config(config_path)
    cats = require_categories(cfg, config_path)
    current = enabled_ids(cfg, cats)
    if action == "list":
        print(render_list(cats, current, lang))
        return 0
    picked = resolve(values, cats)
    if action == "set":
        new = picked
    elif action == "add":
        new = current + [c for c in picked if c not in current]
    else:  # remove
        new = [c for c in current if c not in picked]
    if not new:
        raise ValueError("at least one category must stay enabled")
    save_categories(config_path, new)
    print(f"categories ({len(new)}): {', '.join(new)}")
    print(f"sources to fetch: {source_count(config_path)}")
    return 0
