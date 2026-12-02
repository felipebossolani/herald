"""Keyword/entity matching with accent- and case-insensitive word boundaries."""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache


@lru_cache(maxsize=256)  # the pre-filter matches one item's text against every profile's lists
def fold(text: str) -> str:
    """Lowercase and strip accents: 'Câmara' -> 'camara'."""
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(c for c in nfkd if not unicodedata.combining(c)).lower()


@lru_cache(maxsize=4096)
def _pattern(term: str) -> re.Pattern[str]:
    if term.startswith("re:"):
        return re.compile(term[3:], re.I)
    return re.compile(rf"(?<![\w]){re.escape(fold(term))}(?![\w])")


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
    words = [w for w in re.findall(r"\w+", fold(text)) if w not in _STOP and len(w) > 1]
    if len(words) < 3:
        return set(words)
    return {" ".join(words[i : i + 2]) for i in range(len(words) - 1)} | set(words)


def anchors(text: str) -> set[str]:
    """Language-neutral tokens of a headline: numbers and capitalized names or acronyms.

    They survive translation ("Lagarde", "57", "Nvidia") where ordinary words do not."""
    return {
        fold(w)
        for w in re.findall(r"\w+", text)
        if (w[0].isupper() or w[0].isdigit()) and fold(w) not in _STOP
    }


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)
