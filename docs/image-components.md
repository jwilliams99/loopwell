# Local image component register

2 January 2027 · Private rehearsal only

The two [local replacement](image-review.md#local-replacement) archives
retain the same APK database entries and package SPDX documents as
the [initial rehearsal](../release/results.md) on the corresponding
architecture. The 35 package names, versions, declared terms, recipe
revisions and upstream locations agree across platforms. The table
groups outputs of the same recipe. Terms reproduce vendor declarations.
They do not establish which terms apply to every bundled file.

## How to verify

After verifying the local archive, compare its Trivy report with
`/usr/lib/apk/db/installed` and the package documents under
`/var/lib/db/sbom/`. Compare each package's name, version, licence,
recipe and revision with the corresponding SPDX package, installation
and source entries. The table abbreviates recipe revisions to 12
characters. Use the full revision in the SPDX reference for retrieval.

The vendor records identify `chainguard-dev/stereo` as the recipe
repository. Public HTTPS requests to all 26 recipe paths at their
recorded revisions returned 404. The 27 distinct upstream references
responded with HTTP 200 to header requests. That confirms reachability
only. Some point to specifications. Two packages lack a source location.
Request the matching recipes, patches, notices and source materials
from the supplier before any distribution decision.

## System packages

| Installed packages | Version | Declared terms | Recipe and revision | Vendor source references |
|---|---|---|---|---|
| `PQC-MLDSA` | 1-r0 | NIST-PD | `PQC-MLDSA.yaml` at `8d9b2f919e5c` | [PQC-MLDSA](https://csrc.nist.gov/pubs/fips/204/final) |
| `PQC-MLKEM` | 1-r0 | NIST-PD | `PQC-MLKEM.yaml` at `8d9b2f919e5c` | [PQC-MLKEM](https://csrc.nist.gov/pubs/fips/203/final) |
| `PQC-RFC-10024` | 1-r0 | LicenseRef-scancode-ietf | `PQC-RFC-10024.yaml` at `8d9b2f919e5c` | [PQC-RFC-10024](https://www.rfc-editor.org/info/rfc10024/) |
| `PQC-SLHDSA` | 1-r0 | NIST-PD | `PQC-SLHDSA.yaml` at `8d9b2f919e5c` | [PQC-SLHDSA](https://csrc.nist.gov/pubs/fips/205/final) |
| `libbrotlicommon1`, `libbrotlidec1`, `libbrotlienc1` | 1.2.1-r4 | MIT | `brotli.yaml` at `aff16b716f3a` | [brotli](https://github.com/google/brotli/archive/db24a98aed38a16de78cc05ca15cdd8dc2a0d92d.tar.gz) |
| `libbz2-1` | 1.0.8-r31 | bzip2-1.0.6 | `bzip2.yaml` at `6ea997c27460` | [git/bzip2](https://tarballs.cgr.dev/g/bd9e4cde2b52db644da8ff7b19a2e89df1ff408230201c86e08456c98ef2fc12-6a8690fc8d26c815e798c588f796eabe9d684cf0.tar.gz) |
| `ca-certificates-bundle` | 20261118-r0 | MPL-2.0 AND MIT | `ca-certificates.yaml` at `6c098409be1a` | [alpine/ca-certificates](https://tarballs.cgr.dev/a/f7f6555663adc30d4e3c43a90ddef6942dabe93d06f7a7201cf29d993222346a-2058424fda70ee478bcce872dcf141a0c5499ee0.tar.gz) |
| `libexpat1` | 2.11.0-r0 | MIT | `expat.yaml` at `8161550e8706` | [libexpat](https://github.com/libexpat/libexpat/archive/bbdb35e85b68284cb20ad8876c56e9b80175babb.tar.gz) |
| `libgcc`, `libstdc++` | 16.2.0-r5 | GPL-3.0-or-later WITH GCC-exception-3.1 | `gcc.yaml` at `80acf1077f43` | [gnutools/gcc](https://tarballs.cgr.dev/g/dc3e72361e36d33e861a0662815d63a4f1b8578521cc6935343a4aa87327bdec-78d4ac73dd391005b895a6148cd9831e28e1208b.tar.gz) |
| `gdbm` | 1.26-r10 | GPL-3.0-or-later | `gdbm.yaml` at `4ce290c5a355` | [git/gdbm](https://tarballs.cgr.dev/g/42740bd9e1a78209c3c68f439ab4397c34f0ed77c165a024d710bdd48e76d1df-8ca8f03ab6cc125139a395ec2d522aebb15f8060.tar.gz) |
| `glibc-2.44`, `glibc-2.44-locale-posix`, `ld-linux-2.44` | 2.44-r42 | LGPL-2.1-or-later | `glibc-2.44.yaml` at `d01a930e7432` | [gnutools/glibc](https://tarballs.cgr.dev/g/9390037ac2ec26cf74ce7c6709d852e0ce67205355e04fbdb9b9549f47a5bb40-ac9a357efef1c82ab0fac2e06929fdf20e44b3af.tar.gz) |
| `libffi` | 3.8.3-r0 | MIT | `libffi.yaml` at `aba96f66df20` | [libffi](https://github.com/libffi/libffi/archive/0051b11c99779f8aa9ea912919c8421dea3e7a24.tar.gz) |
| `mpdecimal` | 4.0.1-r7 | BSD-2-Clause | `mpdecimal.yaml` at `caf0c8c4a06f` | [mpdecimal](https://www.bytereef.org/software/mpdecimal/releases/mpdecimal-4.0.1.tar.gz) |
| `ncurses`, `ncurses-terminfo-base` | 6.6.20261226-r0 | MIT | `ncurses.yaml` at `de7498d086a6` | [ncurses-snapshots](https://github.com/ThomasDickey/ncurses-snapshots/archive/f280fc4bdddc41bf0d7b8767d575073706301877.tar.gz) |
| `openssl-4.0-libcrypto`, `openssl-4.0-libssl` | 4.0.5_git20261229-r0 | Apache-2.0 | `openssl-4.0.yaml` at `96a9ac283551` | [openssl](https://github.com/openssl/openssl/archive/f1e717457f34cf7aabbb05dc47683dc45d6c7b77.tar.gz) |
| `openssl-provider-legacy-allowed` | 4.1.1-r1 | Apache-2.0 | `openssl-provider-legacy-allowed.yaml` at `7f6a0a356489` | [openssl](https://github.com/openssl/openssl/archive/e6d19b7ea82019f3b12f1dc6c291e4d7bda36e39.tar.gz) |
| `py3-pip-wheel` | 26.3.1-r0 | MIT | `py3-pip.yaml` at `cbb5710d2d89` | [pip](https://github.com/pypa/pip/archive/b95c41a579e8dd1cbe06fd2ecd290599acd77d08.tar.gz), [urllib3](https://github.com/urllib3/urllib3/archive/b1d30ab61fe0db8f11092805e8c5ac43e091064a.tar.gz), [msgpack-python](https://github.com/msgpack/msgpack-python/archive/742cb6d7ad141343edcccc829b5b06d0c6f8fcb5.tar.gz), [python-certifi](https://github.com/certifi/python-certifi/archive/b60466c9f2882d9cf088943c650b0faac06c080c.tar.gz) |
| `python-3.15`, `python-3.15-base`, `python-3.15-runtime` | 3.15.3_git20261225-r0 | PSF-2.0 | `python-3.15.yaml` at `9c1aa02f34cf` | [cpython](https://github.com/python/cpython/archive/39507d158adb08071de52264b78afc47457c51b7.tar.gz) |
| `readline` | 8.3-r4 | GPL-3.0-or-later | `readline.yaml` at `4ce290c5a355` | [git/readline](https://tarballs.cgr.dev/g/ca1544b7a4361c29393002e6b6d7b40cf760179801b69a5c375d2d2ed53e109a-447b8290b3e2e2d117dc8e9cdb83b0dc6448a638.tar.gz) |
| `sqlite-libs` | 3.55.0-r0 | blessing | `sqlite.yaml` at `5cc0526f5c1d` | [sqlite](https://www.sqlite.org/2026/sqlite-src-3550000.zip) |
| `libuuid` | 2.42.4-r4 | GPL-3.0-or-later AND GPL-2.0-or-later AND GPL-2.0-only AND GPL-1.0-only AND LGPL-2.1-or-later AND BSD-1-Clause AND BSD-2-Clause AND BSD-3-Clause AND BSD-4-Clause-UC AND MIT AND CC-PDDC | `util-linux.yaml` at `bffb748abb9b` | [util-linux](https://github.com/util-linux/util-linux/archive/d76cbf8f13e65ff657344f7f6a90042cf755ba59.tar.gz) |
| `wolfi-baselayout` | 20230201-r31 | MIT | `wolfi-baselayout.yaml` at `ed415005c847` | None listed |
| `wolfi-openssl-cbom` | 1-r0 | Apache-2.0 | `wolfi-openssl-cbom.yaml` at `94ddcf603fd7` | None listed |
| `xz` | 5.8.5-r0 | GPL-3.0-or-later | `xz.yaml` at `1c1bfb8de529` | [xz](https://github.com/tukaani-project/xz/archive/4ff438ec456af147cd881dc2e168c7d555ef5b51.tar.gz) |
| `zlib` | 1.4-r1 | MPL-2.0 AND MIT | `zlib.yaml` at `7d2ac5521a1c` | [zlib](https://github.com/madler/zlib/archive/99623ef7097352da7993ba614161fd6a311e046e.tar.gz) |
| `libzstd1` | 1.6.0-r0 | BSD-2-Clause AND GPL-2.0-only | `zstd.yaml` at `71a6fed88f52` | [zstd](https://github.com/facebook/zstd/archive/916e8e70b33317d469a41ee837e47317807815c8.tar.gz) |

## Local override and pending checks

- The vendor SQLite source reference describes the original build. Use
  the [separate archive and compiler pins](image-review.md#local-replacement)
  and the tested binary digest for the replacement. Keep the exception
  with the raw inventories. Do not treat the inherited file hash as
  proof of the active library.
- Resolve missing locations for `wolfi-baselayout` and
  `wolfi-openssl-cbom`. Obtain and verify applicable source, build
  instructions and notices for all components, including the GNU
  libraries. Check the actual files in multi-licence packages and the
  components bundled in the system pip wheel.
- Preserve the three [Python wheel notices](provenance.md#runtime-and-build-inputs)
  and check the native dependencies within the wheels separately. The
  console has a [separate inventory](provenance.md#local-operator-console).

The register records gaps. It does not grant permission to redistribute
the images. Repeat this review on the exact release candidate.
