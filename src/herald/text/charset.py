"""Character sets of feeds and pages: what publishers declare against what they send.

East Asian sites declare the old standard and write its vendor superset (①, 髙 or 똠 are not in
Shift_JIS or EUC-KR), and feeds that cut summaries by bytes leave half a character behind. Either
one makes a strict decoder give up on the declared charset and guess a wrong one for every title.
"""

from __future__ import annotations

import codecs
import re

_SUPERSET = {
    "shift_jis": "cp932",
    "euc_kr": "cp949",
    "gb2312": "gb18030",
    "gbk": "gb18030",
    "big5": "big5hkscs",
}
_XML_DECLARATION = re.compile(r"^\s*<\?xml[^>]*\?>")
_DECLARED = re.compile(
    rb"""<\?xml[^>]*\bencoding=["']([\w.:-]+)|<meta[^>]*\bcharset=["']?\s*([\w.:-]+)""", re.I
)
HEAD = 4096  # where a declaration can be
MAX_LOSS = 0.3  # unreadable share of the non-ASCII characters that still is the right charset


def _codec(name: str) -> str | None:
    """Python's codec for a declared charset, widened to the superset publishers really use."""
    try:
        codec = codecs.lookup(name).name
    except LookupError:
        return None
    return _SUPERSET.get(codec, codec)


def declared(content: bytes) -> str | None:
    """The codec named by an XML declaration or an HTML <meta>, None without a known one."""
    m = _DECLARED.search(content[:HEAD])
    return _codec((m[1] or m[2]).decode("ascii")) if m else None


def page_charset(content: bytes) -> str:
    """Charset of a page whose HTTP header names none (httpx assumes UTF-8)."""
    return declared(content) or "utf-8"


def repair_feed(content: bytes) -> bytes:
    """The feed as valid UTF-8 when its declared charset is right but a strict decoder would
    reject it; any other feed is returned as it came."""
    codec = declared(content) or "utf-8"
    if codec != "utf-8" and codec not in _SUPERSET.values():
        return content
    try:
        text = content.decode("utf-8")
        if codec == "utf-8":
            return content
    except UnicodeDecodeError:
        text = content.decode(codec, "replace")
        lost = text.count("\ufffd")
        if lost > MAX_LOSS * sum(c > "\x7f" for c in text):
            return content  # another charset altogether: let feedparser guess
    return ('<?xml version="1.0" encoding="utf-8"?>' + _XML_DECLARATION.sub("", text)).encode()
