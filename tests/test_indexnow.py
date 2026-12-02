"""scripts/indexnow.py: which pages a Pages deploy sends to IndexNow, and the request body."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from tests.conftest import FIXTURES, FakeSecrets

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("indexnow", ROOT / "scripts" / "indexnow.py")
assert _spec and _spec.loader
indexnow = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(indexnow)

SITEMAP = FIXTURES / "indexnow" / "sitemap.xml"
ALL = [
    "https://herald.day/",
    "https://herald.day/pt/",
    "https://herald.day/story/",
    "https://herald.day/pt/story/",
]


@pytest.fixture
def sitemap() -> list[str]:
    return indexnow.sitemap_urls(SITEMAP.read_text())


def test_Should_ReadEveryLoc_When_ParsingTheSitemap(sitemap: list[str]) -> None:
    assert sitemap == ALL  # the hreflang alternates are not pages of their own


def test_Should_SendOnlyThePagesWhoseHtmlChanged(sitemap: list[str]) -> None:
    changed = ["site/index.html", "site/pt/story/index.html", "src/herald/cli.py"]
    assert indexnow.changed_urls(changed, sitemap) == [
        "https://herald.day/",
        "https://herald.day/pt/story/",
    ]


@pytest.mark.parametrize(
    "shared", ["site/style.css", "site/sitemap.xml", "site/copy.js", "site/social-card.png"]
)
def test_Should_SendTheWholeSitemap_When_ASharedFileChanged(
    sitemap: list[str], shared: str
) -> None:
    assert indexnow.changed_urls(["site/story/index.html", shared], sitemap) == ALL


def test_Should_SendNothing_When_OnlyTheAgentFilesChanged(sitemap: list[str]) -> None:
    assert indexnow.changed_urls(["site/install.md", "site/llms.txt"], sitemap) == []


def test_Should_SendTheWholeSitemap_When_TheDiffIsUnknown(sitemap: list[str]) -> None:
    assert indexnow.changed_urls(None, sitemap) == ALL  # manual run, first push, force push


@pytest.mark.parametrize(
    "changed",
    [
        [],
        ["site/404.html"],
        ["docs/brand/logo.svg", ".github/workflows/pages.yml", "README.md"],
    ],
)
def test_Should_SendNothing_When_NoIndexablePageChanged(
    sitemap: list[str], changed: list[str]
) -> None:
    assert indexnow.changed_urls(changed, sitemap) == []


def test_Should_MapEverySitePageToItsSitemapUrl() -> None:
    """The mapping agrees with the real site: each page's URL is the one its sitemap lists."""
    sitemap = indexnow.sitemap_urls((ROOT / "site" / "sitemap.xml").read_text())
    pages = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "site").rglob("index.html"))
    urls = indexnow.changed_urls(pages, sitemap)
    assert len(urls) == len(pages)
    assert sorted(urls) == sorted(sitemap)


def test_Should_PointTheKeyLocationAtTheSiteRoot() -> None:
    key = FakeSecrets.hex(16)
    body = indexnow.request_body(ALL[:1], key, "https://herald.day/")
    assert body == {
        "host": "herald.day",
        "key": key,
        "keyLocation": f"https://herald.day/{key}.txt",
        "urlList": ["https://herald.day/"],
    }


def test_Should_PrintTheRequestBody_When_APageChanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    key = FakeSecrets.hex(16)
    monkeypatch.setenv("INDEXNOW_KEY", key)
    changed = tmp_path / "changed.txt"
    changed.write_text("site/pt/index.html\n.github/workflows/pages.yml\n")

    assert indexnow.main(["--sitemap", str(SITEMAP), "--changed", str(changed)]) == 0

    out = capsys.readouterr()
    assert json.loads(out.out) == indexnow.request_body(
        ["https://herald.day/pt/"], key, "https://herald.day/"
    )
    assert "https://herald.day/pt/" in out.err and key not in out.err


def test_Should_SendTheWholeSitemap_When_NoDiffIsGiven(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("INDEXNOW_KEY", FakeSecrets.hex(16))
    assert indexnow.main(["--sitemap", str(SITEMAP)]) == 0
    assert json.loads(capsys.readouterr().out)["urlList"] == ALL


def test_Should_PrintNothing_When_NoIndexablePageChanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("INDEXNOW_KEY", FakeSecrets.hex(16))
    changed = tmp_path / "changed.txt"
    changed.write_text("docs/brand/logo.svg\n")

    assert indexnow.main(["--sitemap", str(SITEMAP), "--changed", str(changed)]) == 0
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("key", ["", "short", "has/slash-in-it", "x" * 129])
def test_Should_Fail_When_TheKeyIsMissingOrInvalid(
    key: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("INDEXNOW_KEY", key)
    assert indexnow.main(["--sitemap", str(SITEMAP)]) == 2
    assert capsys.readouterr().out == ""
