# Private preview rehearsal

31 December 2026 · **Local testing only**. This is a record of a
[local run](README.md), with no image upload, public release or release
key. All image inputs came from the reviewed [source revision](https://github.com/jwilliams99/loopwell/commit/074662a727042bf9d1f4a8ac4d30932c6e76bb2f).
The workflow lives outside the images.

## Build and verification

- Docker Buildx 0.39.0 built two Linux platforms. Two initial exports
  shared in-flight build work. Editing the script during those runs
  caused a shell error after export. Neither run was signed. A subsequent
  clean, independent run completed. Its two archive digests matched both
  earlier exports. All 199 files under `/app` on each platform matched
  a separate build of the REL-8 image.
- Reviewed Trivy 0.77.0 JSON reports and CycloneDX inventories, with
  database timestamp 2026-12-31 01:11 UTC. Each scan listed 35 system
  and three Python packages. The component names and versions matched
  across the three builds for each architecture. Reports and inventories
  remain in local storage. The high and critical gate rejected a synthetic
  high finding. Both actual scans reported zero findings. The known
  [SQLite issues](../docs/image-review.md) still block distribution.
- Signed the final eight-file checksum list with a disposable Ed25519
  test key. Verified the signature, inventory and source commit before
  loading the archives. Appending a byte to an AMD64 archive copy failed
  verification. Removed the temporary private key. The public key digest
  below identifies this rehearsal only.

| File | SHA-256 |
|---|---|
| ARM64 archive | `b2d0984798d7f60680f5718731fe73875257f6b170b4faf8cc931606de3b44d4` |
| AMD64 archive | `55405faebe6bb2f40c22d113aa9e714f53bd9583b61fe83925f766f7bd8b4b2a` |
| Signed checksum list | `1f33c7b94f6c8f77d6b872de360cebdfc33f65d69b6230f529476a0d86911bd9` |
| Test public key, PEM | `6253225239cb7883dbb2d9971af38bdd888db9020ef02de1c0e3a91e93de31b7` |

## Operation

The Docker host was ARM64. Both platforms ran offline as UID 65532
with two CPUs and 2 GiB memory, read-only root and dropped capabilities.
A first start and restart checked signing identity, roles, export access
and sequence continuity. The [resource probe](probe.py) used 20
sequential requests against a separate disposable service per platform.

| Linux platform | Idle RSS | RSS after workflow | Peak RSS including startup |
|---|---:|---:|---:|
| ARM64 native | 39,908 KiB | 42,360 KiB | 42,360 KiB |
| AMD64 emulated | 58,984 KiB | 59,832 KiB | 59,832 KiB |

Both observations were under the [roadmap targets](../docs/PLAN.md#how-we-judge-progress).
They describe service process memory in this short workload. They exclude
host overhead. Repeat on native AMD64 before making capacity claims.

The verified ARM64 image opened a copy of a stopped, root-owned REL-5
fixture. A separate copy restored with the prior image retained the
signing identity, export ownership and chain continuity. Filling a
disposable 2 MiB filesystem suspended writes. Follow the
[recovery checklist](../docs/recovery.md) if a real installation fails.

## Decision

Keep these archives local. Before any release, resolve the SQLite
advisories and outstanding upstream notices and source requirements,
repeat the checks on the exact replacement images, use a separately
trusted release signer and obtain owner approval. A new digest requires
a new review.
