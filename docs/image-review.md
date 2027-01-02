# Container image review

## Local replacement

On 2 January 2027 the owner approved a local replacement build and
tests on both architectures. **Distribution remains blocked.** This
change applies only to newly built simulator images. It leaves existing
archives, host Python, the management service and vendor packages alone.

The [Dockerfile](../Dockerfile) builds the SQLite 3.55.0 amalgamation
directly with a digest-pinned GCC 15 Bookworm stage. Compilation runs
without networking. It keeps the base's optional SQLite features apart
from [FTS5](https://sqlite.org/fts5.html#compiling_and_using_fts5).
The final stage takes the merged filesystem, including the original APK
database and vendor SBOMs, to avoid carrying the old library in a lower
layer. The compiler and source tree stay in the build stage.

| Input | Verification |
|---|---|
| [SQLite archive](https://sqlite.org/2026/sqlite-autoconf-3550000.tar.gz) | [Published SHA3-256](https://sqlite.org/download.html) checked on 2 January 2027, `21ba795069fe2197759d1622c281c299e1953c6640c327bc5604e2b0a8367a27` |
| Same archive | Docker ADD SHA-256 `1d9c4569215c99f8e8e1c4a8aa405a89105de45bb1ce010a6bfba9dfa74049e8` |
| Compiler | GCC 15 Bookworm index `sha256:9ca91b05c7b07d2979f16413e8b2cd6ec8a7c80ffca4121ccab0aeba33f90460` |

**Inventory exception.** The inherited APK record for `sqlite-libs`
3.55.0-r0 still describes the vendor file. The active file at
`/usr/lib/libsqlite3.so.3.55.0` is a local build. Keep its digest,
source, flags, [upstream dedication](https://sqlite.org/copyright.html)
and test results with each inventory. Review SQLite advisories separately
on every base or source update. Confirm the base symlink and optional
features again. A vendor update could restore the affected feature.

The [image check](../.github/container_check.py) requires the expected
SQLite version, checks the compile option and module list, and requires
an in-memory FTS5 table creation to fail with the missing-module error.
It also checks for compiler executables on the runtime path. Run both
passes of the [offline volume test](../release/check.sh) and review the
full inventories before considering a candidate. Keep the original
archives separate. An upstream fix remains preferable when available.

The [private results](../release/sqlite-results.md) record both platform
digests, the layer inspection and the remaining scanner and component
limitations. The evidence below describes the original vendor build.

## Original vendor image

Reviewed 31 December 2026 for [REL-1](ai-planning/loopwell_community_preview.md#phase-1--resolve-release-blockers).

**Owner decision.** On 31 December 2026, jwilliams99 approved the
refreshed image for isolated local testing only. Recheck by 14 January
2027. Distribution requires verified fixes and separate approval.

**Distribution blocked.** The ARM64 build includes SQLite 3.55.0 with FTS5
enabled. Two high-severity advisories cover this combination. The
[application](../artexpit/storage.py) uses its own schema and queries.
It does not create FTS5 tables or offer a SQL console. These limits reduce
exposure but do not establish that the library is fixed.

## Evidence

On Linux ARM64, Trivy 0.77.0 with database revision 31 December 2026
at 12:11 Australia/Sydney reported the following operating system packages
and high or critical package findings. Each row uses an immutable image index.

| Image | Packages | High | Critical |
|---|---:|---:|---:|
| [Debian Python 3.12 slim](https://github.com/jwilliams99/loopwell/blob/cefada1/Dockerfile) | 87 | 54 | 0 |
| [Previous Chainguard Python](https://github.com/jwilliams99/loopwell/blob/ef25135/Dockerfile) | 35 | 0 | 0 |
| [Refreshed Chainguard Python](https://github.com/jwilliams99/loopwell/blob/074662a/Dockerfile) | 35 | 0 | 0 |

The AMD64 base had the same 35 package names and versions and passed the
high and critical scan. Local restart evidence is for ARM64 only.

Reviewed index `sha256:eab23edc9a9c42351600f625c2270b784dd114dc90af8f0ae3ec37436f9f6af9`.
Only `glibc-2.44`, `glibc-2.44-locale-posix` and `ld-linux-2.44` changed
between the two ARM64 Chainguard inventories, from 2.44-r41 to 2.44-r42.
The [Debian scan](https://trivy.dev/docs/latest/coverage/os/debian/) covers
unfixed issues. The [Wolfi scan](https://trivy.dev/docs/latest/coverage/os/wolfi/)
excludes them. An earlier database snapshot reproduced only 53 findings.
The fresh database added CVE-2026-159452.

## Disposition of the 17 Debian advisories

The Debian report listed no fixed versions. The links below point to the
Debian tracker and its upstream references. Compare the installed versions
with the [Wolfi](https://packages.wolfi.dev/os/security.json) and
[Chainguard](https://packages.cgr.dev/chainguard/security.json) security feeds.
A missing entry gives no assurance about a fix.

| Debian source | Findings | Advisory | Evidence in the refreshed image |
|---|---:|---|---|
| SQLite | 2 | [CVE-2026-154739](https://security-tracker.debian.org/tracker/CVE-2026-154739), [CVE-2026-154740](https://security-tracker.debian.org/tracker/CVE-2026-154740) | **Open.** Both apply through 3.55.0 with FTS5. No backport confirmed for `sqlite-libs` 3.55.0-r0. |
| SQLite | 3 | [CVE-2026-119373](https://security-tracker.debian.org/tracker/CVE-2026-119373), [CVE-2026-119374](https://security-tracker.debian.org/tracker/CVE-2026-119374), [CVE-2026-119379](https://security-tracker.debian.org/tracker/CVE-2026-119379) | The upstream fixes shipped in 3.54.0. The candidate uses 3.55.0. |
| SQLite | 2 | [CVE-2026-119586](https://security-tracker.debian.org/tracker/CVE-2026-119586), [CVE-2026-159452](https://security-tracker.debian.org/tracker/CVE-2026-159452) | 3.55.0 includes the upstream fixes. The SQLite command-line shell is also absent. |
| glibc | 2 | [CVE-2026-146838](https://security-tracker.debian.org/tracker/CVE-2026-146838) | Both feeds record the fix in 2.44-r34. The candidate has 2.44-r42. |
| ncurses | 4 | [CVE-2025-69720](https://security-tracker.debian.org/tracker/CVE-2025-69720) | 6.6.20261226 is newer than the affected releases before 6.5-20251213. |
| util-linux | 36 | [CVE-2026-76642](https://security-tracker.debian.org/tracker/CVE-2026-76642), [CVE-2026-78408](https://security-tracker.debian.org/tracker/CVE-2026-78408), [CVE-2026-78409](https://security-tracker.debian.org/tracker/CVE-2026-78409), [CVE-2026-78410](https://security-tracker.debian.org/tracker/CVE-2026-78410) | Only `libuuid` 2.42.4-r4 remains. The affected mount and namespace tools are absent. |
| systemd, ACL, dpkg and Perl | 5 | [CVE-2026-16742](https://security-tracker.debian.org/tracker/CVE-2026-16742), [CVE-2026-54369](https://security-tracker.debian.org/tracker/CVE-2026-54369), [CVE-2026-91094](https://security-tracker.debian.org/tracker/CVE-2026-91094), [CVE-2026-9538](https://security-tracker.debian.org/tracker/CVE-2026-9538) | None of these four source packages appears in the inventory. |

## Recheck before distribution

1. Obtain vendor evidence of fixes for both open advisories, or verify a
   replacement build without the affected feature. Recheck the active SQLite
   library with `sqlite3.sqlite_version` and
   `SELECT sqlite_compileoption_used('ENABLE_FTS5')` on a fresh in-memory
   database. The ARM64 candidate returned 3.55.0 and 1.
2. Resolve the replacement index and compare both platform inventories
   with `trivy image --scanners vuln --list-all-pkgs --format json` using
   the same current database. Reconcile outstanding advisories manually.
3. Repeat the [CI build, restart and image gate](../.github/workflows/quality.yml).
   The local ARM64 build passed both starts as UID 65532 on a disposable
   volume with networking disabled, all capabilities dropped and the root
   filesystem read-only. It preserved the account and record sequence.
   The high and critical scan passed. Keep the signing, inventory retention
   and owner approval requirements for the final candidate.
