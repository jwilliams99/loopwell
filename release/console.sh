#!/usr/bin/env bash
# Make two application archives. No state, wheel downloads, containers or signing keys.
set -euo pipefail
umask 077
revision=$(git rev-parse --verify --end-of-options "${1:?supply a reviewed revision}")
out=${2:?supply a new private output directory}
mkdir -- "$out"
out=$(cd "$out" && pwd -P)
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
printf '%s\n' "$revision" > "$out/commit"
git archive "$revision" LICENSE NOTICE NGINX-LICENSE requirements.txt artexpit tools | tar -xf - -C "$work"
tar -cf "$out/simulator.tar" -C "$work" LICENSE NOTICE NGINX-LICENSE requirements.txt artexpit tools
git archive "$revision" management console | tar -xf - -C "$work"
(
    cd "$work/console"
    node tests/locks.mjs
    npm ci --ignore-scripts --no-fund
    npm run check
    npm sbom --sbom-format cyclonedx > "$out/console.cdx.json"
)
tar -cf "$out/operator.tar" -C "$work" LICENSE NOTICE NGINX-LICENSE requirements.txt management \
    artexpit/__init__.py artexpit/inputs.py artexpit/crypto.py artexpit/activity.py artexpit/legacy.py \
    artexpit/business.py artexpit/generate.py artexpit/world.py artexpit/persona.py \
    console/THIRD_PARTY_LICENSES.txt console/package.json console/package-lock.json
python3 -B -c 'from pathlib import Path; import sys; from release.verify import inventory; sys.stdout.buffer.write(inventory(Path(sys.argv[1]),console=True))' "$out" > "$out/SHA256SUMS"
