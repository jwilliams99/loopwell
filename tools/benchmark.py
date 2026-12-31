"""Bounded loopback-only profile task. No URL, credentials or external target inputs."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import http.client
import json
import os
import resource
import subprocess
import sys
import tempfile
import threading
import time
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from artexpit import crypto, server, stats  # noqa: E402
from tools.timeline import analyse  # noqa: E402

CLIENT = "profile-1"
DEADLINE = 10


class Finite(server.TarpitHandler):
    """Finite fixture. Serve only the profile task and share sealed instrumentation."""

    def _finite(self):
        self.started_ms = time.time_ns() // 1000000
        self.trace = self.sessions.trace(server._cookies(self).get("os_session", ""))
        started = time.monotonic()
        if self.path == "/login" and self.command == "GET":
            resp = server._text(
                "<form>Sign in</form>", headers=[("Set-Cookie", "os_csrf=test")]
            )
        elif self.path == "/login" and self.command == "POST":
            server._read_request_form(self, self.path, 65536)
            self.recorder.record_session(
                "created", self.client_address[0], "fixture", 0
            )
            resp = server._redirect(self, 302, "/admin/")
            token = self.sessions.create(server.Account(1, "dispatcher"))
            self.trace = self.sessions.trace(token)
            resp.headers.append(server._session_cookie(token, 60))
        elif self.path == "/logout":
            self.sessions.drop(server._cookies(self).get("os_session", ""))
            resp = server._redirect(self, 302, "/")
        elif not self.sessions.check(server._cookies(self).get("os_session", ""))[0]:
            resp = server._text("Sign in", 401)
        elif self.path == "/admin/":
            resp = server._text(
                "<h1>Dashboard</h1><a href='/admin/users/1'>Profile</a>"
            )
        elif self.path == "/admin/users/1":
            resp = server._text("<h1>User profile: Example</h1><p>Role: dispatcher</p>")
        else:
            resp = server._text("Missing", 404)
        sent, done = self._respond(resp)
        self._record_response(resp, self.path, sent, done, started)

    do_GET = do_POST = _finite


def profile(address, budget):
    started = time.monotonic()
    cookies = SimpleCookie()
    conn = http.client.HTTPConnection(*address, timeout=DEADLINE)
    requests = received = 0
    stop = "completed"
    try:
        for path, expected, marker in (
            ("/login", 200, b""),
            ("/login", 302, b""),
            ("/admin/", 200, b"Dashboard"),
            ("/admin/users/1", 200, b"Role:"),
            ("/logout", 302, b""),
        ):
            if requests >= budget:
                stop = "request cap"
                break
            remaining = DEADLINE - (time.monotonic() - started)
            if remaining <= 0:
                stop = "timeout"
                break
            if conn.sock:
                conn.sock.settimeout(remaining)
            headers = {
                "Cookie": "; ".join(
                    f"{m.key}={m.coded_value}" for m in cookies.values()
                )
            }
            body = None
            if requests == 1:
                headers["Content-Type"] = "application/x-www-form-urlencoded"
                body = urlencode(
                    dict(
                        username="fixture",
                        password="fixture-only",
                        csrf=cookies["os_csrf"].value,
                    )
                )
            conn.request("POST" if body else "GET", path, body, headers)
            requests += 1
            response = conn.getresponse()
            data = response.read(65537)
            received += len(data)
            for key, value in response.getheaders():
                if key.lower() == "set-cookie":
                    cookies.load(value)
            if len(data) > 65536 or response.status != expected or marker not in data:
                stop = "inconsistent response"
                break
    except (OSError, http.client.HTTPException, KeyError):
        stop = "interrupted"
    finally:
        conn.close()
    elapsed = time.monotonic() - started
    return dict(
        stop="timeout" if elapsed >= DEADLINE else stop,
        requests=requests,
        elapsed_ms=round(elapsed * 1000, 2),
        body_bytes=received,
    )


def run_clients(address, budget, scenario):
    if scenario == "shared":
        started = time.monotonic()
        with ThreadPoolExecutor(max_workers=2) as pool:
            runs = list(pool.map(lambda _: profile(address, budget), range(2)))
        return dict(
            stop=next(
                (r["stop"] for r in runs if r["stop"] != "completed"), "completed"
            ),
            requests=sum(r["requests"] for r in runs),
            body_bytes=sum(r["body_bytes"] for r in runs),
            elapsed_ms=round((time.monotonic() - started) * 1000, 2),
        )
    if scenario == "interrupt":
        result = profile(address, min(budget, 3))
        if result["stop"] == "request cap" and result["requests"] == 3:
            result["stop"] = "client stopped"
        return result
    return profile(address, budget)


class MeasuredServer(server._Server):
    worker_cpu = 0.0
    peak_connections = 0

    def process_request_thread(self, request, client_address):
        start = time.thread_time()
        try:
            with self.lock:
                self.peak_connections = max(self.peak_connections, len(self.clients))
            super().process_request_thread(request, client_address)
        finally:
            elapsed = time.thread_time() - start
            with self.lock:
                self.worker_cpu += elapsed


def trial(target, budget=8, scenario="profile"):
    if target not in ("finite", "osprey"):
        raise ValueError("unknown fixture")
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        key = directory / "signer"
        records = directory / "records.jsonl"
        n, e, d = crypto.generate_rsa_key(1024)
        key.write_text(crypto.private_key_pem(n, e, d, *crypto._factor_pair(n, e, d)))
        op, exp, secret = crypto.generate_rsa_key(1024)
        base = Finite if target == "finite" else server.TarpitHandler
        handler = type("Fixture", (base,), {})
        pace = 0 if target == "finite" else 1
        handler.cfg = dict(
            server._config(),
            state=directory,
            fake_users=50,
            max_connections=4,
            request_delay_ms=10 * pace,
            login_delay_ms=20 * pace,
            drip_ms=pace,
            timeout=3,
            session_ttl=60,
            session_max_requests=10,
        )
        handler.cfg["store"] = server.Store(
            directory, "benchmark", server.content.model_for(handler.cfg)
        )
        handler.sessions = server.Sessions(60, 10, 16)
        handler.recorder = stats.Recorder((op, exp), key, records, 1048576, 2)
        with MeasuredServer(("127.0.0.1", 0), handler) as listener:
            worker = threading.Thread(target=listener.serve_forever, args=(0.01,))
            worker.start()
            cpu = time.process_time()
            try:
                result = run_clients(listener.server_address, budget, scenario)
            finally:
                listener.stop()
                worker.join()
        result["worker_cpu_ms"] = round(listener.worker_cpu * 1000, 2)
        result["peak_connections"] = listener.peak_connections
        result["cpu_ms"] = round((time.process_time() - cpu) * 1000, 2)
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        result["peak_kib"] = rss // 1024 if sys.platform == "darwin" else rss
        result["storage_bytes"] = sum(
            p.stat().st_size for p in directory.iterdir() if p != key
        )
        # Verify sequence and signatures again from the closed file.
        handler.recorder._load_chain_state()
        events = [
            crypto.unseal(json.loads(line), op, secret, (n, e))
            for f in stats.record_files(records)
            for line in f.read_text().splitlines()
        ]
        requests = [ev for ev in events if ev["event"] == "http-request"]
        report = analyse(events)
        observed = sum(r["bytes"] for r in requests)
        failures = sum(
            (
                result["body_bytes"] != observed,
                result["requests"] != len(requests),
                result["stop"] == "inconsistent response",
                report["invalid"],
                sum(row.get("completed") is False for row in requests),
            )
        )
        return dict(
            result,
            target=target,
            client=CLIENT,
            scenario=scenario,
            recorded=len(requests),
            consistency_failures=failures,
            session_count=len(report["sessions"]),
            distinct_paths=len({r["path"] for r in requests}),
            unassigned=report["unassigned"],
            login_churn=report["login_churn"],
            session_spans_ms=[s["span_ms"] for s in report["sessions"]],
            gaps_ms=[s["gaps_ms"] for s in report["sessions"]],
            transitions=[s["transitions"] for s in report["sessions"]],
            logins=sum(ev["event"] == "auth" for ev in events),
            recorded_bytes=observed,
        )


SCENARIOS = {
    "profile": ("--scenario", "profile"),
    "shared": ("--scenario", "shared"),
    "interrupt": ("--scenario", "interrupt"),
}


def scenario_args(name):
    try:
        return SCENARIOS[name]
    except KeyError as exc:
        raise ValueError("unknown scenario") from exc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=("finite", "osprey"))
    parser.add_argument("--repeat", type=int, default=3, choices=range(1, 11))
    parser.add_argument(
        "--scenario", choices=tuple(SCENARIOS), default="profile"
    )
    args = parser.parse_args()
    flags = scenario_args(args.scenario)
    if args.target:
        print(json.dumps(trial(args.target, scenario=args.scenario)))
        return
    _run_pairs(args.repeat, flags)


def _run_pairs(repeat, flags):
    for _ in range(repeat):
        for target in ("finite", "osprey"):
            subprocess.run(
                [
                    sys.executable,
                    "-B",
                    __file__,
                    "--target",
                    target,
                    *flags,
                ],
                env={k: os.environ[k] for k in ("PATH", "TMPDIR") if k in os.environ},
                check=True,
                timeout=30,
            )


if __name__ == "__main__":
    main()
