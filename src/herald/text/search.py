"""Text and queries for the history index (SQLite FTS5, `unicode61` tokenizer).

`unicode61` takes a run of Japanese or Korean without spaces as one word, so 金利 would never be
found inside 日銀が金利を引き上げ. Herald therefore indexes every character of those scripts as a
word of its own and searches a term as a phrase of its characters, which finds it anywhere.
"""

from __future__ import annotations

import re
import unicodedata

from .match import _TOKEN, _UNSPACED_CHAR

# Letters `unicode61` does not fold with the accents: YATIRIM finds yatırım, zloty finds złoty
_FOLD = str.maketrans("ıİłŁ", "iIlL")
# The parts of a Japanese run that stand on their own (kanji and katakana words, not the kana
# grammar between them), and Korean words
_PARTS = re.compile(
    r"[\u3005-\u3007\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]{2,}|[\u30a0-\u30ff]{2,}|[\uac00-\ud7a3]{2,}"
)


def _normalize(text: str) -> str:
    return unicodedata.normalize("NFKC", text).translate(_FOLD)


def index_text(text: str) -> str:
    return _UNSPACED_CHAR.sub(r" \g<0> ", _normalize(text))


def match_query(query: str) -> str:
    """The FTS5 query for the words of `query`, any of which may match; "" when it has none."""
    terms: list[str] = []
    for word in _TOKEN.findall(_normalize(query)):
        if not _UNSPACED_CHAR.match(word):
            terms.append(word)
            continue
        parts = _PARTS.findall(word)
        # Korean glues one-syllable particles to the noun: 금리를 also looks for 금리
        stems = [p[:-1] for p in parts if len(p) > 2 and "\uac00" <= p[0] <= "\ud7a3"]
        terms += [" ".join(t) for t in (word, *parts, *stems)]
    return " OR ".join(f'"{t}"' for t in dict.fromkeys(terms))
