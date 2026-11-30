"""Record the embeddings used by tests/test_multilingual.py (needs the network once).

Run in a throwaway container from the base image, never in the test suite:

    docker run --rm -v "$PWD/tests/fixtures/multilingual:/fx" herald:base \
        uv run --no-sync python /fx/record.py /fx
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from herald.config import EmbeddingsConfig
from herald.models import Item
from herald.pipeline.prefilter import item_text, profile_text
from herald.profiles import parse_profile
from herald.text.embed import FastEmbedder


def main(fx: Path) -> None:
    rows = json.loads((fx / "items.json").read_text(encoding="utf-8"))
    now = datetime.now(UTC)
    texts = [
        item_text(
            Item(source_id="x", source_type="rss", title=r["title"], url="", published_at=now)
        )
        for r in rows
    ]
    pdir = fx / "profiles"
    for f in sorted(pdir.glob("[!_]*.md")):
        texts.append(profile_text(parse_profile(f.read_text(encoding="utf-8"), pdir)))
    model = EmbeddingsConfig().model
    vecs = FastEmbedder(model).embed(texts)
    out = {
        "model": model,
        "vectors": {t: [round(float(x), 6) for x in v] for t, v in zip(texts, vecs, strict=True)},
    }
    (fx / "vectors.json").write_text(json.dumps(out, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
