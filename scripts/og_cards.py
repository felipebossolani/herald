"""Open Graph cards for herald.day: one 1200 x 630 PNG per page and language.

Each card carries the lockup, the page's own kicker and headline (its `p.kicker` and `h1`,
read from the page), the short line for that page in LINES below, and herald.day. The text is
set in Source Serif 4 with HarfBuzz (kerning and ligatures) and outlined to paths with
fontTools, so the card renders the same everywhere. The SVG is rasterized with rsvg-convert,
then shrunk with pngquant and optipng into site/og/<lang>/<page>.png. Finally each page's
og:image, twitter:image, their size, type and alt tags, and the JSON-LD image of the home
pages are pointed at the page's own card.

Run it through scripts/og-cards.sh, which builds a throwaway image with these tools and the
pinned fonts. A new page needs its line in LINES; a new language also needs FOOTER and ALT.
The script stops, writing nothing, if any of them is missing or any text does not fit.
"""

import argparse
import html
import itertools
import json
import re
import subprocess
import tempfile
from dataclasses import dataclass
from functools import cache
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
BRAND = ROOT / "docs" / "brand"
OUT = SITE / "og"
W, H = 1200, 630
MAX_BYTES = 150_000

# The card's short line, per page, in the page's language: what the page is for, in one
# sentence. Nothing that goes stale (no counts, no list of languages).
LINES = {
    "en": {
        "home": "Herald reads sources from everywhere so you can read one page.",
        "story": "Each story once, the facts kept, the sources attached.",
        "how-it-works": "A job, not a server: it runs once a day, then exits.",
        "get-started": "Run it on your own machine, with Docker or Python and uv.",
        "docs": "Every guide to install, configure and extend Herald.",
        "sample": "A real briefing from one fixed day, every source linked.",
    },
    "pt-BR": {
        "home": "O Herald lê fontes do mundo todo para você ler uma página só.",
        "story": "Cada notícia uma vez, só os fatos, com a fonte do lado.",
        "how-it-works": "Uma tarefa, não um servidor: roda uma vez por dia e encerra.",
        "get-started": "Rode na sua máquina, com Docker ou com Python e uv.",
        "docs": "Todos os guias para instalar, configurar e estender o Herald.",
        "sample": "Um briefing real, de um dia fixo, com o link de cada fonte.",
    },
    "es": {
        "home": "Herald lee fuentes de todo el mundo para que leas una sola página.",
        "story": "Cada noticia una vez, con los hechos y sus fuentes al lado.",
        "how-it-works": "Una tarea, no un servidor: se ejecuta una vez al día y termina.",
        "get-started": "Ejecútalo en tu máquina, con Docker o con Python y uv.",
    },
    "fr": {
        "home": "Herald lit des sources du monde entier, vous lisez une seule page.",
        "story": "Chaque information une fois, les faits et leurs sources.",
        "how-it-works": "Une tâche, pas un serveur : il tourne une fois par jour, puis s’arrête.",
        "get-started": "Lancez-le sur votre machine, avec Docker ou Python et uv.",
    },
    "it": {
        "home": "Herald legge fonti da tutto il mondo, a te basta una pagina.",
        "story": "Ogni notizia una volta sola, i fatti e le fonti accanto.",
        "how-it-works": "Un job, non un server: gira una volta al giorno e si chiude.",
        "get-started": "Avvialo sulla tua macchina, con Docker o con Python e uv.",
    },
    "de": {
        "home": "Herald liest Quellen aus aller Welt, damit Sie nur eine Seite lesen.",
        "story": "Jede Meldung einmal, die Fakten und ihre Quellen dazu.",
        "how-it-works": "Ein Job, kein Server: Es läuft einmal am Tag und beendet sich.",
        "get-started": "Starten Sie es auf Ihrem Rechner, mit Docker oder Python und uv.",
    },
}
FOOTER = {
    "en": "Open source  ·  Self-hosted  ·  MIT",
    "pt-BR": "Código aberto  ·  Auto-hospedado  ·  MIT",
    "es": "Código abierto  ·  Autoalojado  ·  MIT",
    "fr": "Open source  ·  Auto-hébergé  ·  MIT",
    "it": "Open source  ·  Self-hosted  ·  MIT",
    "de": "Open Source  ·  Selbst gehostet  ·  MIT",
}
# og:image:alt and twitter:image:alt: what the card shows, in the page's language
ALT = {
    "en": "Herald logo with the headline “{headline}” and the line “{line}”",
    "pt-BR": "Logo do Herald com o título “{headline}” e a frase “{line}”",
    "es": "Logo de Herald con el titular «{headline}» y la frase «{line}»",
    "fr": "Logo Herald avec le titre « {headline} » et la phrase « {line} »",
    "it": "Logo di Herald con il titolo «{headline}» e la frase «{line}»",
    "de": "Herald-Logo mit der Schlagzeile „{headline}“ und dem Satz „{line}“",
}

# Source Serif 4 4.005, static OTFs: scripts/og-cards.sh downloads and checks them
FONTS = {
    "display": "SourceSerif4Display-Semibold.otf",  # headline
    "display-regular": "SourceSerif4Display-Regular.otf",  # the line
    "text": "SourceSerif4-Semibold.otf",  # kicker and footer
}

# Layout, after docs/brand/social-card.svg, on the 1200 x 630 Open Graph canvas
M = 80  # side margin
RIGHT = W - M
LOCKUP_SCALE = 1.25
LOCKUP_X, LOCKUP_Y = M - 6 * LOCKUP_SCALE, 36  # the H's stem starts on the margin
BASELINE_TOP = LOCKUP_Y + 51.2 * LOCKUP_SCALE  # the wordmark's baseline; the kicker sits on it
RULE_TOP, RULE_BOTTOM = 142, 540  # a 4 px rule (doubled by a 1.5 px one at the top)
BODY_TOP = RULE_TOP + 11.5
SUN_R = 84
SUN_CX = RIGHT - SUN_R
FOOT_BASELINE = 584
KICKER = (18, 2.2)  # size, tracking: small caps tracked, as on the social card
FOOT_SIZE = 20
HEADLINE_SIZES = range(92, 55, -2)
LINE_SIZE = 34
CLEAR = 32  # minimum gap between text and the sun, the lockup or the rules


@dataclass
class Run:
    """A shaped line of text: glyph names with their pen positions, and its advance width."""

    font: "Font"
    size: float
    glyphs: list[tuple[str, float, float]]
    width: float

    def path(self, x: float, baseline: float) -> str:
        pen = SVGPathPen(self.font.glyph_set, ntos=lambda v: f"{v:.2f}".rstrip("0").rstrip("."))
        k = self.size / self.font.upem
        for name, gx, gy in self.glyphs:
            transform = (k, 0, 0, -k, x + gx, baseline - gy)
            self.font.glyph_set[name].draw(TransformPen(pen, transform))
        return pen.getCommands()


class Font:
    def __init__(self, path: Path) -> None:
        self.hb = hb.Font(hb.Face(hb.Blob(path.read_bytes())))
        tt = TTFont(path)
        self.upem = tt["head"].unitsPerEm
        self.cap = tt["OS/2"].sCapHeight / self.upem
        self.glyph_set = tt.getGlyphSet()
        self.order = tt.getGlyphOrder()

    @cache  # noqa: B019 - a handful of fonts, alive for the whole run
    def shape(self, text: str, size: float, tracking: float = 0.0) -> Run:
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        hb.shape(self.hb, buf, {"kern": True, "liga": True})
        k = size / self.upem
        glyphs, x = [], 0.0
        for info, pos in zip(buf.glyph_infos, buf.glyph_positions, strict=True):
            if info.codepoint == 0:
                raise SystemExit(f"no glyph for {text[info.cluster]!r} in {text!r}")
            glyphs.append((self.order[info.codepoint], x + pos.x_offset * k, pos.y_offset * k))
            x += pos.x_advance * k + tracking
        return Run(self, size, glyphs, x - tracking if glyphs else 0.0)


def wrap(font: Font, text: str, size: float, width: float, max_lines: int) -> list[Run] | None:
    """The fewest lines that fit, broken at spaces: balanced, after punctuation if it reads
    better, and no last line longer than the first."""
    words = text.split(" ")
    for n in range(1, max_lines + 1):
        best = None
        for breaks in itertools.combinations(range(1, len(words)), n - 1):
            bounds = (0, *breaks, len(words))
            runs = [font.shape(" ".join(words[a:b]), size) for a, b in itertools.pairwise(bounds)]
            longest = max(r.width for r in runs)
            if longest > width:
                continue
            score = longest + 0.5 * max(0.0, runs[-1].width - runs[0].width)
            if all(words[b - 1][-1] in ",;:" for b in breaks):
                score *= 0.85
            if best is None or score < best[0]:
                best = (score, runs)
        if best:
            return best[1]
    return None


@dataclass
class Page:
    path: Path
    lang: str
    slug: str  # language folder under site/og/
    name: str  # home, story, ...
    url: str  # the card's absolute URL
    kicker: str
    headline: str


class Reader(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lang, self.og_url = "", ""
        self.text = {"kicker": "", "h1": ""}
        self._in: str | None = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang") or ""
        elif tag == "meta" and a.get("property") == "og:url":
            self.og_url = a.get("content") or ""
        elif tag == "h1" and not self.text["h1"]:
            self._in = "h1"
        elif tag == "p" and "kicker" in (a.get("class") or "").split():
            self._in = None if self.text["kicker"] else "kicker"

    def handle_endtag(self, tag):
        if tag in {"h1", "p"}:
            self._in = None

    def handle_data(self, data):
        if self._in:
            self.text[self._in] += data


def read_pages() -> list[Page]:
    pages = []
    for path in sorted(SITE.rglob("index.html")):
        r = Reader()
        r.feed(path.read_text(encoding="utf-8"))
        if not r.og_url:
            continue
        if "docs" in path.relative_to(SITE).parts and path.parent.name != "docs":
            continue  # the guides share their /docs/ card; scripts/build_docs.py sets their tags
        url = urlsplit(r.og_url)
        slug = r.lang.split("-")[0].lower()
        parts = [p for p in url.path.split("/") if p]
        if parts and parts[0] == slug:
            parts = parts[1:]
        name = parts[0] if parts else "home"
        kicker, headline = (" ".join(r.text[k].split()) for k in ("kicker", "h1"))
        if not (r.lang and kicker and headline):
            raise SystemExit(f"{path}: needs <html lang>, a p.kicker and an h1")
        card = f"{url.scheme}://{url.netloc}/og/{slug}/{name}.png"
        pages.append(Page(path, r.lang, slug, name, card, kicker, headline))
    missing = [
        f"{p.lang}/{p.name}"
        for p in pages
        if p.name not in LINES.get(p.lang, {}) or p.lang not in FOOTER or p.lang not in ALT
    ]
    if missing:
        raise SystemExit(f"no line, footer or alt for: {', '.join(missing)}")
    return pages


def rect(x: float, y: float, w: float, h: float, fill: str) -> str:
    return f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" fill="{fill}"/>'


def lay_out(page: Page, fonts: dict[str, Font], colours: dict[str, str], lockup: str) -> str:
    where = f"{page.lang}/{page.name}"
    kicker = fonts["text"].shape(page.kicker.upper(), *KICKER)
    lockup_right = LOCKUP_X + 308.4 * LOCKUP_SCALE
    if RIGHT - kicker.width < lockup_right + CLEAR:
        raise SystemExit(f"{where}: kicker too long for the card: {page.kicker!r}")
    foot = fonts["text"].shape(FOOTER[page.lang], FOOT_SIZE)
    site = fonts["text"].shape("herald.day", FOOT_SIZE)
    if foot.width + CLEAR + site.width > RIGHT - M:
        raise SystemExit(f"{where}: footer too long: {FOOTER[page.lang]!r}")

    sun_left, sun_top = SUN_CX - SUN_R, RULE_BOTTOM - SUN_R
    text = LINES[page.lang][page.name]
    display, regular = fonts["display"], fonts["display-regular"]
    body = None
    # the largest headline on at most two lines, three only if two would get too small
    for max_lines, sizes in ((2, [s for s in HEADLINE_SIZES if s >= 64]), (3, HEADLINE_SIZES)):
        for size in sizes:
            heads = wrap(display, page.headline, size, RIGHT - M, max_lines)
            lines = wrap(regular, text, LINE_SIZE, sun_left - CLEAR - M, 2)
            if not heads or not lines:
                continue
            lead, line_lead = round(size * 1.04), round(LINE_SIZE * 1.3)
            gap = 0.25 * size + LINE_SIZE + regular.cap * LINE_SIZE
            height = display.cap * size + lead * (len(heads) - 1) + gap
            height += line_lead * (len(lines) - 1)
            room = RULE_BOTTOM - BODY_TOP
            if height > room - 2 * CLEAR:
                continue
            first = BODY_TOP + (room - height) / 2 + display.cap * size
            head_bases = [first + i * lead for i in range(len(heads))]
            line_bases = [head_bases[-1] + gap + i * line_lead for i in range(len(lines))]
            last = head_bases[-1] + 0.25 * size  # descenders of the last headline line
            if last > sun_top - CLEAR and heads[-1].width > sun_left - CLEAR - M:
                continue
            body = (heads, head_bases, lines, line_bases)
            break
        if body:
            break
    if not body:
        raise SystemExit(f"{where}: headline and line do not fit: {page.headline!r} {text!r}")
    heads, head_bases, lines, line_bases = body

    ink, press = colours["ink"], colours["press"]
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">',
        rect(0, 0, W, H, colours["paper"]),
        f'<g transform="translate({LOCKUP_X:g} {LOCKUP_Y:g}) scale({LOCKUP_SCALE:g})">{lockup}</g>',
        f'<path fill="{press}" d="{kicker.path(RIGHT - kicker.width, BASELINE_TOP)}"/>',
        rect(M, RULE_TOP, RIGHT - M, 4, ink),
        rect(M, RULE_TOP + 10, RIGHT - M, 1.5, ink),
        f'<path fill="{ink}" d="{"".join(r.path(M, b) for r, b in zip(heads, head_bases, strict=True))}"/>',
        f'<path fill="{press}" d="{"".join(r.path(M, b) for r, b in zip(lines, line_bases, strict=True))}"/>',
        f'<path fill="{colours["sunrise"]}" d="M{sun_left:g} {RULE_BOTTOM}A{SUN_R} {SUN_R} 0 0 1 {SUN_CX + SUN_R:g} {RULE_BOTTOM}Z"/>',
        rect(M, RULE_BOTTOM, RIGHT - M, 4, ink),
        f'<path fill="{press}" d="{foot.path(M, FOOT_BASELINE)}"/>',
        f'<path fill="{colours["ember"]}" d="{site.path(RIGHT - site.width, FOOT_BASELINE)}"/>',
        "</svg>",
    ]
    return "\n".join(out) + "\n"


def export(svg: str, target: Path, work: Path) -> int:
    source, raw = work / "card.svg", work / "raw.png"
    source.write_text(svg, encoding="utf-8")
    subprocess.run(["rsvg-convert", "-w", str(W), "-h", str(H), "-o", raw, source], check=True)
    target.parent.mkdir(parents=True, exist_ok=True)
    quant = ["pngquant", "--quality=70-95", "--speed=1", "--strip", "--force"]
    subprocess.run([*quant, "--output", target, raw], check=True)
    subprocess.run(["optipng", "-quiet", "-o5", "-strip", "all", target], check=True)
    size = target.stat().st_size
    if size > MAX_BYTES:
        raise SystemExit(f"{target}: {size} bytes, over {MAX_BYTES}")
    return size


def meta(text: str, attr: str, key: str, value: str, where: Path) -> str:
    pattern = re.compile(rf'(<meta {attr}="{re.escape(key)}" content=")[^"]*(">)')
    text, n = pattern.subn(lambda m: m[1] + html.escape(value) + m[2], text)
    if n != 1:
        raise SystemExit(f"{where}: expected one {key} tag, found {n}")
    return text


def point_at_card(page: Page) -> None:
    line = LINES[page.lang][page.name]
    alt = ALT[page.lang].format(headline=page.headline, line=line)
    text = page.path.read_text(encoding="utf-8")
    for attr, key, value in (
        ("property", "og:image", page.url),
        ("property", "og:image:type", "image/png"),
        ("property", "og:image:width", str(W)),
        ("property", "og:image:height", str(H)),
        ("property", "og:image:alt", alt),
        ("name", "twitter:image", page.url),
        ("name", "twitter:image:alt", alt),
    ):
        text = meta(text, attr, key, value, page.path)
    text = re.sub(r'("image": ")[^"]*(")', lambda m: m[1] + page.url + m[2], text)  # JSON-LD
    page.path.write_text(text, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--fonts", type=Path, required=True, help="folder with the FONTS files")
    args = parser.parse_args()

    fonts = {role: Font(args.fonts / name) for role, name in FONTS.items()}
    palette = json.loads((BRAND / "palette.json").read_text(encoding="utf-8"))
    colours = {name: entry["hex"] for name, entry in palette.items()}
    lockup_svg = (BRAND / "lockup.svg").read_text(encoding="utf-8")
    lockup = "".join(re.findall(r"<path [^>]*/>", lockup_svg))
    pages = read_pages()
    cards = {page.path: lay_out(page, fonts, colours, lockup) for page in pages}  # all fit first

    with tempfile.TemporaryDirectory() as work:
        for page in pages:
            target = OUT / page.slug / f"{page.name}.png"
            size = export(cards[page.path], target, Path(work))
            point_at_card(page)
            print(f"{target.relative_to(ROOT)}  {size // 1024} KB")


if __name__ == "__main__":
    main()
