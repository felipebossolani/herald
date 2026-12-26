"""Keyword/entity matching with accent- and case-insensitive word boundaries.

Two kinds of script need their own rules. In Indic and Southeast Asian scripts the vowel signs and
tone marks are combining characters: part of the spelling, not accents. Chinese, Japanese, Thai,
Lao, Khmer and Burmese put no spaces between words, and Korean glues particles to them
(삼성전자는, 삼성전자가), so there a "word" is a run of characters without boundaries.
"""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

# Combining marks that spell the word: Indic and Southeast Asian vowel signs, viramas and tone
# marks (U+0900-U+1AAF) and the Japanese voicing marks (か / が)
_SPELLING_MARKS = "".join(
    chr(c)
    for c in [*range(0x900, 0x1AB0), 0x3099, 0x309A]
    if unicodedata.category(chr(c))[0] == "M"
)
_IS_SPELLING_MARK = frozenset(_SPELLING_MARKS)

# Scripts written without spaces, plus Hangul. As the inside of a regex character class.
_UNSPACED = (
    "\u0e00-\u0eff"  # Thai, Lao
    "\u1000-\u109f\u1780-\u17ff"  # Burmese, Khmer
    "\u3005-\u3007\u3040-\u30fa\u30fc-\u30ff"  # 々, kana (not the ・ between words)
    "\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U0003ffff"  # Han
    "\u1100-\u11ff\u3130-\u318f\uac00-\ud7a3"  # Hangul
)
_UNSPACED_CHAR = re.compile(f"[{_UNSPACED}]")
# Runs of one kind, so that "NvidiaのAI半導体" and "57兆円" come apart
_TOKEN = re.compile(rf"[{_UNSPACED}]+|(?:[^\W{_UNSPACED}]|[{_SPELLING_MARKS}])+")
_BEFORE = rf"(?<![^\W{_UNSPACED}])"
_AFTER = rf"(?![^\W{_UNSPACED}]|[{_SPELLING_MARKS}])"


@lru_cache(maxsize=256)  # the pre-filter matches one item's text against every profile's lists
def fold(text: str) -> str:
    """Lowercase, strip accents and width variants: 'Câmara' -> 'camara', 'ＡＩ' -> 'ai'."""
    nfkd = unicodedata.normalize("NFKD", text)
    kept = "".join(c for c in nfkd if c in _IS_SPELLING_MARK or not unicodedata.combining(c))
    return unicodedata.normalize("NFC", kept).lower()  # Hangul syllables and が back in one piece


@lru_cache(maxsize=4096)
def _pattern(term: str) -> re.Pattern[str]:
    if term.startswith("re:"):
        return re.compile(term[3:], re.I)
    folded = fold(term)
    # a term in a script without spaces matches anywhere: トヨタ in トヨタ自動車が
    before = "" if _UNSPACED_CHAR.match(folded[:1]) else _BEFORE
    after = "" if _UNSPACED_CHAR.match(folded[-1:]) else _AFTER
    return re.compile(before + re.escape(folded) + after)


def find_terms(text: str, terms: list[str]) -> list[str]:
    """Return the terms that appear in text. Prefix a term with 're:' for a regex."""
    if not terms:
        return []
    folded = fold(text)
    hits = []
    for t in terms:
        pat = _pattern(t)
        if pat.search(text if t.startswith("re:") else folded):
            hits.append(t)
    return hits


_STOP = set(
    fold(w)
    for w in (
        "a o as os um uma de da do das dos em no na nos nas para por com sem que e é se "
        "ao aos à às mais menos sobre após diz após entre the a an of to in on for and or "
        "is are be with by at from as its it this that after says new "
        # es, fr, it, de, nl, pl, sv: articles, prepositions and conjunctions only
        "el la los las un una del al y en con por para sobre tras "
        "le les une des du et au aux avec pour sur dans selon apres "
        "il lo gli i di della dei delle nel nella con per su tra dopo "
        "der die das den dem des ein eine einer und mit von zu im am auf fur nach "
        "het een en van op voor met naar bij uit "
        "na do od dla po przez oraz "
        "och ett med till pa av for om efter"
    ).split()
)


def shingles(text: str) -> set[str]:
    """Words and word pairs, plus character pairs for the scripts without spaces."""
    words, pairs = [], set()
    for w in _TOKEN.findall(fold(text)):
        if _UNSPACED_CHAR.match(w):
            pairs |= {w[i : i + 2] for i in range(len(w) - 1)}
        elif w not in _STOP and len(w) > 1:
            words.append(w)
    if len(words) >= 3 or pairs:
        pairs |= {" ".join(words[i : i + 2]) for i in range(len(words) - 1)}
    return pairs | set(words)


def anchors(text: str) -> set[str]:
    """Language-neutral tokens of a headline: numbers and capitalized names or acronyms.

    They survive translation ("Lagarde", "57", "Nvidia") where ordinary words do not."""
    return {
        fold(w)
        for w in _TOKEN.findall(text)
        if (w[0].isupper() or w[0].isdigit()) and fold(w) not in _STOP
    }


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)
