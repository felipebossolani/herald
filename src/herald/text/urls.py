"""URL canonicalization used for exact dedup and history."""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

TRACKING_PARAMS = {
    "gclid",
    "fbclid",
    "dclid",
    "msclkid",
    "mc_cid",
    "mc_eid",
    "xtor",
    "cmpid",
    "ref",
    "ref_src",
    "ref_url",
    "src",
    "source",
    "ito",
    "itm_source",
    "itm_medium",
    "itm_campaign",
    "sr_share",
    "smid",
    "ocid",
    "outputType",
    "guccounter",
    "taid",
    "mod",
    "rss",
    "feed",
    "_ga",
    "_gl",
    "igshid",
    "spm",
    "s_cid",
    "cid",
    "share",
    "origin",
    "partner",
}
TRACKING_PREFIXES = ("utm_", "pk_", "mtm_", "hsa_", "__")


def canonical_url(url: str) -> str:
    """Normalize a URL so the same article from different links compares equal."""
    url = url.strip()
    parts = urlsplit(url)
    scheme = "https" if parts.scheme in ("http", "https", "") else parts.scheme
    host = parts.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    if host.startswith("amp."):
        host = host[4:]
    if host.endswith(":443") or host.endswith(":80"):
        host = host.rsplit(":", 1)[0]
    path = parts.path or "/"
    path = re.sub(r"/amp/?$", "/", path)
    path = re.sub(r"\.amp(\.html?)?$", r"\1", path)
    if len(path) > 1:
        path = path.rstrip("/")
    query = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=False)
        if k not in TRACKING_PARAMS
        and not k.lower().startswith(TRACKING_PREFIXES)
        and not (k == "amp")
    ]
    query.sort()
    return urlunsplit((scheme, host, path, urlencode(query), ""))


_PATH_DATE = re.compile(r"/((?:19|20)\d\d)/(0[1-9]|1[0-2])/(0[1-9]|[12]\d|3[01])(?:/|$)")


def url_date(url: str) -> datetime | None:
    """The day in a `/YYYY/MM/DD/` URL path (midnight UTC): when the page first went up."""
    m = _PATH_DATE.search(urlsplit(url).path)
    if not m:
        return None
    try:
        return datetime(int(m[1]), int(m[2]), int(m[3]), tzinfo=UTC)
    except ValueError:  # 2023/02/30
        return None


def url_id(url: str) -> str:
    return hashlib.sha1(canonical_url(url).encode()).hexdigest()[:16]


def domain(url: str) -> str:
    host = urlsplit(url).netloc.lower()
    return host[4:] if host.startswith("www.") else host
