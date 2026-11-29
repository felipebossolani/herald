"""Banco Central do Brasil: Focus expectations, SGS series, Copom, normativos."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from urllib.parse import quote

from ...models import Item
from ..base import Source, clean_text, parse_date, register

OLINDA = "https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata"
SGS = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{code}/dados/ultimos/{n}?formato=json"
COPOM = "https://www.bcb.gov.br/api/servico/sitebcb/copom/{kind}?quantidade={n}"
NORMATIVOS = (
    "https://www.bcb.gov.br/api/search/app/normativos/buscanormativos"
    "?querytext=ContentType:normativo%20AND%20contentSource:normativos"
    "&rowlimit={n}&startrow=0&sortlist=Data1OWSDATE:descending"
)
FOCUS_PAGE = "https://www.bcb.gov.br/publicacoes/focus"


def _fmt(x: float, unit: str = "%") -> str:
    return f"{x:.2f}".replace(".", ",") + unit


@register
class BCBFocus(Source):
    """One item per new Focus report: median changes for key indicators."""

    type = "bcb_focus"
    INDICATORS = {"IPCA": "%", "Selic": "%", "PIB Total": "%", "Câmbio": ""}

    async def fetch(self, since: datetime) -> list[Item]:
        year = datetime.now(UTC).year
        rows = []
        for ind in self.spec.options.get("indicators", list(self.INDICATORS)):
            flt = (
                f"Indicador eq '{ind}' and baseCalculo eq 0 and "
                f"(DataReferencia eq '{year}' or DataReferencia eq '{year + 1}')"
            )
            url = (
                f"{OLINDA}/ExpectativasMercadoAnuais?$top=12&$filter={quote(flt)}"
                "&$orderby=Data%20desc&$format=json"
            )
            rows += (await self.fetcher.get_json(url)).get("value", [])
        return self.parse(rows, since)

    def parse(self, rows: list[dict], since: datetime) -> list[Item]:
        if not rows:
            return []
        dates = sorted({r["Data"] for r in rows}, reverse=True)
        latest = dates[0]
        # Focus survey dated Friday is published the following Monday 08:25 BRT
        survey = datetime.fromisoformat(latest).replace(tzinfo=UTC)
        published = survey + timedelta(days=(7 - survey.weekday()) % 7 or 7, hours=11, minutes=25)
        if published < since or published > datetime.now(UTC) + timedelta(hours=1):
            return []
        week_ago = next(
            (d for d in dates if d <= (survey - timedelta(days=6)).date().isoformat()), None
        )
        parts = []
        for ind, unit in self.INDICATORS.items():
            for ref in sorted({r["DataReferencia"] for r in rows if r["Indicador"] == ind}):
                cur = next(
                    (
                        r
                        for r in rows
                        if r["Indicador"] == ind
                        and r["DataReferencia"] == ref
                        and r["Data"] == latest
                    ),
                    None,
                )
                prev = next(
                    (
                        r
                        for r in rows
                        if r["Indicador"] == ind
                        and r["DataReferencia"] == ref
                        and r["Data"] == week_ago
                    ),
                    None,
                )
                if not cur:
                    continue
                s = f"{ind} {ref}: {_fmt(cur['Mediana'], unit)}"
                if prev and abs(prev["Mediana"] - cur["Mediana"]) >= 0.005:
                    s += f" (antes {_fmt(prev['Mediana'], unit)})"
                elif prev:
                    s += " (estável)"
                parts.append(s)
        if not parts:
            return []
        ipca = next((p for p in parts if p.startswith("IPCA")), parts[0])
        return [
            self.item(
                title=f"Boletim Focus: mediana para {ipca}",
                url=f"{FOCUS_PAGE}?data={latest}",
                published_at=published,
                lede="Medianas do Boletim Focus (BCB): " + "; ".join(parts) + ".",
                meta={"full_text": False, "survey_date": latest},
            )
        ]


@register
class BCBSgs(Source):
    """New observations of monthly/quarterly SGS series (e.g. IPCA 433, IBC-Br 24363)."""

    type = "bcb_sgs"
    DEFAULT = [
        {"code": 433, "name": "IPCA (variação mensal)", "unit": "%"},
        {"code": 24363, "name": "IBC-Br", "unit": ""},
        {"code": 13522, "name": "IPCA acumulado em 12 meses", "unit": "%"},
    ]

    async def fetch(self, since: datetime) -> list[Item]:
        items = []
        for s in self.spec.options.get("series", self.DEFAULT):
            data = await self.fetcher.get_json(SGS.format(code=s["code"], n=2))
            items += self.parse(s, data, since)
        return items

    def parse(self, series: dict, data: list[dict], since: datetime) -> list[Item]:
        if not data:
            return []
        last = data[-1]
        ref = datetime.strptime(last["data"], "%d/%m/%Y").replace(tzinfo=UTC)
        # SGS has no publication timestamp; a monthly value is new for ~40 days after
        # its reference month. History dedup (URL per reference date) prevents repeats.
        if (
            datetime.now(UTC) - ref > timedelta(days=75)
            or ref.date() < (since - timedelta(days=75)).date()
        ):
            return []
        unit = series.get("unit", "")
        lede = f"{series['name']}: {last['valor'].replace('.', ',')}{unit} em {last['data'][3:]}"
        if len(data) > 1:
            lede += f" (anterior: {data[-2]['valor'].replace('.', ',')}{unit} em {data[-2]['data'][3:]})"
        return [
            self.item(
                title=f"{series['name']} de {last['data'][3:]}: {last['valor'].replace('.', ',')}{unit}",
                url=f"https://www3.bcb.gov.br/sgspub/consultarvalores/consultarValoresSeries.do?method=consultarValores&optSelecionaSerie={series['code']}&obs={last['data']}",
                published_at=datetime.now(UTC) - timedelta(hours=1),
                lede=lede + ".",
                meta={"full_text": False, "series": series["code"], "synthetic_date": True},
            )
        ]


@register
class BCBCopom(Source):
    """Copom statements (comunicados) and minutes (atas)."""

    type = "bcb_copom"

    async def fetch(self, since: datetime) -> list[Item]:
        com = await self.fetcher.get_json(COPOM.format(kind="comunicados", n=3))
        atas = await self.fetcher.get_json(COPOM.format(kind="atas", n=3))
        return self.parse(com, atas, since)

    def parse(self, com: dict, atas: dict, since: datetime) -> list[Item]:
        out = []
        for r in com.get("conteudo", []):
            # statements are released ~18:30 BRT on the meeting's last day
            published = parse_date(r["dataReferencia"] + "T21:30:00+00:00")
            if published and published >= since:
                out.append(
                    self.item(
                        title=f"Copom: {r['titulo']}",
                        url=f"https://www.bcb.gov.br/detalhenoticia/copom/{r.get('nro_reuniao')}",
                        published_at=published,
                        lede=r["titulo"],
                        meta={"full_text": False, "kind": "statement"},
                    )
                )
        for r in atas.get("conteudo", []):
            published = parse_date(
                (r.get("dataPublicacao") or r["dataReferencia"]) + "T11:00:00+00:00"
            )
            if published and published >= since:
                out.append(
                    self.item(
                        title=f"Ata do Copom: {r['titulo']}",
                        url=f"https://www.bcb.gov.br/publicacoes/atascopom/{r['nroReuniao']}",
                        published_at=published,
                        lede=f"Banco Central publica a ata da {r['titulo']}.",
                        meta={"full_text": False, "kind": "minutes"},
                    )
                )
        return out


@register
class BCBNormativos(Source):
    """CMN/BCB resolutions and other normative acts."""

    type = "bcb_normativos"
    DEFAULT_TYPES = ["Resolução CMN", "Resolução BCB", "Instrução Normativa BCB", "Circular"]

    async def fetch(self, since: datetime) -> list[Item]:
        data = await self.fetcher.get_json(
            NORMATIVOS.format(n=int(self.spec.options.get("limit", 60)))
        )
        return self.parse(data, since)

    def parse(self, data: dict, since: datetime) -> list[Item]:
        types = self.spec.options.get("types", self.DEFAULT_TYPES)
        out = []
        for r in data.get("Rows", []):
            kind = r.get("TipodoNormativoOWSCHCS", "")
            published = parse_date(r.get("data"))
            if kind not in types or published is None or published < since:
                continue
            number = str(r.get("NumeroOWSNMBR", "")).split(".")[0]
            subject = clean_text(r.get("AssuntoNormativoOWSMTXT"), 600)
            out.append(
                self.item(
                    title=f"{r.get('title', kind)}: {subject[:160]}",
                    url=f"https://www.bcb.gov.br/estabilidadefinanceira/exibenormativo?tipo={quote(kind)}&numero={number}",
                    published_at=published,
                    lede=subject,
                    meta={"full_text": False, "kind": kind},
                )
            )
        return out
