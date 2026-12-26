"""latam-* and eu-* rubrics name every covered country and hold small countries to the same bar."""

from pathlib import Path

import pytest

from herald.catalog import load_catalog
from herald.config import load_config
from herald.models import Story
from herald.onboarding import all_categories
from herald.pipeline.prompts import scoring_system, scoring_user
from tests.conftest import make_item

ROOT = Path(__file__).parent.parent
LATAM = ["latam-economy", "latam-politics", "latam-tech"]
EU = ["eu-economy", "eu-markets", "eu-politics", "eu-regulatory", "eu-sports"]
# every country the latam*/europe* catalogs carry, today or after the coverage issues land
LATAM_NAMES = {
    "AR": "Argentina", "BO": "Bolivia", "CL": "Chile", "CO": "Colombia", "EC": "Ecuador",
    "GY": "Guyana", "PY": "Paraguay", "PE": "Peru", "SR": "Suriname", "UY": "Uruguay",
    "VE": "Venezuela", "MX": "Mexico", "BZ": "Belize", "CR": "Costa Rica", "SV": "El Salvador",
    "GT": "Guatemala", "HN": "Honduras", "NI": "Nicaragua", "PA": "Panama", "BS": "Bahamas",
    "BB": "Barbados", "CU": "Cuba", "DO": "Dominican Republic", "HT": "Haiti", "JM": "Jamaica",
    "PR": "Puerto Rico", "TT": "Trinidad and Tobago",
}  # fmt: skip
EU_NAMES = {
    "GB": "UK", "IE": "Ireland", "ES": "Spain", "PT": "Portugal", "AD": "Andorra",
    "FR": "France", "BE": "Belgium", "LU": "Luxembourg", "CH": "Switzerland", "MC": "Monaco",
    "IT": "Italy", "MT": "Malta", "SM": "San Marino", "VA": "Vatican", "DE": "Germany",
    "AT": "Austria", "LI": "Liechtenstein", "NL": "Netherlands", "DK": "Denmark",
    "SE": "Sweden", "NO": "Norway", "FI": "Finland", "IS": "Iceland", "EE": "Estonia",
    "LV": "Latvia", "LT": "Lithuania", "PL": "Poland", "CZ": "Czechia", "SK": "Slovakia",
    "HU": "Hungary", "RO": "Romania", "BG": "Bulgaria", "SI": "Slovenia", "HR": "Croatia",
    "UA": "Ukraine", "MD": "Moldova", "BY": "Belarus", "AL": "Albania",
    "BA": "Bosnia and Herzegovina", "XK": "Kosovo", "ME": "Montenegro",
    "MK": "North Macedonia", "RS": "Serbia", "GR": "Greece", "CY": "Cyprus",
}  # fmt: skip
NAMES = LATAM_NAMES | EU_NAMES


@pytest.fixture(scope="module")
def cfg():
    return load_config(ROOT / "config.example.json")


@pytest.fixture(scope="module")
def cats(cfg):
    return all_categories(cfg)


def _countries(cfg, prefix: str, profiles: list[str]) -> set[str]:
    codes = set()
    for s in load_catalog(cfg):
        routes = [s.route] if isinstance(s.route, str) else s.route
        if s.file.startswith(prefix) and set(routes) & set(profiles) and s.country:
            codes.add(s.country)
    return codes - {"EU"}


@pytest.mark.parametrize(
    ("prefix", "profiles", "named_in"),
    [
        ("latam", LATAM, ["latam-economy", "latam-politics"]),
        ("europe", EU, ["eu-economy", "eu-politics"]),
    ],
)
def test_Should_NameEveryCatalogCountry_When_ScoringTheRegion(
    cfg, cats, prefix, profiles, named_in
):
    codes = _countries(cfg, prefix, profiles)
    assert codes
    for pid in named_in:
        prompt = " ".join(scoring_system(cats[pid]).split())
        for code in codes:
            assert code in NAMES, f"add {code} to NAMES and to the {pid} rubric"
            assert NAMES[code] in prompt, (pid, code)


@pytest.mark.parametrize(
    ("names", "profiles"),
    [(LATAM_NAMES, ["latam-economy", "latam-politics"]), (EU_NAMES, ["eu-economy", "eu-politics"])],
)
def test_Should_NameEveryPlannedCountry_When_ScoringTheRegion(cats, names, profiles):
    for pid in profiles:
        prompt = " ".join(scoring_system(cats[pid]).split())
        for code, name in names.items():
            assert name in prompt, (pid, code)


@pytest.mark.parametrize("pid", LATAM + EU)
def test_Should_HoldSmallCountriesToTheSameBar_When_Scoring(cats, pid):
    p = cats[pid]
    rubric = p.section("Scoring rubric")
    assert rubric in scoring_system(p)
    assert "by its reach, not by the" in rubric
    assert "stays at 5 or below" in rubric
    assert p.threshold == 6.0


@pytest.mark.parametrize("pid", LATAM)
def test_Should_KeepSpanishAndPortugueseKeywords_When_ProfileIsLatam(cats, pid):
    assert cats[pid].keyword_languages == ["es", "pt", "en"]
    assert len(cats[pid].keywords) >= 15


def test_Should_SendTheRubricAndTheStory_When_ScoringASmallCountryStory(cats):
    it = make_item(
        "Banco Central del Paraguay sube la tasa por sorpresa", source="abc-py", lang="es"
    )
    story = Story(id="s1", primary=it, members=[it])
    system = scoring_system(cats["latam-economy"])
    assert "Paraguay" in system and "Itaipú" in system
    assert "Banco Central del Paraguay" in scoring_user([("s1", story)], cats["latam-economy"])
