"""Official API plugins and calendar providers against recorded responses.

SEC, FRED and Congress fixtures are hand-built from the documented response formats
(those APIs need a contact User-Agent or an API key to record)."""

import io
import json
import zipfile
from datetime import UTC, date, datetime, timedelta

from herald.calendar import is_business_day, next_business_day
from herald.calendar.providers import BLS, FOMC, IBGE, Focus
from herald.config import Watchlists
from herald.sources.official.bcb import BCBCopom, BCBFocus, BCBNormativos, BCBSgs
from herald.sources.official.brazil import CamaraVotes, CVMFilings, IBGEReleases, SenadoVotes
from herald.sources.official.us import CongressBills, FederalRegister, FredSeries, SecEdgar8K
from tests.conftest import FIXTURES, make_ctx, spec

LONG_AGO = datetime(2000, 1, 1, tzinfo=UTC)


def load(rel):
    return json.loads((FIXTURES / rel).read_text(encoding="utf-8"))


def plugin(cls, ctx, **kw):
    return cls(spec(cls.type, type=cls.type, **kw), ctx.fetcher, ctx.cfg.watchlists)


def test_Should_SummarizeMedianChanges_When_ParsingFocus(ctx):
    rows = load("official/focus.json")["value"]
    latest = max(r["Data"] for r in rows)
    items = plugin(BCBFocus, ctx).parse(rows, LONG_AGO)
    survey = datetime.fromisoformat(latest).replace(tzinfo=UTC)
    if survey + timedelta(days=4) > datetime.now(UTC) + timedelta(days=1):
        assert items == []  # report not published yet
        return
    assert len(items) == 1
    it = items[0]
    assert it.title.startswith("Boletim Focus: mediana para IPCA")
    assert "IPCA 2026" in it.lede and it.published_at.weekday() == 0


def test_Should_ReportLatestValueAndPrevious_When_ParsingSgs(ctx):
    data = load("official/sgs_433.json")
    series = {"code": 433, "name": "IPCA (variação mensal)", "unit": "%"}
    items = plugin(BCBSgs, ctx).parse(series, data, LONG_AGO)
    assert len(items) <= 1
    for it in items:
        assert "anterior" in it.lede and it.url.endswith(data[-1]["data"])


def test_Should_EmitStatementsAndMinutes_When_ParsingCopom(ctx):
    items = plugin(BCBCopom, ctx).parse(
        load("official/copom_comunicados.json"), load("official/copom_atas.json"), LONG_AGO
    )
    kinds = {i.meta["kind"] for i in items}
    assert kinds == {"statement", "minutes"}
    assert any("Selic" in i.title for i in items)


def test_Should_FilterNormativeTypes_When_ParsingNormativos(ctx):
    data = load("official/normativos.json")
    src = plugin(BCBNormativos, ctx, options={"types": ["Comunicado"]})
    items = src.parse(data, LONG_AGO)
    assert items and all(i.meta["kind"] == "Comunicado" for i in items)
    assert all("exibenormativo?tipo=Comunicado&numero=" in i.url for i in items)
    assert plugin(BCBNormativos, ctx, options={"types": ["Nada"]}).parse(data, LONG_AGO) == []


def test_Should_ParseBrazilTimeAsUtc_When_ParsingIbgeReleases(ctx):
    items = plugin(IBGEReleases, ctx).parse(load("official/ibge_news.json"), LONG_AGO)
    assert len(items) == 10
    assert all(i.published_at.tzinfo is not None and i.lede for i in items)


def test_Should_SkipProceduralVotes_When_ParsingCamara(ctx):
    items = plugin(CamaraVotes, ctx).parse(load("official/camara.json"), LONG_AGO)
    assert all("redação final" not in i.lede.lower() for i in items)
    assert all(i.title.startswith("Câmara: ") for i in items)


def test_Should_DedupSameMatterSameDay_When_ParsingSenado(ctx):
    items = plugin(SenadoVotes, ctx).parse(load("official/senado.json"), LONG_AGO)
    keys = [(i.title.split(":")[0], i.published_at.date()) for i in items]
    assert items and len(keys) == len(set(keys))


def _ipe_zip(rows):
    header = "CNPJ_Companhia;Nome_Companhia;Codigo_CVM;Data_Referencia;Categoria;Tipo;Especie;Assunto;Data_Entrega;Link_Download"
    body = "\n".join(";".join(r) for r in rows)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("ipe_cia_aberta_2026.csv", (header + "\n" + body).encode("latin-1"))
    return buf.getvalue()


def test_Should_KeepOnlyWatchlistMaterialFacts_When_ParsingCvm(ctx):
    today = date.today().isoformat()
    data = _ipe_zip(
        [
            [
                "60.872.504/0001-23",
                "ITAU UNIBANCO HOLDING S.A.",
                "19348",
                today,
                "Fato Relevante",
                "",
                "",
                "Aquisição de participação",
                today,
                "https://www.rad.cvm.gov.br/ENET/a",
            ],
            [
                "33.000.167/0001-01",
                "PETROLEO BRASILEIRO S.A. PETROBRAS",
                "9512",
                today,
                "Fato Relevante",
                "",
                "",
                "Dividendos",
                today,
                "https://www.rad.cvm.gov.br/ENET/b",
            ],
            [
                "60.872.504/0001-23",
                "ITAU UNIBANCO HOLDING S.A.",
                "19348",
                today,
                "Comunicado ao Mercado",
                "",
                "",
                "Outro",
                today,
                "https://www.rad.cvm.gov.br/ENET/c",
            ],
        ]
    )
    src = CVMFilings(
        spec("cvm", type="cvm_filings"), ctx.fetcher, Watchlists(companies=["Itaú Unibanco"])
    )
    items = src.parse(data, datetime.now(UTC) - timedelta(days=1))
    assert [i.url for i in items] == ["https://www.rad.cvm.gov.br/ENET/a"]
    everything = CVMFilings(spec("cvm", type="cvm_filings", options={"all": True}), ctx.fetcher)
    assert len(everything.parse(data, datetime.now(UTC) - timedelta(days=1))) == 2


def test_Should_LabelItemCodes_When_Parsing8K(ctx):
    now = datetime.now(UTC)
    data = {
        "cik": "1652044",
        "name": "Alphabet Inc.",
        "filings": {
            "recent": {
                "form": ["8-K", "10-Q", "8-K"],
                "acceptanceDateTime": [now.strftime("%Y-%m-%dT%H:%M:%S.000Z")] * 2
                + [(now - timedelta(days=10)).strftime("%Y-%m-%dT%H:%M:%S.000Z")],
                "accessionNumber": ["0001652044-26-000001", "x", "0001652044-26-000002"],
                "primaryDocument": ["goog-8k.htm", "q.htm", "old.htm"],
                "items": ["2.02,9.01", "", "5.02"],
            }
        },
    }
    items = plugin(SecEdgar8K, ctx).parse("GOOGL", data, now - timedelta(days=1))
    assert len(items) == 1
    assert items[0].title == "Alphabet Inc. (GOOGL) 8-K: results of operations"
    assert items[0].url.endswith("/1652044/000165204426000001/goog-8k.htm")


def test_Should_EmitObservation_When_FredSeriesUpdatedInWindow(ctx):
    now = datetime.now(UTC)
    local = now - timedelta(hours=5)
    meta = {"seriess": [{"id": "UNRATE", "last_updated": local.strftime("%Y-%m-%d %H:%M:%S-05")}]}
    obs = {
        "observations": [
            {"date": "2026-10-01", "value": "4.3"},
            {"date": "2026-09-01", "value": "4.2"},
        ]
    }
    s = {"id": "UNRATE", "name": "US unemployment rate", "unit": "%"}
    items = plugin(FredSeries, ctx).parse(s, meta, obs, now - timedelta(days=1))
    assert items[0].title == "US unemployment rate: 4.3% (2026-10)"
    assert "previous 4.2%" in items[0].lede
    assert plugin(FredSeries, ctx).parse(s, meta, obs, now + timedelta(hours=1)) == []


def test_Should_ParseRules_When_ParsingFederalRegister(ctx):
    items = plugin(FederalRegister, ctx).parse(load("official/fedreg.json"), LONG_AGO)
    assert items and all(i.title.startswith(("Final rule", "Proposed rule")) for i in items)


def test_Should_FilterBillsByKeyword_When_ParsingCongress(ctx):
    today = date.today().isoformat()
    data = {
        "bills": [
            {
                "congress": 119,
                "type": "HR",
                "number": "1",
                "title": "GENIUS stablecoin framework",
                "latestAction": {"actionDate": today, "text": "Passed House"},
            },
            {
                "congress": 119,
                "type": "S",
                "number": "2",
                "title": "Post office naming",
                "latestAction": {"actionDate": today, "text": "Referred"},
            },
        ]
    }
    items = plugin(CongressBills, ctx).parse(data, datetime.now(UTC) - timedelta(days=1))
    assert [i.url for i in items] == ["https://www.congress.gov/bill/119th-congress/house-bill/1"]


def test_Should_FollowB3Holidays_When_CheckingBusinessDays():
    assert not is_business_day(date(2026, 11, 20), "B3")  # Consciência Negra
    assert not is_business_day(date(2026, 11, 28), "B3")  # Saturday
    assert is_business_day(date(2026, 11, 30), "B3")
    assert next_business_day(date(2026, 12, 25), "B3") == date(2026, 12, 28)


async def test_Should_ShiftFocusToNextBusinessDay_When_MondayIsHoliday(ctx):
    events = await Focus(ctx).upcoming(date(2027, 2, 6), 3)  # Carnival Monday 2027-02-08
    assert [e.date for e in events] == [date(2027, 2, 10)]


def test_Should_ParseMeetingEndDates_When_ParsingFomcPage():
    html = (FIXTURES / "calendar/fomc.html").read_text(encoding="utf-8")
    events = FOMC.parse(html)
    dates = {e.date for e in events}
    assert date(2026, 1, 28) in dates and len(events) >= 8
    assert all(e.country == "US" and e.time == "14:00" for e in events)


def test_Should_KeepMarketMovingReleases_When_ParsingIbgeCalendar(ctx):
    events = IBGE(ctx).parse(load("calendar/ibge_calendario.json"))
    assert all(e.title.startswith("IBGE: ") for e in events)
    assert not any("Abate" in e.title for e in events)


def test_Should_MapFredReleaseIds_When_ParsingBlsDates(ctx):
    data = {
        "release_dates": [
            {"release_id": 10, "release_name": "Consumer Price Index", "date": "2026-12-10"},
            {"release_id": 999, "release_name": "Other", "date": "2026-12-11"},
        ]
    }
    events = BLS(ctx).parse(data)
    assert [(e.date, e.title) for e in events] == [
        (date(2026, 12, 10), "BLS: Consumer Price Index (CPI)")
    ]


async def test_Should_SkipFredCalendars_When_NoApiKey(tmp_path, monkeypatch):
    monkeypatch.delenv("FRED_API_KEY", raising=False)
    assert await BLS(make_ctx(tmp_path)).upcoming(date.today(), 7) == []


def test_Should_ParsePloneSearchResults_When_FetchingGovBrNews(ctx):
    from herald.sources.official.brazil import GovBrNews

    now = datetime.now(UTC)
    data = {
        "items": [
            {
                "@id": "https://www.gov.br/anpd/++api++/pt-br/assuntos/noticias/nova-resolucao",
                "title": "ANPD publica nova resolução",
                "description": "Texto.",
                "effective": now.isoformat(),
            },
            {
                "@id": "https://www.gov.br/anpd/++api++/pt-br/assuntos/noticias/velha",
                "title": "Antiga",
                "effective": "2020-01-01T10:00:00+00:00",
            },
        ]
    }
    src = GovBrNews(
        spec("anpd", type="govbr_news", options={"org": "anpd", "path": "pt-br/assuntos/noticias"}),
        ctx.fetcher,
    )
    items = src.parse(data, now - timedelta(days=1))
    assert [i.url for i in items] == [
        "https://www.gov.br/anpd/pt-br/assuntos/noticias/nova-resolucao"
    ]
