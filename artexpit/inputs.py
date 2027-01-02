"""Bounded local inputs for setup and business definitions."""

import os
import stat
from pathlib import Path

_LIMIT = 16384


def unique_fields(items):
    if len(items) != len(dict(items)):
        raise ValueError("duplicate field")
    return dict(items)


def read_file(path: Path) -> bytes:
    with os.fdopen(
        os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb"
    ) as source:
        if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
            raise ValueError("expected a regular file")
        data = source.read(_LIMIT + 1)
        if len(data) > _LIMIT:
            raise ValueError("input too large")
        return data
