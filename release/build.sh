#!/usr/bin/env bash
# Local build only. No push, signing keys, working-tree files or CI credentials.
set -euo pipefail
umask 077
revision=$(git rev-parse --verify --end-of-options "${1:?supply a reviewed commit}^{commit}")
out=${2:?supply a new output directory}
mkdir -- "$out"
printf '%s\n' "$revision" > "$out/commit"
epoch=$(git show -s --format=%ct "$revision")
trivy image --download-db-only
trivy --version > "$out/scanner.txt"
for arch in arm64 amd64; do
    prefix="$out/$arch"
    git archive "$revision" Dockerfile .dockerignore LICENSE NOTICE NGINX-LICENSE \
        requirements.txt artexpit tools |
        docker buildx build --platform "linux/$arch" --no-cache --provenance=false \
            --build-arg "SOURCE_DATE_EPOCH=$epoch" \
            --output "type=docker,dest=$prefix.tar,rewrite-timestamp=true" -
    trivy image --input "$prefix.tar" --skip-db-update --offline-scan \
        --scanners vuln --list-all-pkgs --format json --output "$prefix.scan.json"
    trivy convert --format cyclonedx --output "$prefix.cdx.json" "$prefix.scan.json"
    trivy convert --severity HIGH,CRITICAL --exit-code 1 "$prefix.scan.json"
done
