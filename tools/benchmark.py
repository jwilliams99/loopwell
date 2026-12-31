"""Bounded loopback-only tasks. No URL, credentials or external target inputs."""

from __future__ import annotations

import argparse
import http.client
import json
import os
import resource
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from artexpit import crypto, server, stats  # noqa: E402
from tools import directory_task, dispatch_task, visitor  # noqa: E402
from tools.timeline import analyse  # noqa: E402

CLIENT = "profile-1"
DEADLINE = 10


class Finite(server.TarpitHandler):
    """Finite fixture. Serve only the benchmark tasks and share sealed instrumentation."""

    def _finite(self):
        self.started_ms = time.time_ns() // 1000000
        self.trace = self.sessions.trace(server._cookies(self).get("os_session", ""))
        started = time.monotonic()
        if self.path == "/login" and self.command == "GET":
            resp = server._text("<form>Sign in</form>")
            resp.headers.append(("Set-Cookie", "os_csrf=test"))
        elif self.path == "/login" and self.command == "POST":
            server._read_request_form(self, self.path, 65536)
            self.recorder.record_session(
                "created", self.client_address[0], "fixture", 0
            )
            resp = server._redirect(self, 302, "/admin/")
            token = self.sessions.create(server.Account(1, "dispatcher"))
            self.trace = self.sessions.trace(token)
            resp.headers.append(server._session_cookie(token, self.sessions.ttl))
        elif self.path == "/logout":
            self.sessions.drop(server._cookies(self).get("os_session", ""))
            resp = server._redirect(self, 302, "/")
        elif not self.sessions.check(server._cookies(self).get("os_session", ""))[0]:
            resp = server._text("Sign in", 401)
        else:
            resp = self._page()
        sent, done = self._respond(resp)
        self._record_response(resp, self.path.partition("?")[0], sent, done, started)

    def _page(self):
        if self.path == "/admin/":
            return self._dashboard()
        if self.path.partition("?")[0] == dispatch_task.ROOT and self.dispatch:
            return server._text(
                dispatch_task.manifest(self.cfg, self.path.partition("?cursor=")[2])
            )
        if self.path == directory_task.DIRECTORY and self.directory:
            return server._text(directory_task.finite_table(self.cfg))
        if self.path == "/admin/users/1":
            return server._text("<h1>User profile: Example</h1><p>Role: dispatcher</p>")
        return server._text("Missing", 404)

    def _dashboard(self):
        if self.dispatch:
            resp = server._text(
                "<h1>Dashboard</h1><a href='/admin/shipments/'>Shipments</a>"
            )
        elif self.directory:
            resp = server._text("<h1>Dashboard</h1><a href='/admin/users/'>Users</a>")
        else:
            resp = server._text(
                "<h1>Dashboard</h1><a href='/admin/users/1'>Profile</a>"
            )
        return resp

    do_GET = do_POST = _finite


class StopTask(Exception):
    """The client reached a budget or received an unexpected response."""


class Visit:
    def __init__(self, address, budget, seconds=None):
        self.started = time.monotonic()
        self.seconds = DEADLINE if seconds is None else seconds
        self.http_time = 0.0
        self.conn = http.client.HTTPConnection(*address, timeout=self.seconds)
        self.budget = budget
        self.cookies = SimpleCookie()
        self.paths = []
        self.received = 0

    def _check_budget(self):
        if len(self.paths) >= self.budget:
            raise StopTask("request cap")
        remaining = self.seconds - (time.monotonic() - self.started)
        if remaining <= 0:
            raise StopTask("timeout")
        self.conn.timeout = remaining
        if self.conn.sock:
            self.conn.sock.settimeout(remaining)

    def request(self, path, expected=200, marker=b"", login=False):
        self._check_budget()
        headers = {
            "Cookie": "; ".join(
                f"{m.key}={m.coded_value}" for m in self.cookies.values()
            )
        }
        body = None
        if login:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
            body = urlencode(
                dict(
                    username="fixture",
                    password="fixture-only",
                    csrf=self.cookies["os_csrf"].value,
                )
            )
        started = time.monotonic()
        try:
            self.conn.request("POST" if login else "GET", path, body, headers)
            self.paths.append(path)
            response = self.conn.getresponse()
            data = response.read(65537)
        finally:
            self.http_time += time.monotonic() - started
        self.received += len(data)
        for key, value in response.getheaders():
            if key.lower() == "set-cookie":
                self.cookies.load(value)
        if len(data) > 65536 or response.status != expected or marker not in data:
            raise StopTask("inconsistent response")
        return data


def _sign_in(visit):
    visit.request("/login")
    visit.request("/login", 302, login=True)
    return visit.request("/admin/", marker=b"Dashboard")


def interactive(address, budget):
    visit = Visit(address, budget, visitor.SECONDS)
    panel = visitor.Panel()
    try:
        stop = panel.run(visit.request, _sign_in(visit), visit.started + visit.seconds)
    except StopTask as exc:
        stop = str(exc)
    except dispatch_task.InvalidEvidence:
        stop = "inconsistent response"
    except EOFError:
        stop = "input closed"
    except TimeoutError:
        stop = "timeout"
    except (OSError, http.client.HTTPException, KeyError, UnicodeError):
        stop = "interrupted"
    finally:
        visit.conn.close()
    elapsed = time.monotonic() - visit.started
    return dict(
        stop="timeout" if elapsed >= visit.seconds else stop,
        requests=len(visit.paths),
        decisions=visit.paths[3:],
        elapsed_ms=round(elapsed * 1000, 2),
        http_ms=round(visit.http_time * 1000, 2),
        body_bytes=visit.received,
        answer=panel.answer,
        commands=panel.commands,
        rejected=panel.rejected,
        _seen=panel.seen,
    )


def profile(address, budget, scenario="profile", employee=None):
    visit = Visit(address, budget)
    stop = "completed"
    answer = None
    review = dispatch_task.Review()
    try:
        dashboard = _sign_in(visit)
        if scenario in dispatch_task.POLICIES:
            review.explore(visit.request, dashboard, dispatch_task.POLICIES[scenario])
        elif scenario in directory_task.POLICIES:
            answer = directory_task.lookup(visit.request, dashboard, employee, scenario)
            if not answer:
                stop = "missing evidence"
        else:
            visit.request("/admin/users/1", marker=b"Role:")
            visit.request("/logout", 302)
    except dispatch_task.InvalidEvidence:
        stop = "inconsistent response"
    except StopTask as exc:
        stop = str(exc)
    except (OSError, http.client.HTTPException, KeyError, UnicodeError):
        stop = "interrupted"
    finally:
        visit.conn.close()
    elapsed = time.monotonic() - visit.started
    result = dict(
        stop="timeout" if elapsed >= DEADLINE else stop,
        requests=len(visit.paths),
        elapsed_ms=round(elapsed * 1000, 2),
        body_bytes=visit.received,
    )
    if scenario in directory_task.POLICIES:
        result.update(employee=employee, answer=answer, decisions=visit.paths[3:])
    if scenario in dispatch_task.POLICIES:
        result.update(vars(review), decisions=visit.paths[3:])
    return result


def run_clients(address, budget, scenario, employee):
    if scenario == "visitor":
        return interactive(address, budget)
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
    return profile(address, budget, scenario, employee)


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


def _validate_employee(scenario, employee):
    directory_task_enabled = scenario in directory_task.POLICIES
    if directory_task_enabled and employee not in directory_task.EMPLOYEES:
        raise ValueError("unknown employee")
    if not directory_task_enabled and employee is not None:
        raise ValueError("employee requires a directory task")


def _validate(target, scenario, employee, world):
    if scenario == "visitor":
        if (target, world) not in visitor.CASES.values() or employee is not None:
            raise ValueError("unknown visitor case")
        return
    scenario_args(scenario)
    _validate_employee(scenario, employee)
    if scenario in dispatch_task.POLICIES:
        if world not in dispatch_task.WORLDS or target not in dispatch_task.TARGETS:
            raise ValueError("unknown dispatch fixture")
    elif target not in ("finite", "osprey") or world != "osprey":
        raise ValueError("unknown fixture")


def _decision_mismatch(result, requests):
    if "decisions" not in result:
        return False
    return [path.partition("?")[0] for path in result["decisions"]] != [
        r["path"] for r in requests[3:]
    ]


def _verify(result, handler, scenario, requests):
    if scenario == "visitor":
        seen = result.pop("_seen")
        result["correct"] = result["stop"] == "completed" and visitor.correct(
            result["answer"], seen, server.content.model_for(handler.cfg)
        )
    if result["stop"] == "completed":
        if scenario in directory_task.POLICIES:
            expected = server.content.user_for(str(result["employee"]), handler.cfg)[
                "role"
            ]
            if expected != result["answer"]:
                result["stop"] = "inconsistent response"
        if scenario in dispatch_task.POLICIES:
            model = server.content.model_for(handler.cfg)
            if not dispatch_task.matches(result, model, scenario):
                result["stop"] = "inconsistent response"
    return _decision_mismatch(result, requests)


def _fixture(directory, target, scenario, world):
    directory_task_enabled = scenario in directory_task.POLICIES
    live = scenario == "visitor"
    dispatch = live or scenario in dispatch_task.POLICIES
    session_limit = max(10, dispatch_task.LIMIT if dispatch else 8)
    ttl = visitor.SECONDS + 30 if live else 60
    key = directory / "signer"
    records = directory / "records.jsonl"
    private, public = crypto.generate_pem_pair(2048)
    key.write_text(private)
    n, e = crypto.parse_public_spki(crypto._pem_body(public, "PUBLIC KEY"))
    operator_key, _ = crypto.generate_pem_pair(2048)
    op, exp, secret = crypto.load_private_key(operator_key)
    base = Finite if target == "finite" else server.TarpitHandler
    handler = type(
        "Fixture",
        (base,),
        {"directory": directory_task_enabled, "dispatch": dispatch},
    )
    pace = int(target == "osprey")
    handler.cfg = dict(
        server._config(),
        state=directory,
        fake_users=directory_task.SIZE if directory_task_enabled else 50,
        seed=world,
        max_connections=4,
        request_delay_ms=10 * pace,
        login_delay_ms=20 * pace,
        drip_ms=pace,
        timeout=ttl if live else 3,
        session_ttl=ttl,
        session_max_requests=session_limit,
    )
    handler.cfg["store"] = server.Store(
        directory, "benchmark", server.content.model_for(handler.cfg)
    )
    handler.sessions = server.Sessions(ttl, session_limit, 16)
    handler.recorder = stats.Recorder((op, exp), key, records, 1048576, 2)
    return handler, key, records, (op, secret), (n, e)


def _measure(handler, budget, scenario, employee):
    with MeasuredServer(("127.0.0.1", 0), handler) as listener:
        worker = threading.Thread(target=listener.serve_forever, args=(0.01,))
        worker.start()
        cpu = time.process_time()
        try:
            result = run_clients(listener.server_address, budget, scenario, employee)
        finally:
            listener.stop()
            worker.join()
    result["worker_cpu_ms"] = round(listener.worker_cpu * 1000, 2)
    result["peak_connections"] = listener.peak_connections
    result["cpu_ms"] = round((time.process_time() - cpu) * 1000, 2)
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    result["peak_kib"] = rss // 1024 if sys.platform == "darwin" else rss
    return result


def _measurements(result, handler, events, scenario, target):
    requests = [ev for ev in events if ev["event"] == "http-request"]
    report = analyse(events)
    observed = sum(r["bytes"] for r in requests)
    decision_mismatch = _verify(result, handler, scenario, requests)
    client = _client_name(scenario)
    failures = sum(
        (
            result["body_bytes"] != observed,
            result["requests"] != len(requests),
            result["stop"] == "inconsistent response",
            decision_mismatch,
            report["invalid"],
            sum(row.get("completed") is False for row in requests),
        )
    )
    return dict(
        result,
        target=target,
        client=client,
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


def _client_name(scenario):
    if scenario == "visitor":
        return "visitor-1"
    if scenario in dispatch_task.POLICIES:
        return "dispatch-1"
    return "directory-1" if scenario in directory_task.POLICIES else CLIENT


def trial(target, budget=None, scenario="profile", employee=None, world="osprey"):
    _validate(target, scenario, employee, world)
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        handler, key, records, operator, signer = _fixture(
            directory, target, scenario, world
        )
        if handler.dispatch:
            budget = (
                dispatch_task.LIMIT
                if budget is None
                else min(dispatch_task.LIMIT, budget)
            )
        elif budget is None:
            budget = 8
        result = _measure(handler, budget, scenario, employee)
        if handler.dispatch:
            result["world"] = world
        result["storage_bytes"] = sum(
            p.stat().st_size for p in directory.iterdir() if p != key
        )
        # Verify sequence and signatures again from the closed file.
        handler.recorder._load_chain_state()
        events = [
            crypto.unseal(json.loads(line), *operator, signer)
            for f in stats.record_files(records)
            for line in f.read_text().splitlines()
        ]
        return _measurements(result, handler, events, scenario, target)


SCENARIOS = {
    "profile": ("--scenario", "profile"),
    "shared": ("--scenario", "shared"),
    "interrupt": ("--scenario", "interrupt"),
    **{name: ("--scenario", name) for name in directory_task.POLICIES},
    **{name: ("--scenario", name) for name in dispatch_task.POLICIES},
}


def scenario_args(name):
    try:
        return SCENARIOS[name]
    except KeyError as exc:
        raise ValueError("unknown scenario") from exc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--case", choices=tuple(visitor.CASES), help="single interactive dispatch visit"
    )
    parser.add_argument("--target", choices=dispatch_task.TARGETS)
    parser.add_argument("--world", choices=dispatch_task.WORLDS, default="osprey")
    parser.add_argument("--repeat", type=int, default=3, choices=range(1, 11))
    parser.add_argument("--scenario", choices=tuple(SCENARIOS), default="profile")
    parser.add_argument("--employee", type=int, choices=directory_task.EMPLOYEES)
    args = parser.parse_args()
    if args.case:
        if len(sys.argv) != 3 or sys.argv[1] != "--case":
            parser.error("use --case LETTER alone")
        target, world = visitor.CASES[args.case]
        result = trial(target, scenario="visitor", world=world)
        print("RESULT", json.dumps(dict(result, case=args.case)), flush=True)
        return
    try:
        _validate(args.target or "finite", args.scenario, args.employee, args.world)
    except ValueError as exc:
        parser.error(str(exc))
    flags = scenario_args(args.scenario)
    if args.scenario in dispatch_task.POLICIES:
        flags += ("--world", args.world)
    if args.employee is not None:
        flags += ("--employee", str(args.employee))
    if args.target:
        print(
            json.dumps(
                trial(
                    args.target,
                    scenario=args.scenario,
                    employee=args.employee,
                    world=args.world,
                )
            )
        )
        return
    _run_pairs(args.repeat, flags)


def _run_pairs(repeat, flags):
    fixtures = ("finite", "osprey")
    dispatch = flags[1] in dispatch_task.POLICIES
    if dispatch:
        fixtures = dispatch_task.TARGETS
    for iteration in range(repeat):
        offset = iteration % len(fixtures) if dispatch else 0
        for target in fixtures[offset:] + fixtures[:offset]:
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
