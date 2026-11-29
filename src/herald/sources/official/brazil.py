"""IBGE releases, Câmara and Senado plenary votes, CVM material facts."""

from __future__ import annotations

import csv
import io
import zipfile
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from ...models import Item
from ...text.match import fold
from ..base import Source, clean_text, parse_date, register

BRT = ZoneInfo("America/Sao_Paulo")
IBGE_NEWS = "https://servicodados.ibge.gov.br/api/v3/noticias/"
CAMARA = "https://dadosabertos.camara.leg.br/api/v2/votacoes"
SENADO = "https://legis.senado.leg.br/dadosabertos/votacao"
CVM_IPE = "https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/IPE/DADOS/ipe_cia_aberta_{year}.zip"


def brt(value: str, fmt: str) -> datetime:
    return datetime.strptime(value, fmt).replace(tzinfo=BRT).astimezone(UTC)


@register
class IBGEReleases(Source):
    type = "ibge_releases"

    async def fetch(self, since: datetime) -> list[Item]:
        data = await self.fetcher.get_json(IBGE_NEWS, params={"tipo": "release", "qtd": 30})
        return self.parse(data, since)

    def parse(self, data: dict, since: datetime) -> list[Item]:
        out = []
        for r in data.get("items", []):
            published = brt(r["data_publicacao"], "%d/%m/%Y %H:%M:%S")
            if published < since:
                continue
            out.append(
                self.item(
                    title=r["titulo"],
                    url=r.get("link") or f"https://agenciadenoticias.ibge.gov.br/?id={r['id']}",
                    published_at=published,
                    lede=clean_text(r.get("introducao"), 1000),
                    meta={"full_text": True, "editoria": r.get("editorias")},
                )
            )
        return out


@register
class CamaraVotes(Source):
    """Plenary votes of the Chamber of Deputies (open data API v2)."""

    type = "camara"

    async def fetch(self, since: datetime) -> list[Item]:
        data = await self.fetcher.get_json(
            CAMARA,
            params={
                "idOrgao": 180,
                "dataInicio": since.astimezone(BRT).date().isoformat(),
                "ordem": "DESC",
                "ordenarPor": "dataHoraRegistro",
                "itens": 100,
            },
        )
        return self.parse(data, since)

    def parse(self, data: dict, since: datetime) -> list[Item]:
        out = []
        skip = ("requerimento", "redação final", "redacao final")
        for r in data.get("dados", []):
            desc = clean_text(r.get("descricao"))
            published = brt(r["dataHoraRegistro"], "%Y-%m-%dT%H:%M:%S")
            if published < since or any(s in desc.lower() for s in skip):
                continue
            out.append(
                self.item(
                    title=f"Câmara: {desc[:180]}",
                    url=(
                        f"https://www.camara.leg.br/presenca-comissoes/votacao-portal?reuniao={r['uriEvento'].rsplit('/', 1)[-1]}&itemVotacao={r['id']}"
                        if r.get("uriEvento")
                        else r["uri"]
                    ),
                    published_at=published,
                    lede=desc,
                    meta={"full_text": False, "approved": r.get("aprovacao")},
                )
            )
        return out


@register
class SenadoVotes(Source):
    """Senate plenary votes (open data)."""

    type = "senado"

    async def fetch(self, since: datetime) -> list[Item]:
        day = since.astimezone(BRT).date().isoformat()
        today = datetime.now(BRT).date().isoformat()
        data = await self.fetcher.get_json(
            SENADO,
            params={"dataInicio": day, "dataFim": today},
            headers={"Accept": "application/json"},
        )
        return self.parse(data, since)

    def parse(self, data: list[dict], since: datetime) -> list[Item]:
        out, seen = [], set()
        for r in data:
            session_day = datetime.fromisoformat(r["dataSessao"]).replace(hour=20, tzinfo=UTC)
            ident = r.get("identificacao") or ""
            key = (ident, r.get("dataSessao"))
            if session_day < since or key in seen:
                continue
            seen.add(key)
            result = r.get("resultadoVotacao") or ""
            out.append(
                self.item(
                    title=f"Senado vota {ident}: {clean_text(r.get('descricaoVotacao'))[:150]}",
                    url=f"https://www25.senado.leg.br/web/atividade/materias/-/materia/{r.get('codigoMateria')}",
                    published_at=session_day,
                    lede=clean_text(f"{r.get('ementa', '')} {result}", 1000),
                    meta={"full_text": False},
                )
            )
        return out


@register
class CVMFilings(Source):
    """Material facts (Fatos Relevantes) from the CVM IPE open dataset."""

    type = "cvm_filings"
    CATEGORIES = ("Fato Relevante",)

    async def fetch(self, since: datetime) -> list[Item]:
        years = sorted({since.astimezone(BRT).year, datetime.now(BRT).year})
        items: list[Item] = []
        for year in years:  # around New Year the window spans two yearly files
            resp = await self.fetcher.get(CVM_IPE.format(year=year))
            items += self.parse(resp.content, since)
        return items

    def parse(self, zipped: bytes, since: datetime) -> list[Item]:
        # watchlist companies only, unless options.all is true
        names = self.spec.options.get("companies") or self.watchlists.companies
        companies = [] if self.spec.options.get("all") else [fold(c) for c in names]
        cats = self.spec.options.get("categories", self.CATEGORIES)
        with zipfile.ZipFile(io.BytesIO(zipped)) as zf:
            name = next(n for n in zf.namelist() if n.endswith(".csv"))
            text = zf.read(name).decode("latin-1")
        out = []
        for row in csv.DictReader(io.StringIO(text), delimiter=";"):
            if row.get("Categoria") not in cats:
                continue
            try:
                published = brt(row["Data_Entrega"], "%Y-%m-%d")
            except (KeyError, ValueError):
                continue
            if published.date() < since.date():
                continue
            company = row.get("Nome_Companhia", "").strip()
            if companies and not any(c in fold(company) for c in companies):
                continue
            subject = clean_text(row.get("Assunto") or row.get("Tipo") or "")
            out.append(
                self.item(
                    title=f"Fato relevante — {company}: {subject[:150]}".rstrip(": "),
                    url=row.get("Link_Download") or "https://www.rad.cvm.gov.br/",
                    published_at=published.replace(hour=21),
                    lede=f"{company} ({row.get('CNPJ_Companhia', '')}) divulgou fato relevante: {subject}",
                    meta={
                        "full_text": False,
                        "company": company,
                        "cnpj": row.get("CNPJ_Companhia"),
                    },
                )
            )
        return out


@register
class GovBrNews(Source):
    """News of a gov.br agency through the public Plone REST search endpoint (the HTML
    listing is rendered by JavaScript). options: org (e.g. "anpd"), path
    (e.g. "pt-br/assuntos/noticias")."""

    type = "govbr_news"

    async def fetch(self, since: datetime) -> list[Item]:
        o = self.spec.options
        url = f"https://www.gov.br/{o['org']}/++api++/{o['path'].strip('/')}/@search"
        data = await self.fetcher.get_json(
            url,
            params={
                "portal_type": "News Item",
                "sort_on": "effective",
                "sort_order": "descending",
                "b_size": 20,
                "metadata_fields": "effective",
            },
            headers={"Accept": "application/json"},
        )
        return self.parse(data, since)

    def parse(self, data: dict, since: datetime) -> list[Item]:
        out = []
        for r in data.get("items", []):
            published = parse_date(r.get("effective"))
            if published is None or published < since or not r.get("title"):
                continue
            out.append(
                self.item(
                    title=r["title"],
                    url=r["@id"].replace("/++api++", ""),
                    published_at=published,
                    lede=clean_text(r.get("description"), 800),
                    meta={"full_text": True},
                )
            )
        return out
