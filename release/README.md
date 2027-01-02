# Local v0.1 candidate workflow

For v0.2 see the [separate operator workflow](operator.md).

See the [local rehearsal results](results.md). Keep both images private. A rehearsal signature identifies the files
tested with a particular key. It conveys no release approval or assurance
that a dependency is safe. The [image findings](../docs/image-review.md)
and [component review](../docs/provenance.md) still block distribution.

## Build from a reviewed revision

Run from the repository root on a trusted build machine with Git, Bash,
Docker Buildx, Trivy 0.77.0 and the [Python environment](../README.md#python-dependencies).
Use native builders or an emulator that supports both Linux architectures.
A clean rebuild needs network access to the pinned base, GCC builder,
SQLite source archive, wheels and Trivy database. These commands do not push, upload or sign anything.

```sh
umask 077
mkdir -p .local-preview
revision=$(git rev-parse --verify 'origin/main^{commit}')
out=.local-preview/first
bash release/build.sh "$revision" "$out"
bash release/build.sh "$revision" .local-preview/repeat
```

Use a full commit already reviewed and checked. Wait for the first
command to finish before the repeat to avoid sharing in-flight work.
Use new directories every time. A failed command leaves partial output
for investigation. Never sign an incomplete or failed build.

The builder passes a Git archive of the approved image inputs to Docker.
[BuildKit timestamp rewriting](https://github.com/moby/buildkit/blob/master/docs/build-repro.md)
uses the commit time. Each directory contains the commit, scanner version
and database timestamp, two Docker archives, full Trivy JSON reports and
two CycloneDX software bills of materials (SBOMs). Retain both directories
in restricted storage outside Git. The PR jobs run checks without signing
credentials. The local workflow is separate from those jobs.

## Review before signing

1. Check the recorded commit and scanner version. Inspect both scan
   reports and SBOMs for unexpected packages, versions, licences and
   findings. A high or critical result stops the build. Manually reconcile
   known issues that the scanner misses, including SQLite. Check every
   archive layer for exactly one regular `libsqlite3.so.*` file in total.
   Record its SHA-256 and the [local build inputs](../docs/image-review.md#local-replacement)
   alongside the inherited package inventory.
2. Compare both archives with `cmp` and compare the package names,
   versions and architectures in both inventories. SBOM identifiers
   and timestamps can vary. If archives differ, inspect the image
   configuration and layer hashes. Record differences. Never substitute
   the rebuild for a reviewed archive.
3. Record the review, unresolved items and test-only status. Keep
   release keys outside the build and PR environments. Use a separate
   disposable Ed25519 test key for a local rehearsal. Never use the
   telemetry signing key or the operator decryption key.

## Sign a reviewed local bundle

On a trusted signing host, use a fresh private working directory with
mode 0700 **outside** both the checkout and bundle. Set `keydir` to that
directory. Use OpenSSL 3 or later and a trusted checkout of these scripts.
The checksum list has a fixed order. Review it before signing.

```sh
umask 077
python3 -B -c 'from pathlib import Path; import sys; from release.verify import inventory; sys.stdout.buffer.write(inventory(Path(sys.argv[1])))' "$out" > "$out/SHA256SUMS"
openssl genpkey -algorithm ED25519 -out "$keydir/test.key"
openssl pkey -in "$keydir/test.key" -pubout -out "$keydir/test.pub"
openssl pkeyutl -sign -rawin -inkey "$keydir/test.key" \
  -in "$out/SHA256SUMS" -out "$out/SHA256SUMS.sig"
```

Keep the public key and approved commit on an independent trusted channel.
Destroy the temporary private key after the rehearsal. Do not treat a
key supplied alongside an untrusted archive as its own trust anchor.
Only the eight files named in the manifest are authenticated.

## Verify before loading

Use a private, immutable copy of the bundle. Supply the independently
trusted public key and expected **full** commit. Stop on any failure.

```sh
python3 -B release/verify.py "$out" "$keydir/test.pub" "$revision"
bash release/check.sh "$out" "$keydir/test.pub" "$revision"
```

The second command verifies again before loading either image. It checks
the platform and runs a first start, restart and resource probe with no
external networking or host ports. Confirm both starts report SQLite
3.55.0 without FTS5 on each architecture. Each container gets two CPUs and
2 GiB RAM. The probe requires Linux cgroup v2. It reports service process
resident memory in KiB after startup and after 20 sequential synthetic
requests, including sign-in, dashboard, API and health checks. The peak
includes startup. The measurement excludes the client and host overhead.
It does not predict behaviour under sustained load.

The check removes disposable volumes. Docker retains the loaded images.
For rollback, preserve the current state and follow the [recovery
checklist](../docs/recovery.md). Do not run the probe against an operator
volume. Only isolated local testing is supported. No update channel,
service-level commitment or unattended upgrade is provided.
