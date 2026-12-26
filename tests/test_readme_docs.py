"""The READMEs are the front page, docs/ holds the reference: all READMEs match, no link is broken."""

import re
import unicodedata
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pytest

ROOT = Path(__file__).resolve().parent.parent
# Every README in switcher order, with the name its language goes by in the switcher line.
LANGUAGES = {
    "README.md": "English",
    "README.pt-BR.md": "Português",
    "README.es.md": "Español",
    "README.fr.md": "Français",
    "README.it.md": "Italiano",
    "README.de.md": "Deutsch",
}
READMES = [name for name in LANGUAGES if (ROOT / name).exists()]
TRANSLATIONS = READMES[1:]
# The guides a README links: the Portuguese one links their translation in docs/pt-BR/.
DOCS_OF = {"README.pt-BR.md": "docs/pt-BR/"}
REPO_URL = "https://github.com/felipebossolani/herald"
GUIDES = [
    "getting-started",
    "install-with-an-agent",
    "configuration",
    "providers",
    "channels",
    "scheduling",
    "sources",
    "mcp",
    "development",
]

FENCE = re.compile(r"^(```|~~~).*?^\1", re.M | re.S)
MD_LINK = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
HTML_LINK = re.compile(r"""\b(?:href|src|srcset)="([^"]+)\"""")
HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$", re.M)
HTML_ID = re.compile(r"""<[^>]+\b(?:id|name)="([^"]+)\"""")


def markdown_files() -> list[Path]:
    files = [ROOT / name for name in READMES] + [ROOT / "CONTRIBUTING.md"]
    return files + sorted((ROOT / "docs").rglob("*.md"))


def prose(path: Path) -> str:
    return FENCE.sub("", path.read_text(encoding="utf-8"))


def slug(heading: str) -> str:
    """GitHub's heading anchor: lowercase, punctuation dropped, spaces to hyphens."""
    text = re.sub(r"<[^>]+>", "", heading)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = unicodedata.normalize("NFC", text).lower()
    text = "".join(c for c in text if c.isalnum() or c in " -_")
    return text.replace(" ", "-")


def anchors(path: Path) -> set[str]:
    text = prose(path)
    seen: dict[str, int] = {}
    found = set(HTML_ID.findall(text))
    for _, heading in HEADING.findall(text):
        base = slug(heading)
        n = seen.get(base, 0)
        found.add(base if n == 0 else f"{base}-{n}")
        seen[base] = n + 1
    return found


def h2(path: Path) -> list[str]:
    return [h for level, h in HEADING.findall(prose(path)) if level == "##"]


def broken(target: Path, fragment: str) -> str | None:
    if not target.exists():
        return f"{target.relative_to(ROOT)} does not exist"
    if fragment and target.suffix == ".md":
        if unicodedata.normalize("NFC", unquote(fragment)).lower() not in anchors(target):
            return f"no #{fragment} in {target.relative_to(ROOT)}"
    return None


def test_Should_KnowEveryReadme_When_TranslationsAreAdded():
    found = {p.name for p in ROOT.glob("README*.md")}
    assert found == set(READMES), f"add {sorted(found - set(READMES))} to LANGUAGES"


@pytest.mark.parametrize("readme", TRANSLATIONS)
def test_Should_HaveSameSectionCount_When_ReadmesAreCompared(readme):
    en, other = h2(ROOT / "README.md"), h2(ROOT / readme)
    assert len(en) == len(other), f"README.md has {en}, {readme} has {other}"
    assert len(en) >= 5


@pytest.mark.parametrize("readme", TRANSLATIONS)
def test_Should_LinkSameTargetsInSameOrder_When_ReadmesAreCompared(readme):
    """Same sections in the same order means the same docs/ links, section by section."""

    def doc_links_per_section(path: Path) -> list[list[str]]:
        sections = re.split(r"^## ", prose(path), flags=re.M)[1:]
        folder = DOCS_OF.get(path.name, "docs/")
        return [
            [
                "docs/" + u.split("#")[0].removeprefix(folder).removeprefix("docs/")
                if u.startswith("docs/")
                else u.split("#")[0]
                for u in MD_LINK.findall(s)
                if u.startswith(("docs/", "CONTRIB"))
            ]
            for s in sections
        ]

    assert doc_links_per_section(ROOT / "README.md") == doc_links_per_section(ROOT / readme)


@pytest.mark.parametrize("readme", READMES)
def test_Should_ListEveryReadmeInOrder_When_LanguageSwitcherIsRead(readme):
    """One switcher line: this README in bold, every other README linked, in LANGUAGES order."""
    expected = " · ".join(
        f"<b>{LANGUAGES[name]}</b>" if name == readme else f'<a href="{name}">{LANGUAGES[name]}</a>'
        for name in READMES
    )
    text = (ROOT / readme).read_text(encoding="utf-8")
    assert f'<p align="center">{expected}</p>' in text


@pytest.mark.parametrize("readme", READMES)
def test_Should_LinkTheSampleBriefingBeforeTheFirstSection_When_ReadmeIsOpened(readme):
    intro = (ROOT / readme).read_text(encoding="utf-8").split("\n## ")[0]
    page = "pt/sample/" if readme == "README.pt-BR.md" else "sample/"
    assert f"](https://herald.day/{page})" in intro.strip().split("\n\n")[-1]


def test_Should_ResolveEveryRelativeLink_When_ReadmesDocsAndContributingAreRead():
    problems = []
    for path in markdown_files():
        text = prose(path)
        for url in MD_LINK.findall(text) + HTML_LINK.findall(text):
            parts = urlsplit(url)
            if parts.scheme or url.startswith(("//", "mailto:")):
                continue
            target = (path.parent / unquote(parts.path)).resolve() if parts.path else path
            if problem := broken(target, parts.fragment):
                problems.append(f"{path.relative_to(ROOT)}: {url}: {problem}")
    assert not problems, "\n".join(problems)


def test_Should_LinkOnlyExistingFilesAndAnchors_When_SitePointsAtTheRepository():
    pattern = re.compile(re.escape(REPO_URL) + r'(?:/blob/main/([^"#]+))?(?:#([^"]+))?"')
    problems = []
    for page in sorted((ROOT / "site").rglob("*.html")):
        for path, fragment in pattern.findall(page.read_text(encoding="utf-8")):
            target = ROOT / (path or "README.md")
            if problem := broken(target, fragment):
                problems.append(f"{page.relative_to(ROOT)}: {problem}")
    assert not problems, "\n".join(problems)


@pytest.mark.parametrize("readme", READMES)
def test_Should_LinkEveryGuide_When_ReadmesAreRead(readme):
    text = (ROOT / readme).read_text(encoding="utf-8")
    folder = DOCS_OF.get(readme, "docs/")
    for guide in GUIDES:
        assert f"]({folder}{guide}.md)" in text, f"{readme} does not link {folder}{guide}.md"


@pytest.mark.parametrize("readme", READMES)
def test_Should_KeepReadmeShort_When_ReferenceLivesInDocs(readme):
    lines = (ROOT / readme).read_text(encoding="utf-8").count("\n")
    assert lines < 200, f"{readme} has {lines} lines; move reference material to docs/"
