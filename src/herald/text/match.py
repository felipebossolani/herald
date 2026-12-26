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

# Letters that one word is written with in different ways. NFKD already takes the hamza off the
# alef and drops the vowel marks of Arabic and Hebrew.
_VARIANTS = str.maketrans(
    {
        "ı": "i",  # Turkish: FAİZ KARARI and Faiz kararı
        "ى": "ي",  # alef maksura, written for yeh in Egypt
        "ی": "ي",  # Persian yeh
        "ک": "ك",  # Persian kaf
        "ة": "ه",  # teh marbuta
        "״": '"',  # gershayim and geresh, typed as quotes: צה״ל and צה"ל
        "׳": "'",
        "ـ": None,  # tatweel only stretches the word
    }
    # joiners and direction marks, invisible inside or around a word
    | dict.fromkeys(
        "\u200c\u200d\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
    )
    | {c: str(i % 10) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹")}
)


@lru_cache(maxsize=256)  # the pre-filter matches one item's text against every profile's lists
def fold(text: str) -> str:
    """Lowercase, strip accents and unify width and spelling variants: 'Câmara' -> 'camara',
    'ＡＩ' -> 'ai'."""
    nfkd = unicodedata.normalize("NFKD", text)
    kept = "".join(c for c in nfkd if c in _IS_SPELLING_MARK or not unicodedata.combining(c))
    # NFC puts Hangul syllables and が back in one piece
    return unicodedata.normalize("NFC", kept).lower().translate(_VARIANTS)


# Arabic and Hebrew write "and", "in", "to" and "the" joined to the next word (وبالسعودية,
# בישראל). Terms of three letters or more match with them.
_ARABIC_PREFIX = "[وف]?(?:[بك]?ال|لل|[بكل])?"
_HEBREW_PREFIX = "[ושהבלמכ]{0,2}"


def _with_prefix(folded: str) -> str:
    if len(folded) >= 3 and "\u0621" <= folded[0] <= "\u064a":
        if folded.startswith("ال") and len(folded) >= 5:  # "to the" drops the alef: للسعودية
            return f"[وف]?(?:[بك]?ال|لل){re.escape(folded[2:])}"
        return _ARABIC_PREFIX + re.escape(folded)
    if len(folded) >= 3 and "א" <= folded[0] <= "ת":
        return _HEBREW_PREFIX + re.escape(folded)
    return re.escape(folded)


def _as_written(term: str) -> bool:
    """Matched in capitals only: AI, EU or US is also a word in several
    languages (Portuguese "eu", Vietnamese "ai")."""
    return len(term) <= 2 and term.isalpha() and term.isupper()


@lru_cache(maxsize=4096)
def _written_pattern(term: str) -> re.Pattern[str]:
    return re.compile(_BEFORE + re.escape(term) + _AFTER)


@lru_cache(maxsize=4096)
def _pattern(term: str) -> re.Pattern[str]:
    if term.startswith("re:"):
        return re.compile(term[3:], re.I)
    if _as_written(term):
        return _written_pattern(term)
    folded = fold(term)
    # a term in a script without spaces matches anywhere: トヨタ in トヨタ自動車が
    before = "" if _UNSPACED_CHAR.match(folded[:1]) else _BEFORE
    after = "" if _UNSPACED_CHAR.match(folded[-1:]) else _AFTER
    return re.compile(before + _with_prefix(folded) + after)


def find_terms(text: str, terms: list[str]) -> list[str]:
    """Return the terms that appear in text. Prefix a term with 're:' for a regex."""
    if not terms:
        return []
    folded = fold(text)
    hits = []
    for t in terms:
        if t.startswith("re:"):
            subject = text
        else:
            subject = unicodedata.normalize("NFKC", text) if _as_written(t) else folded
        if _pattern(t).search(subject):
            hits.append(t)
    return hits


def find_tickers(text: str, tickers: list[str]) -> list[str]:
    """Tickers in text, in capitals only: many are also words (NU, ALL, NOW)."""
    written = unicodedata.normalize("NFKC", text)
    return [t for t in tickers if _written_pattern(t.upper()).search(written)]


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
        "och ett med till pa av for om efter "
        # tr, ar, he
        "ve ile bir bu da de mi icin gibi daha cok ama olarak sonra "
        "في من على إلى عن مع أن إن ما لا هذا هذه التي الذي بعد قبل بين كما أو ثم "
        "של על את עם לא זה זו הוא היא כי גם או אל אחרי לפני בין כל יותר"
    ).split()
)


# "بـ57 مليار", "ב-2026": a preposition joined to a number is not part of it
_GLUED_NUMBER = re.compile(r"(?<=[א-ת\u0621-\u0652])(?=\d)")


def _words(text: str) -> list[str]:
    return _TOKEN.findall(_GLUED_NUMBER.sub(" ", text))


def shingles(text: str) -> set[str]:
    """Words and word pairs, plus character pairs for the scripts without spaces."""
    words, pairs = [], set()
    for w in _words(fold(text)):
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
        fold(w) for w in _words(text) if (w[0].isupper() or w[0].isdigit()) and fold(w) not in _STOP
    }


_CASELESS = re.compile(r"[א-ת\u0621-\u064a]")
_YEAR = re.compile(r"(?:19|20)\d\d")


def shared_names(a: str, b: str, enough: int = 2) -> bool:
    """Two headlines in different languages have `enough` anchors in common.

    Arabic and Hebrew have no capitals and transliterate the names, so of the anchors only the
    numbers are left there: one is enough, unless it is a year."""
    shared = anchors(a) & anchors(b)
    if len(shared) >= enough:
        return True
    if not (_CASELESS.search(a) or _CASELESS.search(b)):
        return False
    return any(w.isdigit() and not _YEAR.fullmatch(w) for w in shared)


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)
