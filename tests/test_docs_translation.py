"""docs/pt-BR/ is a full Brazilian Portuguese translation of docs/, file for file.

A translated guide keeps the original's heading structure and its code blocks byte for byte
(commands and config are not translated), its relative links resolve, and a link to another
guide opens the Portuguese one. Change a guide and its translation in the same commit.
"""

from pathlib import Path
from urllib.parse import unquote, urlsplit

import pytest
from markdown_it import MarkdownIt

from tests.test_readme_docs import HTML_LINK, MD_LINK, broken, prose

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
PT = DOCS / "pt-BR"
UNTRANSLATED = {"sources-report.md"}  # generated data: one English page, linked as ../ from pt-BR
ENGLISH = sorted(
    p.relative_to(DOCS).as_posix()
    for p in DOCS.rglob("*.md")
    if p.relative_to(DOCS).parts[0] not in {"briefings", "pt-BR"}
)
GUIDES = [g for g in ENGLISH if g not in UNTRANSLATED]
TRANSLATED = sorted(p.relative_to(PT).as_posix() for p in PT.rglob("*.md"))
MD = MarkdownIt("commonmark", {"html": True}).enable(["table", "strikethrough"])


def tokens(path: Path):
    return MD.parse(path.read_text(encoding="utf-8"))


def headings(path: Path) -> list[str]:
    toks = tokens(path)
    return [
        f"{tok.tag} {toks[i + 1].content}"
        for i, tok in enumerate(toks)
        if tok.type == "heading_open"
    ]


def code_blocks(path: Path) -> list[tuple[str, str]]:
    return [(tok.info, tok.content) for tok in tokens(path) if tok.type in {"fence", "code_block"}]


def test_Should_HaveNoOrphanTranslation_When_GuidesAreListed():
    orphans = sorted(set(TRANSLATED) - set(GUIDES))
    assert not orphans, f"docs/pt-BR/ has {orphans} with no English guide in docs/"


@pytest.mark.parametrize("guide", GUIDES)
def test_Should_TranslateEveryGuide_When_DocsAreAdded(guide):
    assert (PT / guide).is_file(), f"docs/{guide} has no translation: add docs/pt-BR/{guide}"


@pytest.mark.parametrize("guide", GUIDES)
def test_Should_KeepTheHeadingStructure_When_GuideIsTranslated(guide):
    if not (PT / guide).is_file():
        pytest.fail(f"no docs/pt-BR/{guide}")
    english, portuguese = headings(DOCS / guide), headings(PT / guide)
    levels = [h.split(" ", 1)[0] for h in english]
    for n, (en, pt) in enumerate(zip(english, portuguese, strict=False)):
        assert en.split(" ", 1)[0] == pt.split(" ", 1)[0], f"heading {n + 1}: {en!r} vs {pt!r}"
    assert levels == [h.split(" ", 1)[0] for h in portuguese], (
        f"docs/{guide} has {len(english)} headings, docs/pt-BR/{guide} {len(portuguese)}"
    )


@pytest.mark.parametrize("guide", GUIDES)
def test_Should_KeepCodeBlocksByteIdentical_When_GuideIsTranslated(guide):
    if not (PT / guide).is_file():
        pytest.fail(f"no docs/pt-BR/{guide}")
    english, portuguese = code_blocks(DOCS / guide), code_blocks(PT / guide)
    for n, (en, pt) in enumerate(zip(english, portuguese, strict=False)):
        assert en == pt, f"docs/pt-BR/{guide}: code block {n + 1} differs from docs/{guide}"
    assert len(english) == len(portuguese), f"docs/pt-BR/{guide}: code block count differs"


@pytest.mark.parametrize("guide", TRANSLATED)
def test_Should_LinkThePortugueseGuides_When_TranslationLinksOut(guide):
    """Every relative link and #anchor resolves (on GitHub and on the site); a link to a guide
    or to the README opens its Portuguese version when there is one."""
    path = PT / guide
    problems = []
    text = prose(path)
    for url in MD_LINK.findall(text) + HTML_LINK.findall(text):
        parts = urlsplit(url)
        if parts.scheme or url.startswith(("//", "mailto:")):
            continue
        target = (path.parent / unquote(parts.path)).resolve() if parts.path else path
        if problem := broken(target, parts.fragment):
            problems.append(f"{url}: {problem}")
            continue
        if target.is_dir() and (target / "README.md").is_file():
            target = target / "README.md"
        if target == ROOT / "README.md":
            problems.append(f"{url}: link ../../README.pt-BR.md")
        elif target.is_relative_to(DOCS) and not target.is_relative_to(PT):
            twin = PT / target.relative_to(DOCS)
            if target.suffix == ".md" and twin.is_file():
                problems.append(
                    f"{url}: link the Portuguese guide, docs/pt-BR/{twin.relative_to(PT)}"
                )
    assert not problems, f"docs/pt-BR/{guide}:\n" + "\n".join(problems)
