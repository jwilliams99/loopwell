"""Optional one-way feed of sealed HTTP counts. No request strings cross this boundary."""

import contextlib
import os
import re
import secrets
import stat
import struct
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

INTERVAL = 5
_NAME = "activity.bin"
_MAGIC = b"LWA1"
_HEADER = struct.Struct("!4sQQB")
_ROW = struct.Struct("!6Q")  # 1xx through 5xx, then body bytes
_MINUTES = 60
_SIZE = _HEADER.size + _MINUTES * _ROW.size
_MAX = (2**53 - 1) // (_MINUTES * 6)  # totals remain exact in JavaScript


def now():
    return int(time.time())


@dataclass(frozen=True)
class Snapshot:
    started: int
    updated: int
    recording: bool
    rows: tuple[tuple[int, ...], ...]
    stale: bool


def _decode(raw):
    if len(raw) != _SIZE:
        raise ValueError("wrong activity size")
    magic, started, updated, health = _HEADER.unpack_from(raw)
    age = now() - updated
    if magic != _MAGIC or health > 1 or not 0 < started <= updated or age < 0:
        raise ValueError("invalid activity header")
    return Snapshot(
        started, updated, bool(health), _rows(raw, updated, started), age > 30
    )


def _rows(raw, updated, started):
    rows = tuple(_ROW.iter_unpack(raw[_HEADER.size :]))
    count = min(_MINUTES, 1 + updated // 60 - started // 60)
    if any(any(row) for row in rows[:-count]):
        raise ValueError("unexpected activity before startup")
    for row in rows[-count:]:
        if max(row) > _MAX or (row[-1] and not any(row[:-1])):
            raise ValueError("invalid activity counters")
    return rows[-count:]


def _directory(path: Path):
    if not path.is_absolute() or path.resolve() != path:
        raise ValueError("expected a dedicated absolute activity directory")
    return os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY)


def read(directory: Path) -> Snapshot:
    """Read a single bounded regular file from the read-only mount."""
    folder = _directory(directory)
    try:
        mode = os.stat(_NAME, dir_fd=folder, follow_symlinks=False).st_mode
        if stat.S_ISLNK(mode):
            raise OSError("activity links are forbidden")
        if not stat.S_ISREG(mode):
            raise ValueError("expected a regular activity snapshot")
        fd = os.open(_NAME, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
        with os.fdopen(fd, "rb") as source:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
                raise ValueError("expected a regular activity snapshot")
            return _decode(source.read(_SIZE + 1))
    finally:
        os.close(folder)


def _replace(folder, data):
    name = ".activity-" + secrets.token_hex(12)
    fd = os.open(name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=folder)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(data)
            out.flush()
            os.fchmod(fd, 0o640)
        os.replace(name, _NAME, src_dir_fd=folder, dst_dir_fd=folder)
    except OSError:
        os.unlink(name, dir_fd=folder)
        raise


class Counters:
    """A single process lifetime, with at most sixty UTC minute buckets."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.started = self.last = now()
        self.minutes: dict[int, list[int]] = {}

    def _advance(self):
        current = now()
        if current < self.last:
            self.started = current
            self.minutes.clear()
        self.last = current
        minute = current // 60
        while self.minutes and next(iter(self.minutes)) <= minute - _MINUTES:
            del self.minutes[next(iter(self.minutes))]
        return minute

    def add(self, status: int, sent: int):
        with self.lock:
            row = self.minutes.setdefault(self._advance(), [0] * 6)
            row[status // 100 - 1] += 1
            row[-1] += sent

    def publish(self, directory, recorder):
        with self.lock:
            minute = self._advance()
            header = _HEADER.pack(
                _MAGIC, self.started, self.last, int(not recorder.failed)
            )
            rows = b"".join(
                _ROW.pack(*self.minutes.get(i, (0,) * 6))
                for i in range(minute - _MINUTES + 1, minute + 1)
            )
        try:
            folder = _directory(directory)
            try:
                _replace(folder, header + rows)
            finally:
                os.close(folder)
        except (OSError, ValueError):
            print("Activity publication unavailable", file=sys.stderr)


def validate(config):
    """Reject shared storage before the simulator creates any private state."""
    if not config.get("activity_dir"):
        return
    path = Path(config["activity_dir"])
    state = config["state"].resolve()
    if "operator_pub" in config and config["operator_pub"].resolve().is_relative_to(
        path
    ):
        raise ValueError("isolate activity from operator keys")
    if path.is_relative_to(state) or state.is_relative_to(path):
        raise ValueError("isolate activity from simulator state")
    folder = _directory(path)
    try:
        if any(
            not re.fullmatch(r"\.activity-[0-9a-f]{24}", name)
            for name in set(os.listdir(folder)) - {_NAME}
        ):
            raise ValueError("use a dedicated activity directory")
    finally:
        os.close(folder)


@contextlib.contextmanager
def monitor(config, recorder):
    """Heartbeat even when idle. Never put snapshot I/O on request threads."""
    if not config.get("activity_dir"):
        yield None
        return
    path = Path(config["activity_dir"])
    validate(config)
    counters = Counters()
    stop = threading.Event()

    def run():
        while not stop.is_set():
            counters.publish(path, recorder)
            stop.wait(INTERVAL)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    try:
        yield counters
    finally:
        stop.set()
        thread.join()
        counters.publish(path, recorder)
