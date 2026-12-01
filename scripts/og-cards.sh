#!/usr/bin/env bash
# Regenerates the Open Graph cards (site/og/<lang>/<page>.png) and points every page's
# og:image and twitter:image tags at its own card. See scripts/og_cards.py.
#
#   scripts/og-cards.sh
#
# Runs in a throwaway image: python:3.12-slim with librsvg, pngquant, optipng, fontTools,
# uharfbuzz and Source Serif 4 4.005 (pinned by checksum). None of it is a Herald dependency.
# Needs docker and the network for the first build.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
IMAGE=herald-og-cards
FONTS=https://raw.githubusercontent.com/adobe-fonts/source-serif/4.005R/OTF

docker build -q -t "$IMAGE" - >/dev/null <<EOF
# syntax=docker/dockerfile:1
FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends librsvg2-bin pngquant optipng \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir fonttools==4.68.0 uharfbuzz==0.57.0
ADD --checksum=sha256:0f2b3699c57dd032db8c8d93b34f7dac72e60fa2638d209aa2e428dfb6eb6400 \
    $FONTS/SourceSerif4Display-Semibold.otf /fonts/
ADD --checksum=sha256:0525aba71e1d7293d3ef645f5a9b56101432d1f6c676cba388f800523c7b2111 \
    $FONTS/SourceSerif4Display-Regular.otf /fonts/
ADD --checksum=sha256:25e034392847d9965c92f98971b3646436b7ab919ece9118b0c0e5ec94c02efc \
    $FONTS/SourceSerif4-Semibold.otf /fonts/
RUN chmod 644 /fonts/*
EOF

docker run --rm --network none --user "$(id -u):$(id -g)" -v "$ROOT:/w" -w /w "$IMAGE" \
    python scripts/og_cards.py --fonts /fonts
