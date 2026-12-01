"""No key-shaped literal in tests, docs or the site: the `herald-*` rules of .gitleaks.toml, run
inside the Docker gate so it catches a leak without gitleaks installed."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import pytest

from tests.conftest import FIXTURES

ROOT = Path(__file__).resolve().parent.parent
CONFIG = tomllib.loads((ROOT / ".gitleaks.toml").read_text())
RULES = {r["id"]: re.compile(r["regex"]) for r in CONFIG["rules"]}
ALLOWLISTS = [
    ([re.compile(p) for p in a["paths"]], [re.compile(r) for r in a["regexes"]])
    for a in CONFIG["allowlists"]
]
SCANNED = [
    "tests",
    "docs",
    "scripts",
    "site",
    "config.example.json",
    "README.md",
    "README.pt-BR.md",
    "README.es.md",
    "README.fr.md",
    "README.it.md",
    "README.de.md",
]
BINARY = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".webp", ".woff", ".woff2", ".pdf", ".pyc"}


def allowed(path: str, secret: str) -> bool:
    """Same AND condition as gitleaks: the path and the exact value must both be allowlisted."""
    return any(
        any(p.search(path) for p in paths) and any(r.search(secret) for r in regexes)
        for paths, regexes in ALLOWLISTS
    )


def scan(path: str, text: str) -> list[str]:
    return [
        f"{path}:{text.count(chr(10), 0, m.start()) + 1}: {rule_id}"
        for rule_id, rx in RULES.items()
        for m in rx.finditer(text)
        if not allowed(path, m.group(0))
    ]


def files():
    for name in SCANNED:
        top = ROOT / name
        assert top.exists(), f"{name} is missing from the test image (see Dockerfile)"
        for f in [top] if top.is_file() else sorted(top.rglob("*")):
            if f.is_file() and f.suffix.lower() not in BINARY and "__pycache__" not in f.parts:
                yield f


def test_Should_FindNoKeyShapedLiteral_When_ScanningTestsDocsAndSite():
    findings = []
    for f in files():
        findings += scan(f.relative_to(ROOT).as_posix(), f.read_text(errors="ignore"))
    assert findings == [], "key-shaped literals (see CONTRIBUTING.md, Secrets in tests):\n" + (
        "\n".join(findings)
    )


# Samples are assembled from parts at runtime so this file never holds a matching literal.
SAMPLES = {
    "herald-google-api-key": "AI" + "za" + "x" * 35,
    "herald-webhook-signing-secret": "wh" + "sec_" + "QUJD" * 6,
    "herald-stripe-key": "sk" + "_live_" + "a1" * 8,
    "herald-slack-token": "xo" + "xb-" + "1234-abcd-5678",
    "herald-github-token": "gh" + "p_" + "A" * 36,
    "herald-aws-access-key": "AK" + "IA" + "Z" * 16,
    "herald-private-key": "-----BEGIN " + "RSA PRIVATE KEY-----",
}


@pytest.mark.parametrize("rule_id", sorted(SAMPLES))
def test_Should_FlagSample_When_ItMatchesARule(rule_id):
    assert scan("docs/example.md", f"value = {SAMPLES[rule_id]}\n") == [
        f"docs/example.md:1: {rule_id}"
    ]


def test_Should_CoverEveryHeraldRule_When_SamplesAreListed():
    assert set(SAMPLES) == set(RULES)


def test_Should_AllowSpecVector_When_OnlyInItsOwnFile():
    vectors = FIXTURES / "vectors" / "standard-webhooks.json"
    text = vectors.read_text()
    assert scan("tests/fixtures/vectors/standard-webhooks.json", text) == []
    assert scan("tests/test_webhook.py", text) == [
        "tests/test_webhook.py:4: herald-webhook-signing-secret"
    ]
    other = SAMPLES["herald-webhook-signing-secret"]
    assert scan("tests/fixtures/vectors/standard-webhooks.json", other) != []
