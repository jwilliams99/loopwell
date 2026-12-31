#!/usr/bin/env bash
# Only use a trusted local bundle. No registry access or host ports.
set -euo pipefail
out=${1:?supply a private build directory}
python3 -B release/verify.py "$out" "${2:?supply the trusted public key}" "${3:?supply the reviewed commit}"
for arch in arm64 amd64; do
    image=$(docker image load --quiet --input "$out/$arch.tar" |
        awk '/^Loaded image ID: sha256:/ {print $4}')
    [[ "$image" =~ ^sha256:[0-9a-f]{64}$ ]]
    test "$(docker image inspect "$image" --format '{{.Os}}/{{.Architecture}}')" = "linux/$arch"
    echo "Checking $arch $image"
    flags=(--rm -i --pull never --platform "linux/$arch" --network none --read-only
        --cap-drop ALL --security-opt no-new-privileges --cpus 2 --memory 2g --memory-swap 2g)
    (
        volume=$(docker volume create)
        trap 'docker volume rm "$volume" >/dev/null' EXIT
        for pass in first restart; do
            docker run "${flags[@]}" -v "$volume:/state" "$image" python3 -B - "$pass" < .github/container_check.py
        done
    )
    # The image declares /state as a volume. --rm removes this anonymous fixture.
    docker run "${flags[@]}" "$image" python3 -B - < release/probe.py
done
