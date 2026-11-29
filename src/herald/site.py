"""Static site output: Markdown briefings + index for GitHub Pages (off by default)."""

from __future__ import annotations

from datetime import date

from .config import Config


def publish_site(cfg: Config, day: date, markdown: dict[str, str]) -> None:
    root = cfg.path(cfg.site.dir)
    root.mkdir(parents=True, exist_ok=True)
    for lang, md in markdown.items():
        body = md.split("\n", 1)[1] if md.startswith("# ") else md
        title = md.split("\n", 1)[0].lstrip("# ").strip()
        front = f'---\ntitle: "{title}"\ndate: {day.isoformat()}\nlang: {lang}\n---\n'
        (root / f"{day.isoformat()}.{lang}.md").write_text(front + body, encoding="utf-8")
    write_index(cfg)


def write_index(cfg: Config) -> None:
    root = cfg.path(cfg.site.dir)
    entries = sorted(root.glob("????-??-??.*.md"), reverse=True)
    by_day: dict[str, list[str]] = {}
    for p in entries:
        day, lang, _ = p.name.split(".", 2)
        by_day.setdefault(day, []).append(lang)
    lines = ["---", "title: Herald", "---", "", "# Herald", ""]
    for day, langs in list(by_day.items())[:120]:
        links = " · ".join(f"[{lang}]({day}.{lang}.md)" for lang in sorted(langs, reverse=True))
        lines.append(f"- {day}: {links}")
    (root / "index.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
