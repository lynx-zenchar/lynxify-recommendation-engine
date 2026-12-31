#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p models benchmarks/results
sha=3ed9af50d5367c0b9c795b294b00e7599e4943244f4cbd376869f3bfc87721b1
if [ ! -f models/effnet.pb ]; then
    curl --fail --location --proto '=https' --retry 2 https://essentia.upf.edu/models/feature-extractors/discogs-effnet/discogs-effnet-bs64-1.pb -o models/effnet.part
    echo "$sha  models/effnet.part" | sha256sum -c -
    mv models/effnet.part models/effnet.pb
fi
echo "$sha  models/effnet.pb" | sha256sum -c -
docker compose build
