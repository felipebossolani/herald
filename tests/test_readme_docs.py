"""The READMEs are the front page, docs/ holds the reference: both READMEs match, no link is broken."""

import re
import unicodedata
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
REPO_URL = "https://github.com/felipebossolani/herald"
GUIDES = [
    "getting-started",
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
    files = [ROOT / "README.md", ROOT / "README.pt-BR.md", ROOT / "CONTRIBUTING.md"]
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


def test_Should_HaveSameSectionCount_When_ReadmesAreCompared():
    en, pt = h2(ROOT / "README.md"), h2(ROOT / "README.pt-BR.md")
    assert len(en) == len(pt), f"README.md has {en}, README.pt-BR.md has {pt}"
    assert len(en) >= 5


def test_Should_LinkSameTargetsInSameOrder_When_ReadmesAreCompared():
    """Same sections in the same order means the same docs/ links, section by section."""

    def doc_links_per_section(path: Path) -> list[list[str]]:
        sections = re.split(r"^## ", prose(path), flags=re.M)[1:]
        return [
            [u.split("#")[0] for u in MD_LINK.findall(s) if u.startswith(("docs/", "CONTRIB"))]
            for s in sections
        ]

    assert doc_links_per_section(ROOT / "README.md") == doc_links_per_section(
        ROOT / "README.pt-BR.md"
    )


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


def test_Should_LinkEveryGuide_When_ReadmesAreRead():
    for readme in ("README.md", "README.pt-BR.md"):
        text = (ROOT / readme).read_text(encoding="utf-8")
        for guide in GUIDES:
            assert f"](docs/{guide}.md)" in text, f"{readme} does not link docs/{guide}.md"


def test_Should_KeepReadmeShort_When_ReferenceLivesInDocs():
    for readme in ("README.md", "README.pt-BR.md"):
        lines = (ROOT / readme).read_text(encoding="utf-8").count("\n")
        assert lines < 200, f"{readme} has {lines} lines; move reference material to docs/"
