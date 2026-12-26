"""Assert what Mailpit received in `scripts/e2e-local.sh email` (run inside the runtime image).

    check_email.py <mailpit base url>

One subscriber per output language, so one message each, with: the subject in that language, a
plain-text part, an HTML part with `<html lang="...">`, and in the raw headers a literal
`List-Unsubscribe: <https://...>` (no RFC 2047 encoded-words) plus RFC 8058 one-click
`List-Unsubscribe-Post`. Prints one line per language; exits 1 on any failure.
"""

from __future__ import annotations

import sys

import httpx

SUBJECTS = {
    "pt-BR": "Herald — segunda-feira, 30 de novembro de 2026",
    "en": "Herald — Monday, November 30, 2026",
    "es": "Herald — lunes, 30 de noviembre de 2026",
    "fr": "Herald — lundi 30 novembre 2026",
    "it": "Herald — lunedì 30 novembre 2026",
    "de": "Herald — Montag, 30. November 2026",
    "nl": "Herald — maandag 30 november 2026",
    "pl": "Herald — poniedziałek, 30 listopada 2026",
    "tr": "Herald — 30 Kasım 2026 Pazartesi",
    "id": "Herald — Senin, 30 November 2026",
    "ja": "Herald — 2026年11月30日（月）",
    "ko": "Herald — 2026년 11월 30일 월요일",
}


def address(lang: str) -> str:
    return f"e2e-{lang.lower()}@example.com"


def check(client: httpx.Client, lang: str, summaries: list[dict]) -> list[str]:
    mine = [m for m in summaries if any(t["Address"] == address(lang) for t in m["To"])]
    if len(mine) != 1:
        return [f"{len(mine)} messages to {address(lang)}"]
    msg = client.get(f"/api/v1/message/{mine[0]['ID']}").raise_for_status().json()
    raw = client.get(f"/api/v1/message/{mine[0]['ID']}/raw").raise_for_status().text
    head = raw.replace("\r\n", "\n").split("\n\n", 1)[0].split("\n")
    checks = {
        "subject": msg["Subject"] == SUBJECTS[lang],
        "text part": len(msg["Text"].strip()) > 200,
        "html part": f'<html lang="{lang}"' in msg["HTML"],
        "List-Unsubscribe literal": any(
            line.startswith("List-Unsubscribe: <https://") for line in head
        ),
        "List-Unsubscribe-Post one-click": "List-Unsubscribe-Post: List-Unsubscribe=One-Click"
        in head,
        "Mailpit unsubscribe check": not (msg.get("ListUnsubscribe") or {}).get("Errors"),
    }
    return [name for name, ok in checks.items() if not ok]


def main(base: str) -> int:
    failed = 0
    with httpx.Client(base_url=base, timeout=10) as client:
        summaries = client.get("/api/v1/messages").raise_for_status().json()["messages"]
        for lang in SUBJECTS:
            problems = check(client, lang, summaries)
            failed += bool(problems)
            print(f"  email {lang:6} {'FAIL: ' + ', '.join(problems) if problems else 'ok'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
