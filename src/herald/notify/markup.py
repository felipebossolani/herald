"""Convert Herald's Markdown subset to channel formats (Telegram HTML, HTML, Slack mrkdwn, Teams).

The full email template is in `email_html.py`.
"""

from __future__ import annotations

import html
import re

import markdown as md_lib

from ..pipeline.render import labels

_SECTION = re.compile(r"^## ", re.M)
_LINK = re.compile(r"\[((?:\\\]|[^\]])+)\]\(([^)\s]+)\)")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_ITALIC = re.compile(r"(?<![*\w])\*(?!\s)(.+?)(?<!\s)\*(?![*\w])")
_TAG = re.compile(r"<(a|img)\b[^>]*>", re.IGNORECASE)  # only tags Markdown itself generated
_URL_ATTR = re.compile(r'\b(href|src)="([^"]*)"', re.IGNORECASE)
_SAFE_URL = {
    "href": re.compile(r"^(https?:|mailto:|#)", re.IGNORECASE),
    "src": re.compile(r"^https:", re.IGNORECASE),  # images: https only
}


def _unescape_md(text: str) -> str:
    return text.replace("\\[", "[").replace("\\]", "]")


def _inline_html(text: str) -> str:
    links: list[tuple[str, str]] = []

    def keep(m: re.Match[str]) -> str:
        links.append((_unescape_md(m.group(1)), m.group(2)))
        return f"\x00{len(links) - 1}\x00"

    text = _LINK.sub(keep, text)
    text = html.escape(_unescape_md(text), quote=False)
    text = _BOLD.sub(r"<b>\1</b>", text)
    text = _ITALIC.sub(r"<i>\1</i>", text)
    for i, (label, url) in enumerate(links):
        anchor = f'<a href="{html.escape(url)}">{html.escape(label, quote=False)}</a>'
        text = text.replace(f"\x00{i}\x00", anchor)
    return text


def to_telegram_html(markdown: str) -> str:
    """Telegram supports <b>, <i>, <a>, <code>; everything else must be escaped."""
    out = []
    for line in markdown.splitlines():
        if line.strip() == "---":
            out.append("—")
            continue
        heading = re.match(r"^(#{1,6})\s+(.*)$", line)
        text = heading.group(2) if heading else line
        if text.startswith("- "):
            text = "• " + text[2:]
        text = _inline_html(text)
        out.append(f"<b>{text}</b>" if heading else text)
    return "\n".join(out).strip()


def chunk(text: str, limit: int) -> list[str]:
    """Split on blank lines (story boundaries) so no message exceeds `limit` characters."""
    parts, cur = [], ""
    for block in text.split("\n\n"):
        candidate = f"{cur}\n\n{block}" if cur else block
        if len(candidate) <= limit:
            cur = candidate
            continue
        if cur:
            parts.append(cur)
        while len(block) > limit:  # a single oversized block: hard split on lines
            cut = block.rfind("\n", 0, limit)
            cut = cut if cut > 0 else limit
            parts.append(block[:cut])
            block = block[cut:].lstrip("\n")
        cur = block
    if cur:
        parts.append(cur)
    return parts


def truncate_markdown(markdown: str, lang: str, url: str | None, limit: int) -> str | None:
    """Keep the header and as many whole `## ` sections as fit in `limit` UTF-8 bytes, plus a
    note and a link to the full briefing; None when not even the header fits."""
    starts = [m.start() for m in _SECTION.finditer(markdown)] + [len(markdown)]
    head, total = markdown[: starts[0]].rstrip(), len(starts) - 1
    L = labels(lang)
    for shown in range(total, -1, -1):
        note = L["truncated"].format(shown=shown, total=total)
        if url:
            note += f" [{L['full_briefing']}]({url})"
        out = (head + markdown[starts[0] : starts[shown]]).rstrip() + f"\n\n---\n\n_{note}_\n"
        if len(out.encode()) <= limit:
            return out
    return None


def to_html_fragment(markdown: str) -> str:
    # escape raw HTML first: feed text and model output must never become markup
    out = md_lib.markdown(html.escape(markdown, quote=False), extensions=["sane_lists"])
    return _TAG.sub(_safe_tag, out)


def _safe_tag(m: re.Match[str]) -> str:
    """Neutralize javascript:, data: and similar URLs in <a href> and <img src>."""
    tag = m.group(0)
    for attr in _URL_ATTR.finditer(tag):
        name = attr.group(1).lower()
        url = html.unescape(attr.group(2)).strip()
        if not _SAFE_URL[name].match(url):
            return "" if m.group(1).lower() == "img" else tag.replace(attr.group(0), 'href="#"')
    return tag


def to_slack_mrkdwn(markdown: str) -> str:
    out = []
    for line in markdown.splitlines():
        heading = re.match(r"^(#{1,6})\s+(.*)$", line)
        text = heading.group(2) if heading else line
        text = html.escape(text, quote=False)  # Slack requires &, <, > escaped
        text = _LINK.sub(lambda m: f"<{m.group(2)}|{_unescape_md(m.group(1))}>", text)
        if heading:
            text = f"*{text}*"
        else:
            text = _BOLD.sub("\x01\\1\x01", text)
            text = _ITALIC.sub(r"_\1_", text).replace("\x01", "*")
        out.append(_unescape_md(text))
    return "\n".join(out).strip()


def to_plain_text(markdown: str) -> str:
    """Plain text for channels without markup: links become `label (url)`."""
    out = []
    for line in markdown.splitlines():
        if line.strip() == "---":
            out.append("—")
            continue
        heading = re.match(r"^(#{1,6})\s+(.*)$", line)
        text = heading.group(2) if heading else line
        text = _LINK.sub(lambda m: f"{m.group(1)} ({m.group(2)})", text)
        text = _ITALIC.sub(r"\1", _BOLD.sub(r"\1", text))
        out.append(_unescape_md(text))
    return "\n".join(out).strip()


def to_whatsapp(markdown: str) -> str:
    """WhatsApp formatting: *bold*, _italic_; links become `label (url)`."""
    out = []
    for line in markdown.splitlines():
        if line.strip() == "---":
            out.append("—")
            continue
        heading = re.match(r"^(#{1,6})\s+(.*)$", line)
        text = heading.group(2) if heading else line
        if text.startswith("- "):
            text = "• " + text[2:]
        text = _LINK.sub(lambda m: f"{m.group(1)} ({m.group(2)})", text)
        if heading:
            text = "*" + _BOLD.sub(r"\1", text) + "*"
        else:
            text = _BOLD.sub("\x01\\1\x01", text)
            text = _ITALIC.sub(r"_\1_", text).replace("\x01", "*")
        out.append(_unescape_md(text))
    return "\n".join(out).strip()


def _teams_link(m: re.Match[str]) -> str:
    # Teams Markdown has no escape for brackets inside a link label
    label = m.group(1).replace("\\[", "(").replace("\\]", ")")
    url = m.group(2)
    return f"[{label}]({url})" if re.match(r"^https?://", url, re.IGNORECASE) else label


def to_teams_markdown(text: str) -> str:
    """The Markdown subset Teams renders in an Adaptive Card TextBlock: **bold**, _italic_,
    lists and http(s) links. Headings are not supported there, so callers style them."""
    text = text.replace("{{", "{\u200b{")  # `{{DATE(...)}}` is an Adaptive Card text function
    text = _LINK.sub(_teams_link, text)
    text = _BOLD.sub("\x01\\1\x01", text)
    text = _ITALIC.sub(r"_\1_", text).replace("\x01", "**")
    return _unescape_md(text)


def to_card_html(markdown: str) -> str:
    """Google Chat card text (its simple HTML subset): <b>, <i>, <a href> and <br>.

    Raw text is escaped; only http(s) links survive, others keep just their label.
    """
    text = _LINK.sub(
        lambda m: m.group(0) if re.match(r"^https?://", m.group(2), re.IGNORECASE) else m.group(1),
        markdown,
    )
    lines = [("• " + ln[2:]) if ln.startswith("- ") else ln for ln in text.splitlines()]
    return "<br>".join(_inline_html(ln) for ln in lines)
