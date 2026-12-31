"""HTTP response construction, caching and archive range delivery."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from . import content, nginx

CHUNK = 256
BACKUP_CHUNK = 262144  # 256 KiB


@dataclass(repr=False, eq=False)
class Response:
    code: int
    ctype: str
    chunks: Iterable[bytes]
    length: int
    headers: list[tuple[str, str]] = field(default_factory=list)
    route: str = field(init=False, default="fast")
    drip_ms: int | None = field(init=False, default=None)
    chunk_size: int = field(init=False, default=CHUNK)

    @property
    def paced(self) -> bool:
        return self.code != 404 and self.route in ("html", "json")

    def body_chunks(self):
        """Group generated data into the configured write size and a final tail."""
        buf = bytearray()
        for chunk in self.chunks:
            buf.extend(chunk)
            offset = 0
            while len(buf) - offset >= self.chunk_size:
                yield buf[offset : offset + self.chunk_size]
                offset += self.chunk_size
            if offset:
                del buf[:offset]
        if buf:
            yield buf


def _text(
    body: str,
    code: int = 200,
    ctype: str = "text/html; charset=utf-8",
    route: str = "html",
    drip_ms=None,
) -> Response:
    data = body.encode()
    response = _bytes(data, ctype, code, route=route)
    response.drip_ms = drip_ms
    return response


def _bytes(
    data: bytes, ctype: str, code: int = 200, headers=None, route: str = "fast"
) -> Response:
    response = Response(code, ctype, iter([data]), len(data), headers or [])
    response.route = route
    return response


def _maybe_304(handler, path: str, resp: Response) -> Response:
    """Static-file conditional handling, nginx-style."""
    etag = nginx.etag_for(path, resp.length)
    inm = handler.headers.get("If-None-Match", "")
    if inm and etag in inm:
        return Response(304, resp.ctype, iter([]), 0, resp.headers)
    ims = handler.headers.get("If-Modified-Since")
    if ims and not inm:
        # serve 304 unless the client's date predates our stable mtime
        try:
            import email.utils

            ims_ts = email.utils.parsedate_to_datetime(ims).timestamp()
            if ims_ts >= nginx.path_mtime(path):
                return Response(304, resp.ctype, iter([]), 0, resp.headers)
        except (TypeError, ValueError):
            pass
    resp.headers = resp.headers + [
        ("Last-Modified", nginx.http_date(nginx.path_mtime(path))),
        ("ETag", etag),
        ("Accept-Ranges", "bytes"),
    ]
    return resp


def _redirect(handler, code: int, location: str) -> Response:
    host = handler.headers.get("Host", "localhost")
    if location.startswith("/"):
        location = f"http://{host}{location}"  # nginx absolute-form
    return _bytes(b"", "text/html", code, headers=[("Location", location)])


def _backup_response(handler, name: str, size: int, cfg: dict) -> Response:
    """Stream a valid tar backup in big slow chunks, honoring single Range."""
    headers = [
        ("Last-Modified", nginx.http_date(nginx.path_mtime("/backups/" + name))),
        ("Accept-Ranges", "bytes"),
    ]
    interval = _requested_range(handler.headers.get("Range", ""), size)
    if interval is None:
        response = Response(
            200,
            "application/x-tar",
            content.backup_stream(name, size, cfg),
            size,
            headers,
        )
    else:
        start, end = interval
        headers.append(("Content-Range", f"bytes {start}-{end}/{size}"))
        chunks = content.backup_slice(name, size, start, end, cfg)
        response = Response(206, "application/x-tar", chunks, end - start + 1, headers)
    response.route = "backup"
    response.drip_ms = cfg["backup_chunk_ms"]
    response.chunk_size = BACKUP_CHUNK
    return response


def _requested_range(rng: str, size: int) -> tuple[int, int] | None:
    """Only a single valid range selects a partial response."""
    if not rng.startswith("bytes=") or "," in rng:
        return None
    a, _, b = rng[6:].partition("-")
    try:
        start = int(a) if a else max(0, size - int(b))
        end = min(int(b) if (a and b) else size - 1, size - 1)
    except ValueError:
        return None
    return (start, end) if 0 <= start <= end < size else None
