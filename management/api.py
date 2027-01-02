"""Isolated, single-installation operator API. One HTTPS request per connection."""

import argparse
import json
import re
import socket
import sqlite3
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from artexpit import activity, business, generate, inputs

from . import access, runtime, setup

ASSETS = Path(__file__).resolve().parent / "static"
MAX_REQUESTS = 180
TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript",
    ".css": "text/css",
}
CSP = "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; font-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"


class Refused(Exception):
    def __init__(self, status):
        self.status = status


def _aggregate(directory, trends):
    if directory is None:
        return {"state": "missing"}
    try:
        snapshot = activity.read(directory)
    except FileNotFoundError:
        return {"state": "missing"}
    except (OSError, ValueError, RuntimeError):
        return {"state": "invalid"}
    state = "live" if snapshot.recording else "failed"
    report = dict(
        state="stale" if snapshot.stale else state,
        started=snapshot.started,
        updated=snapshot.updated,
        recording=snapshot.recording,
        requests=sum(sum(row[:5]) for row in snapshot.rows),
        bytes=sum(row[5] for row in snapshot.rows),
    )
    if trends:
        report["rows"] = snapshot.rows
    return report


def _asset(path):
    if path == "/":
        file = ASSETS / "index.html"
    elif re.fullmatch(r"/assets/[A-Za-z0-9_-]+\.(?:js|css)", path):
        file = ASSETS / path[1:]
    else:
        raise Refused(404)
    if file.resolve() != file or not file.is_file():
        raise Refused(404)
    return file.read_bytes(), TYPES[file.suffix]


def _token(headers):
    auth = headers.get_all("Authorization", [])
    if not auth:
        return ""
    if len(auth) != 1 or not re.fullmatch(r"Bearer [A-Za-z0-9_-]{1,128}", auth[0]):
        raise Refused(401)
    return auth[0][7:]


def _length(headers):
    values = headers.get_all("Content-Length", [])
    if len(values) != 1 or not re.fullmatch("[0-9]{1,8}", values[0]):
        raise Refused(400)
    length = int(values[0])
    if length > 16384:
        raise Refused(413)
    return length


def _origin(headers, origin):
    if headers.get_all("Origin") != [origin] or headers.get_all("X-Loopwell") != ["1"]:
        raise Refused(403)
    if "Cookie" in headers or headers.get_all("Sec-Fetch-Site", ["same-origin"]) != [
        "same-origin"
    ]:
        raise Refused(403)
    if headers.get_all("Content-Type") != ["application/json"]:
        raise Refused(415)


def _payload(reader, length):
    raw = reader.read(length)
    if len(raw) != length:
        raise Refused(400)
    data = json.loads(raw.decode(), object_pairs_hook=inputs.unique_fields)
    if not isinstance(data, dict):
        raise Refused(400)
    return data


class Handler(BaseHTTPRequestHandler):
    wbufsize = 65536

    def log_message(self, *_):
        # Default logging includes untrusted paths. Audit belongs to the service.
        pass

    def send_error(self, code, message=None, explain=None):
        del message, explain  # Never echo parser details or untrusted input.
        self._send(405 if code == 501 else code, b'{"error":"request rejected"}')

    def _send(self, code, body, mime="application/json"):
        self.close_connection = True
        self.send_response_only(code)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _check(self):
        if self.headers.get_all("Host") != [self.server.authority]:
            raise Refused(403)
        if self.headers.defects or self.request_version != "HTTP/1.1":
            raise Refused(400)
        if any(
            h in self.headers
            for h in ("Transfer-Encoding", "Content-Encoding", "Expect")
        ):
            raise Refused(400)
        if not self.server.admit():
            raise Refused(429)

    def _post(self):
        action = self.path.removeprefix("/api/v1/")
        if self.path == action or action not in access.ACTIONS:
            raise Refused(404)
        _origin(self.headers, "https://" + self.server.authority)
        data = _payload(self.rfile, _length(self.headers))
        token = _token(self.headers)
        result = self.server.service.call(action, data, token)
        if action in ("current", "trends"):
            return _aggregate(self.server.feed, action == "trends")
        if action == "business_choices":
            return generate.labels()
        if action == "business_preview":
            return generate.preview(business.generate(data["config"]))
        if action == "settings":
            return self.server.settings
        if action == "preview":
            return setup.validate(data["config"])
        return result

    def do_GET(self):
        try:
            self._check()
            data, mime = _asset(self.path)
        except Refused as exc:
            self.send_error(exc.status)
        except (RuntimeError, OSError):
            self.send_error(404)
        else:
            self._send(200, data, mime)

    def do_POST(self):
        try:
            self._check()
            data = self._post()
        except Refused as exc:
            self.send_error(exc.status)
        except access.Limited:
            self.send_error(429)
        except access.Unauthenticated:
            self.send_error(401)
        except access.Denied:
            self.send_error(403)
        except (ValueError, RecursionError):
            self.send_error(400)
        except (sqlite3.Error, OSError):
            self.send_error(503)
        else:
            self._send(200, json.dumps(data, allow_nan=False).encode())


def _expire(sock):
    try:
        # Only interrupt TCP. The worker still owns the TLS wrapper.
        socket.socket.shutdown(sock, socket.SHUT_RDWR)
    except OSError:
        pass


class Server(ThreadingHTTPServer):
    daemon_threads = False
    allow_reuse_address = False
    request_queue_size = 16

    def __init__(self, ready, port, feed=None, settings=None) -> None:
        self.service = access.Service(ready)
        self.feed = feed
        self.slots = threading.BoundedSemaphore(8)
        self.window: deque[float] = deque()
        self.lock = threading.Lock()
        self.tls = ready.tls
        super().__init__((runtime.HOST, port), Handler)
        self.authority = f"{runtime.HOST}:{self.server_port}"
        self.settings = dict(
            settings or setup.validate({"version": 1}), console_port=self.server_port
        )

    def admit(self):
        with self.lock:
            stamp = time.monotonic()
            while self.window and self.window[0] <= stamp - 60:
                self.window.popleft()
            if len(self.window) >= MAX_REQUESTS:
                return False
            self.window.append(stamp)
            return True

    def handle_error(self, request, client_address):
        # Avoid printing peer addresses and exception text.
        pass

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self.slots.release()
            raise

    def finish_request(self, request, client_address):
        try:
            request.settimeout(5)
            with self.tls.wrap_socket(
                request, server_side=True, do_handshake_on_connect=False
            ) as secure:
                deadline = threading.Timer(10, _expire, args=(secure,))
                deadline.start()
                try:
                    secure.do_handshake()
                    super().finish_request(secure, client_address)
                    # Flush early rejections before closing on unread request data.
                    secure.shutdown(socket.SHUT_WR)
                    secure.settimeout(0.2)
                    for _ in range(4):
                        if not secure.recv(8192):
                            break
                finally:
                    deadline.cancel()
        finally:
            self.slots.release()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--directory", required=True, type=Path)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--activity-directory", type=Path)
    args = parser.parse_args(argv)
    try:
        settings = setup.settings_from(args.config)
        ready = runtime.prepare(args.directory)
        with Server(
            ready, settings["console_port"], args.activity_directory, settings
        ) as httpd:
            ready.store.record("startup")
            print(f"Management listening on https://{httpd.authority}", flush=True)
            httpd.serve_forever(poll_interval=0.1)
    except KeyboardInterrupt:
        return
    except (ValueError, RuntimeError, OSError, sqlite3.Error):
        parser.error("check the local configuration, TLS identity, storage and port")


if __name__ == "__main__":
    main()
