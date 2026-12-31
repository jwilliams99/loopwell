"""Run only in a disposable, network-disabled Linux candidate container."""

import os
import subprocess
import sys
from pathlib import Path

from artexpit import crypto
from tools.benchmark import Visit

STATE = Path("/state")
CGROUP = Path("/sys/fs/cgroup")
NETWORK = Path("/sys/class/net")
PROC = Path("/proc")


def memory(process: Path):
    lines = (process / "status").read_text().splitlines()
    return {
        key: int(value.split()[0])
        for key, value in (line.split(":", 1) for line in lines if ":" in line)
        if key in ("VmRSS", "VmHWM")
    }


def active_interfaces():
    # Linux can list inactive tunnel devices even with Docker networking off.
    return {
        path.name
        for path in NETWORK.iterdir()
        if path.is_dir() and int((path / "flags").read_text(), 16) & 1  # IFF_UP
    }


def main():
    state = STATE
    if os.getuid() == 0 or active_interfaces() != {"lo"}:
        raise SystemExit("run as an unprivileged user with networking disabled")
    cpu = (CGROUP / "cpu.max").read_text().split()
    memory_limit = int((CGROUP / "memory.max").read_text())
    if int(cpu[0]) != 2 * int(cpu[1]) or memory_limit != 2 * 1024**3:
        raise SystemExit("expected two CPUs and 2 GiB")
    public = state / "fixture-public.pem"
    if any(state.iterdir()):
        raise SystemExit("expected an empty disposable state volume")
    _, pem = crypto.generate_pem_pair(2048)
    public.write_text(pem)
    host = "127.0.0.1"
    env = dict(os.environ, ARTEXPIT_HOST=host, OPERATOR_PUBKEY=str(public))
    with subprocess.Popen(
        [sys.executable, "-B", "-u", "-m", "artexpit.server"],
        env=env,
        stdout=subprocess.PIPE,
        text=True,
    ) as service:
        try:
            if service.stdout is None or "listening" not in service.stdout.readline():
                raise SystemExit("service did not start")
            idle = memory(PROC / str(service.pid))
            visit = Visit((host, int(env["ARTEXPIT_PORT"])), 20, seconds=180)
            try:
                visit.request("/login")
                visit.request("/login", expected=302, login=True)
                visit.request("/admin/")
                visit.request("/health")
                for _ in range(8):
                    visit.request("/api/v1/users?limit=5")
                    visit.request("/health")
                print(
                    "requests",
                    len(visit.paths),
                    "idle KiB",
                    idle,
                    "normal KiB",
                    memory(PROC / str(service.pid)),
                )
            finally:
                visit.conn.close()
        finally:
            service.terminate()
            service.wait(timeout=20)
    if service.returncode:
        raise SystemExit("service did not stop cleanly")


if __name__ == "__main__":
    main()
