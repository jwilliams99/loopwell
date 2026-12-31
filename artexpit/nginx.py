"""nginx-verbatim response shapes for ArtexPit.

Byte-consistent with ArtexPot's nginx honeypots (pickled-backups/server.py):
error pages, autoindex listings, redirect Location forms, and the
ETag/Last-Modified/Range conventions nginx uses for static files.
"""

from __future__ import annotations

import hashlib
import time
import urllib.parse
from email.utils import formatdate

# A fixed, realistic epoch for the static world.  Every synthetic mtime in the
# pit is derived from this so timestamps are stable across restarts and visits.
BASE_EPOCH = 1795659000  # 2026-11-24 in the fiction; keep fixed, never time.time()


def http_date(ts: int | float) -> str:
    return formatdate(ts, usegmt=True)


def etag_for(path: str, size: int) -> str:
    """nginx-style `"<mtime-hex>-<size-hex>"` entity tag, stable per path."""
    mtime = path_mtime(path)
    return '"%x-%x"' % (mtime, size)


def path_mtime(path: str) -> int:
    """Deterministic plausible mtime: within a fixed 30-day deployment window."""
    h = int.from_bytes(hashlib.sha256(("mtime:" + path).encode()).digest()[:4], "big")
    return BASE_EPOCH - (h % (30 * 86400))


def error_page(code: int, msg: str) -> bytes:
    """The exact nginx error page layout."""
    return (
        f"<html>\r\n<head><title>{code} {msg}</title></head>\r\n"
        f"<body>\r\n<center><h1>{code} {msg}</h1></center>\r\n"
        f"<hr><center>nginx/1.24.0 (Ubuntu)</center>\r\n</body>\r\n</html>\r\n"
    ).encode()


def autoindex(urlpath: str, entries: list[tuple[str, str, str]]) -> bytes:
    """Byte-exact nginx autoindex: entries are (name, size, 'YYYY-MM-DD HH:MM')."""
    rows = []
    for disp, size, mt in entries:
        t = time.strptime(mt, "%Y-%m-%d %H:%M")
        pad = max(1, 51 - len(disp))
        rows.append(
            f'<a href="{urllib.parse.quote(disp)}">{disp}</a>'
            f'{" " * pad}{time.strftime("%d-%b-%Y %H:%M", t)} {size:>19}'
        )
    return (
        f"<html>\r\n<head><title>Index of {urlpath}</title></head>\r\n<body>\r\n"
        f"<h1>Index of {urlpath}</h1><hr><pre><a href=\"../\">../</a>\r\n"
        + "\r\n".join(rows)
        + "\r\n</pre><hr></body>\r\n</html>\r\n"
    ).encode()


def location_301(host: str, norm: str) -> str:
    """nginx absolute-form Location for directory redirects."""
    return f"http://{host}{norm}"
