"""Wire/syndication detection: tag items republished from news agencies."""

from __future__ import annotations

import re

from .urls import domain

# wire id -> (credit patterns, own domains)
WIRES: dict[str, tuple[list[str], list[str]]] = {
    "agencia-brasil": (
        [r"ag[êe]ncia brasil", r"\bebc\b"],
        ["agenciabrasil.ebc.com.br"],
    ),
    "estadao-conteudo": ([r"estad[ãa]o conte[úu]do", r"ag[êe]ncia estado"], []),
    "folhapress": ([r"folhapress"], []),
    "reuters": ([r"\breuters\b", r"\bرويترز\b", r"\bרויטרס\b"], ["reuters.com"]),
    "ap": ([r"\bassociated press\b", r"ap\)", r"\bap photo\b", r"\bأسوشيتد برس\b"], ["apnews.com"]),
    "bloomberg": ([r"\bbloomberg\b(?!\s+l[íi]nea)"], ["bloomberg.com"]),
    "afp": ([r"\bafp\b", r"france[- ]presse", r"\bفرانس برس\b", r"\bأ ?ف ?ب\b"], ["afp.com"]),
    "efe": ([r"\bag[êe]ncia efe\b", r"\befe\b"], ["efe.com"]),
}

# phrasings that mark a credit line, not a mere mention
CREDIT_CONTEXT = (
    r"(?:com informa[çc][õo]es d[aoe]s?|com ag[êe]ncias|fonte:|por|by|via|\(|—|-|"
    r"©|copyright)\s*"
)

_COMPILED = {
    wire: (
        [re.compile(CREDIT_CONTEXT + p, re.I) for p in pats],
        [re.compile(p, re.I) for p in pats],
        doms,
    )
    for wire, (pats, doms) in WIRES.items()
}


def detect_wire(url: str, author: str | None, text: str) -> str | None:
    """Return the wire id when the item is a wire original or a credited copy."""
    host = domain(url)
    for wire, (_, _, doms) in _COMPILED.items():
        if any(host == d or host.endswith("." + d) for d in doms):
            return wire
    if author:
        for wire, (_, bare, _) in _COMPILED.items():
            if any(p.search(author) for p in bare):
                return wire
    head = text[:600]
    tail = text[-400:] if len(text) > 600 else ""
    for wire, (credit, _, _) in _COMPILED.items():
        if any(p.search(head) or (tail and p.search(tail)) for p in credit):
            return wire
    return None


def is_wire_origin(url: str, wire: str | None) -> bool:
    if not wire:
        return False
    host = domain(url)
    return any(host == d or host.endswith("." + d) for d in WIRES[wire][1])
