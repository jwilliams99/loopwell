# Private SQLite replacement rehearsal

2 January 2027 · Linux ARM64 native and AMD64 emulated · Local testing only

Both simulator images built from the reviewed inputs at
[`2dabca8`](https://github.com/jwilliams99/loopwell/commit/2dabca8f7f002f28812ba2f32be77f583ae15bd2)
load SQLite 3.55.0 **without FTS5**. The original vendor image failed
the new compile-option assertion. On both replacements the option was
off, the module was absent and creating a temporary FTS5 table failed
with the expected missing-module error. No compiler was on the runtime
path. The [advisory review](../docs/image-review.md) still applies to
the original images. Host installations need a separate check.

## Evidence and limits

The build used the current simulator with optional counters. Compared
with [the earlier rehearsal](results.md), the image inputs changed in
the Dockerfile, server and activity module. We exported each locally
tested image by ID, without a registry upload. This was one cached build
per platform. A clean, repeated [candidate build](README.md) and final
review are still required before distribution.

| SHA-256 | ARM64 | AMD64 |
|---|---|---|
| Image manifest | `f9eaca845d33cc8f71832b70db5f9a67574f1bd50dc28e4dd14fbdf46c02e1a3` | `d7be9eb16193f1babfbc182e58062f9a0cc78fb20da85e5d41543b973a3fbe09` |
| Docker archive | `c8ed992fc07bd6ebcdaca159eedbb9a583f7a1c4940d9979841b95da51ecdcc9` | `cb768a7f95bb8aaca8a867f9b879309bb37347a8d134e1efc9ade3eeb85c48ff` |
| SQLite shared library | `ef90f3b43794324bce93d16788d91757b424af50a1d00195270b698f48ce85bd` | `f492e1057392faa955bb8936165e8ce1216d965ee1faa39d312549881915f4a5` |

Inspection of all seven layers in each archive found one regular
`libsqlite3.so.3.55.0` file in total. Neither vendor library remained.
The [system inventory](../docs/image-components.md) still records
the vendor package. Preserve this override alongside each inventory.

Trivy 0.77.0 reported no vulnerabilities in either archive's JSON scan
of 35 system and three Python packages. Both CycloneDX inventories
contained all 38 packages. The database downloaded on 2 January was
dated **31 December 2026 at 07:08 UTC**, already past its next update
time. The Wolfi feed also omits unfixed issues. Refresh the database,
repeat the manual review and check the exact release images before
any decision. Component notices and source review remain open.

## Offline checks

A disposable Ed25519 key signed the local eight-file manifest. A changed
manifest failed verification. The SHA-256 of the test public key file is
`a12387ae800b291158a234e04ef78133d087acbb4f9f61ec7b51a80bb2012ba1`.
Keep its trusted copy separately. This key grants no release authority.

The [offline check](check.sh) verified the signature, revision and
contents before loading. Both images passed first start and restart as
UID 65532 with no external network, a read-only root, dropped capabilities,
two CPUs and 2 GiB of memory. One simulator sample per architecture
measured resident process memory before and after 20 synthetic requests.

| Platform | Idle KiB | After requests KiB |
|---|---:|---:|
| ARM64 | 40,180 | 42,652 |
| AMD64 | 58,636 | 59,672 |

On separate disposable volumes the original verified `074662a` image
created accounts, an export and a sealed event. The replacement then
opened the volume and the original opened it again. Both transitions
preserved roles, export isolation and record sequence. The rollback
test expected the next sequence number to be four after three writes.
All keys and volumes were disposable test fixtures.
