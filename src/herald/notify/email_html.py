"""The briefing email: a branded, table-based HTML template with inline styles.

Built for the clients people actually read mail in. Gmail drops <style> for some accounts and
never loads SVG, Outlook for Windows renders with Word (no max-width, no flexbox), Apple Mail and
Outlook.com have a dark mode. So: inline styles on every element, a 600 px table wrapped in an
MSO conditional for Outlook, no scripts, no web fonts, a PNG or text logo, and a dark palette
applied through `prefers-color-scheme` (plus Outlook.com's `data-ogsc`) where it is supported.
"""

from __future__ import annotations

import html
import re

from ..i18n import CJK_FONTS
from .markup import to_html_fragment

INK, PAPER, SUNRISE, EMBER, PRESS, FOG = (
    "#1a1a1a",
    "#f6f1e7",
    "#e2572b",
    "#b8431c",
    "#5c574f",
    "#a39e94",
)
SERIF = "'Source Serif 4',Georgia,'Times New Roman',serif"
SANS = "'IBM Plex Sans',-apple-system,'Segoe UI',Helvetica,Arial,sans-serif"
MSO_SERIF = "Georgia, 'Times New Roman', serif"  # Outlook for Windows
PREHEADER_LIMIT = 140

# Inline style per Markdown-generated tag. Class names hook the dark-mode overrides.
_STYLE = {
    "h2": (
        "ha hr",
        f"margin:36px 0 4px;padding:10px 0 0;border-top:1px solid {INK};font-family:{SANS};font-size:12px;line-height:18px;"
        f"font-weight:600;letter-spacing:0.12em;text-transform:uppercase;color:{EMBER};",
    ),
    "h3": (
        "hi",
        f"margin:20px 0 6px;padding:0;font-family:{SERIF};font-size:21px;line-height:28px;"
        f"font-weight:600;color:{INK};",
    ),
    "h4": ("hi", f"margin:16px 0 4px;font-family:{SERIF};font-size:18px;color:{INK};"),
    "p": (
        "hi",
        f"margin:0 0 12px;font-family:{SERIF};font-size:17px;line-height:27px;color:{INK};",
    ),
    "ul": ("hi", f"margin:0 0 12px;padding:0 0 0 20px;font-family:{SERIF};color:{INK};"),
    "ol": ("hi", f"margin:0 0 12px;padding:0 0 0 20px;font-family:{SERIF};color:{INK};"),
    "li": ("hi", f"margin:0 0 6px;font-size:16px;line-height:24px;color:{INK};"),
    "blockquote": (
        "hp",
        f"margin:0 0 12px;padding:0 0 0 14px;border-left:3px solid {SUNRISE};color:{PRESS};",
    ),
}
_DEK = f"margin:4px 0 8px;font-family:{SERIF};font-size:17px;line-height:26px;font-style:italic;color:{PRESS};"
_META = f"margin:0 0 20px;font-family:{SANS};font-size:13px;line-height:20px;color:{PRESS};"
_LINK_STYLE = f"color:{EMBER};text-decoration:underline;"
_RULE = (
    '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">'
    f'<tr><td class="hr" style="border-top:1px solid {FOG};font-size:0;line-height:0;'
    'height:1px;">&nbsp;</td></tr></table>'
)
_BLOCK = re.compile(r"<(h[2-4]|p|ul|ol|li|blockquote)>")
_H1 = re.compile(r"^\s*<h1>.*?</h1>\s*", re.DOTALL)
_H3 = re.compile(r"^###\s+(.+)$", re.MULTILINE)
_MD_INLINE = re.compile(r"\[((?:\\\]|[^\]])+)\]\([^)]*\)|[*_`]+")

_HEAD_STYLE = f"""
:root {{ color-scheme: light dark; supported-color-schemes: light dark; }}
body {{ margin:0 !important; padding:0 !important; width:100% !important; }}
table {{ border-collapse:collapse; mso-table-lspace:0; mso-table-rspace:0; }}
img {{ border:0; outline:none; text-decoration:none; -ms-interpolation-mode:bicubic; }}
a {{ color:{EMBER}; }}
@media screen and (max-width:620px) {{
  .hc {{ width:100% !important; }}
  .px {{ padding-left:20px !important; padding-right:20px !important; }}
  h3.hi {{ font-size:19px !important; line-height:26px !important; }}
}}
@media (prefers-color-scheme: dark) {{
  .hb {{ background-color:{INK} !important; }}
  .hi {{ color:{PAPER} !important; }}
  .hp {{ color:{FOG} !important; }}
  .ha, .hb a {{ color:{SUNRISE} !important; }}
  .hr {{ border-color:{PRESS} !important; }}
  .hl {{ display:none !important; }}
  .hd {{ display:block !important; max-height:none !important; overflow:visible !important; }}
}}
[data-ogsc] .hi {{ color:{PAPER} !important; }}
[data-ogsc] .hp {{ color:{FOG} !important; }}
[data-ogsc] .ha {{ color:{SUNRISE} !important; }}
[data-ogsb] .hb {{ background-color:{INK} !important; }}
"""


def preheader(markdown: str) -> str:
    """Inbox preview text: the first headlines, else the first paragraph."""
    heads = [_plain(h) for h in _H3.findall(markdown)[:3]]
    if not heads:
        heads = [
            _plain(line)
            for line in markdown.splitlines()
            if line.strip() and not line.startswith(("#", "-", "---"))
        ][:1]
    text = " · ".join(h for h in heads if h)
    return text if len(text) <= PREHEADER_LIMIT else text[: PREHEADER_LIMIT - 1].rstrip() + "…"


def _plain(text: str) -> str:
    text = _MD_INLINE.sub(lambda m: m.group(1) or "", text)
    return text.replace("\\[", "[").replace("\\]", "]").strip()


def _style_links(fragment: str) -> str:
    return fragment.replace("<a href=", f'<a class="ha" style="{_LINK_STYLE}" href=')


def _style(fragment: str) -> str:
    fragment = _H1.sub("", fragment, count=1)  # the title is in the masthead and the subject
    first_p = True

    def tag(m: re.Match[str]) -> str:
        nonlocal first_p
        name = m.group(1)
        if name == "p" and first_p:
            first_p = False
            return f'<p class="hp" style="{_DEK}">'
        cls, style = _STYLE[name]
        return f'<{name} class="{cls}" style="{style}">'

    fragment = fragment.replace("<p><em>", f'<p class="hp" style="{_META}"><em>')
    fragment = _BLOCK.sub(tag, fragment)
    fragment = re.sub(r"<hr\s*/?>", f'<div style="margin:24px 0;">{_RULE}</div>', fragment)
    fragment = re.sub(
        r"<img ", '<img width="536" style="display:block;max-width:100%;height:auto;" ', fragment
    )
    return _style_links(fragment)


def _logo(logo_url: str | None, logo_dark_url: str | None) -> str:
    if not logo_url:  # text wordmark: always visible, no remote image
        return (
            f'<span class="hi" style="font-family:{SERIF};font-size:30px;line-height:36px;'
            f'font-weight:600;letter-spacing:-0.01em;color:{INK};">Herald</span>'
        )
    img = (
        '<img src="{src}" width="168" height="35" alt="Herald" '
        'style="display:block;width:168px;height:auto;border:0;">'
    )
    light = f'<div class="hl">{img.format(src=html.escape(logo_url))}</div>'
    if not logo_dark_url:
        return light
    dark = (
        '<!--[if !mso]><!--><div class="hd" style="display:none;max-height:0;overflow:hidden;">'
        f"{img.format(src=html.escape(logo_dark_url))}</div><!--<![endif]-->"
    )
    return light + dark


def _localize(page: str, lang: str) -> str:
    """Adapt the finished page's styles to scripts the Latin ones do not suit."""
    if lang == "tr":
        # clients that drop `lang` would capitalize i as I instead of İ
        return page.replace("text-transform:uppercase;", "")
    if lang in CJK_FONTS:
        serif, sans = CJK_FONTS[lang]
        page = page.replace(SERIF, SERIF.replace(",serif", f",{serif},serif"))
        page = page.replace(SANS, SANS.replace(",sans-serif", f",{sans},sans-serif"))
        page = page.replace(MSO_SERIF, f"Georgia, {serif}, serif")
        page = page.replace("font-style:italic;", "")  # neither script has italics
        page = page.replace("<em>", '<em style="font-style:normal;">')
    if lang == "ko":  # break lines between words, not syllables
        page = page.replace('<td class="px" style="', '<td class="px" style="word-break:keep-all;')
    return page


def to_email_html(
    markdown: str,
    footer_html: str = "",
    *,
    lang: str = "en",
    title: str = "Herald",
    kicker: str = "",
    logo_url: str | None = None,
    logo_dark_url: str | None = None,
) -> str:
    """Render the briefing Markdown as a complete HTML email.

    `kicker` is the small line under the logo (the long date); `footer_html` is trusted markup
    built by the notifier (unsubscribe and privacy links).
    """
    body = _style(to_html_fragment(markdown))
    pre = html.escape(preheader(markdown), quote=False)
    # pad the preview so clients do not pull body text in after the preheader
    pad = "&#847;&zwnj;&nbsp;" * 40
    kicker_row = (
        f'<tr><td class="px" style="padding:12px 32px 0;"><p class="hp" style="margin:0;'
        f"font-family:{SANS};font-size:12px;line-height:18px;letter-spacing:0.08em;"
        f'text-transform:uppercase;color:{PRESS};">{html.escape(kicker, quote=False)}</p></td></tr>'
        if kicker
        else ""
    )
    page = f"""<!doctype html>
<html lang="{html.escape(lang)}" xmlns="http://www.w3.org/1999/xhtml" xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="X-UA-Compatible" content="IE=edge">
<meta name="x-apple-disable-message-reformatting">
<meta name="format-detection" content="telephone=no, date=no, address=no, email=no, url=no">
<meta name="color-scheme" content="light dark">
<meta name="supported-color-schemes" content="light dark">
<title>{html.escape(title, quote=False)}</title>
<!--[if mso]><noscript><xml><o:OfficeDocumentSettings><o:PixelsPerInch>96</o:PixelsPerInch></o:OfficeDocumentSettings></xml></noscript>
<style>body, table, td, p, h2, h3, li, a, span {{ font-family: {MSO_SERIF} !important; }}</style><![endif]-->
<style>{_HEAD_STYLE}</style>
</head>
<body class="hb" style="margin:0;padding:0;background-color:{PAPER};">
<div style="display:none;font-size:1px;line-height:1px;max-height:0;max-width:0;opacity:0;overflow:hidden;mso-hide:all;">{pre}{pad}</div>
<table role="presentation" class="hb" lang="{html.escape(lang)}" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="{PAPER}" style="background-color:{PAPER};">
<tr><td align="center" style="padding:16px 0;">
<!--[if mso]><table role="presentation" width="600" align="center" cellpadding="0" cellspacing="0" border="0"><tr><td><![endif]-->
<table role="presentation" class="hc" width="600" cellpadding="0" cellspacing="0" border="0" style="width:100%;max-width:600px;">
<tr><td class="px" style="padding:24px 32px 0;">{_logo(logo_url, logo_dark_url)}</td></tr>
<tr><td class="px" style="padding:14px 32px 0;"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr><td style="border-top:3px solid {SUNRISE};font-size:0;line-height:0;height:3px;">&nbsp;</td></tr></table></td></tr>
{kicker_row}
<tr><td class="px" style="padding:4px 32px 8px;">
{body}
</td></tr>
<tr><td class="px" style="padding:4px 32px 36px;">
<p class="hp" style="margin:0;font-family:{SANS};font-size:12px;line-height:19px;color:{PRESS};">{_style_links(footer_html)}</p>
</td></tr>
</table>
<!--[if mso]></td></tr></table><![endif]-->
</td></tr>
</table>
</body>
</html>"""
    return _localize(page, lang)
