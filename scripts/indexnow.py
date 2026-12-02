"""Build the IndexNow request body for a Pages deploy. Stdlib only: it runs on the bare runner.

    python3 scripts/indexnow.py --sitemap site/sitemap.xml [--changed FILE]

`--changed` lists the repository paths the push changed (`git diff --name-only`); without it,
every URL in the sitemap is sent. The key comes from INDEXNOW_KEY. Prints the JSON body for
`POST https://api.indexnow.org/indexnow`, or nothing when no indexable page changed; the URLs go
to stderr for the log.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlsplit

SITE = "site/"  # published at the site root by pages.yml
NOT_INDEXED = {"404.html"}  # noindex
NOT_PAGES = {"install.md", "llms.txt"}  # read by agents; no page renders or links them
KEY = re.compile(r"[A-Za-z0-9-]{8,128}")  # what IndexNow accepts
LOC = "{http://www.sitemaps.org/schemas/sitemap/0.9}loc"


def sitemap_urls(xml: str) -> list[str]:
    return [loc.text.strip() for loc in ET.fromstring(xml).iter(LOC) if loc.text]


def site_root(sitemap: list[str]) -> str:
    url = urlsplit(sitemap[0])
    return f"{url.scheme}://{url.netloc}/"


def changed_urls(changed: list[str] | None, sitemap: list[str]) -> list[str]:
    """The pages whose HTML changed. The whole sitemap when the diff is unknown (`None`) or a
    shared file under site/ changed (stylesheet, script, image, sitemap...), since it can change
    how every page renders. Paths outside site/ publish no page."""
    if changed is None:
        return sitemap
    root = site_root(sitemap)
    urls: list[str] = []
    for path in changed:
        if not path.startswith(SITE):
            continue
        rel = path.removeprefix(SITE)
        if rel in NOT_INDEXED or rel in NOT_PAGES:
            continue
        if rel == "index.html" or rel.endswith("/index.html"):
            urls.append(root + rel.removesuffix("index.html"))
        elif rel.endswith(".html"):
            urls.append(root + rel)
        else:
            return sitemap
    return list(dict.fromkeys(urls))


def request_body(urls: list[str], key: str, root: str) -> dict[str, object]:
    return {
        "host": urlsplit(root).netloc,
        "key": key,
        "keyLocation": f"{root}{key}.txt",
        "urlList": urls,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sitemap", type=Path, required=True)
    parser.add_argument("--changed", type=Path, help="file with one changed path per line")
    args = parser.parse_args(argv)

    key = os.environ.get("INDEXNOW_KEY", "")
    if not KEY.fullmatch(key):
        print("INDEXNOW_KEY must be 8-128 letters, digits or dashes", file=sys.stderr)
        return 2
    sitemap = sitemap_urls(args.sitemap.read_text(encoding="utf-8"))
    changed = None
    if args.changed:
        changed = [p for p in args.changed.read_text(encoding="utf-8").splitlines() if p]
    urls = changed_urls(changed, sitemap)
    if not urls:
        print("IndexNow: no indexable page changed", file=sys.stderr)
        return 0
    print(f"IndexNow: {len(urls)} URL(s)", *urls, sep="\n  ", file=sys.stderr)
    print(json.dumps(request_body(urls, key, site_root(sitemap))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
