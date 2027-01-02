# Loopwell source and component review

Reviewed on 31 December 2026 for [v0.1](v0.1.md). The owner approved the
[Apache License 2.0](../LICENSE) for original Loopwell material. The
[notice](../NOTICE) identifies separately licensed material. The review
covers the source checkout and local build. **Image distribution remains
blocked.** Check source availability and all required notices again
against both final image inventories before requesting distribution.

## Source checkout

The baseline at `0fa6cd1` contained 78 tracked text files. The repository
history starts with the ArtexPit import at `9f7af73`. The history and
source headers establish what is present in this checkout. They cannot
establish the history of every line before import.

| Area | Evidence and treatment |
|---|---|
| 15 files in `artexpit/` and nine in `tools/` | Python source and inline templates. The [asset module](../artexpit/assets.py) generates the logo, icon, script and CSS. No separate font, media bundle or external application checkout enters the build. |
| [Response layouts](../artexpit/nginx.py) | The module cites ArtexPot and reproduces nginx output conventions. Preserve the [upstream nginx notice](../NGINX-LICENSE) with the simulated templates. The Python service does not run nginx. |
| 18 tests and 18 documentation files at baseline | Local tests and evaluation results. The [interoperability tests](../tests/test_interop.py) identify the public [NIST AES-GCM example](https://csrc.nist.gov/CSRC/media/Projects/Cryptographic-Standards-and-Guidelines/documents/examples/AES_GCM.pdf) and synthetic legacy fixtures. Retain those references. |
| 18 other files at baseline | Build configuration, hooks, CI, instructions and dependency locks. The README now links to an external experiment in place of reproducing the post. References do not grant rights to linked works. |

The licence, two notices, this review and the preview notes supplement
the baseline. The subsequent [local verification tools](../release/README.md)
and tests are original project code. They stay outside the runtime image,
as do the generated private bundles. The [Apache text](https://www.apache.org/licenses/LICENSE-2.0.txt)
has SHA-256 `cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30`.
The [nginx text](https://nginx.org/LICENSE) retains the upstream terms
with trailing whitespace removed.

## Runtime and build inputs

The [2 January register](image-components.md) reconciles the installed
system packages and the [replacement evidence](../release/sqlite-results.md)
records the local SQLite override. Source and notice checks remain open.

Both replacement archives match the 25 application and tool modules
and three licence and notice files at `2dabca8`. The [Dockerfile](../Dockerfile)
installs only the
[locked runtime packages](../requirements.txt) under `/app/packages`.
The [developer lock](../.github/requirements.txt) is separate. The pip
wheel downloaded by the build stage stays there. The base independently
contains a system package named `py3-pip-wheel`.

| Wheel | Declared terms in installed metadata | Retained files under `.dist-info/licenses` |
|---|---|---|
| cryptography 51.0.1 | Apache-2.0 OR BSD-3-Clause | LICENSE, LICENSE.APACHE, LICENSE.BSD |
| cffi 2.1.1 | MIT-0 | LICENSE |
| pycparser 3.12 | BSD-3-Clause | LICENSE |

These are the components’ own declarations. Preserve their notices.
The ARM64 cryptography backend reports OpenSSL 4.1.1. Check the native
components bundled inside wheels separately from the base OpenSSL packages.

The [pinned base](image-review.md) reports 35 installed system packages.
The APK database includes Python under PSF terms, glibc under LGPL
terms and packages such as readline and gdbm under GPL terms. The
Loopwell licence does not replace those terms. Before distribution,
match each component to its upstream notices and exact corresponding
source where required. Retain any required source or offer with the
artefact. The base package list alone cannot demonstrate fulfilment.
Record any gaps in the release review and withhold distribution until
resolved. Recheck the [SQLite findings](image-review.md) separately.

## Local operator console

The [npm lock](../console/package-lock.json) covers the browser build
and its developer tools. React, React DOM and Scheduler carry identical
[MIT terms](../console/THIRD_PARTY_LICENSES.txt) in the reviewed install.
Retain those terms alongside the generated static bundle. Review the
CycloneDX inventory from `make console-check` and check the actual built
contents, notices and signatures again before any distribution.
The simulator image excludes the console.
