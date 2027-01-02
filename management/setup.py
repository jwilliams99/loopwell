"""Preview a local installation. Supply --apply with the verified key fingerprint to write it."""

import argparse
import hashlib
import json
import os
import re
import secrets
import socket
import stat
from pathlib import Path

from cryptography.exceptions import UnsupportedAlgorithm

from artexpit import crypto

_LOOPBACK = "127.0.0.1"
_DEFAULTS = {"simulator_port": 18010, "console_port": 18011}
_LIMIT = 16384


def validate(settings: object) -> dict[str, int]:
    """Shared schema for untrusted setup input. Filesystem paths stay with the launcher."""
    if not isinstance(settings, dict) or settings.keys() - {"version", *_DEFAULTS}:
        raise ValueError("unexpected configuration fields")
    if type(settings.get("version")) is not int or settings["version"] != 1:
        raise ValueError("expected configuration version 1")
    result = {**_DEFAULTS, **settings}
    ports = [result[key] for key in _DEFAULTS]
    if any(type(port) is not int or not 1024 <= port <= 65535 for port in ports):
        raise ValueError("configuration ports must be integers from 1024 to 65535")
    if ports[0] == ports[1]:
        raise ValueError("configuration ports must differ")
    return result


def unique_fields(items):
    if len(items) != len(dict(items)):
        raise ValueError("duplicate field")
    return dict(items)


def _read(path: Path) -> bytes:
    with os.fdopen(
        os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb"
    ) as source:
        if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
            raise ValueError("expected a regular file")
        data = source.read(_LIMIT + 1)
        if len(data) > _LIMIT:
            raise ValueError("input too large")
        return data


def settings_from(path):
    if path is None:
        return validate({"version": 1})
    try:
        data = json.loads(_read(path).decode(), object_pairs_hook=unique_fields)
    except (OSError, ValueError, RecursionError) as exc:
        raise ValueError("cannot read configuration") from exc
    return validate(data)


def _public(path):
    try:
        der = crypto._pem_body(_read(path).decode(), "PUBLIC KEY")
        n, e = crypto.parse_public_spki(der)
        if n.bit_length() != 4096 or e != 65537:
            raise ValueError("unexpected key parameters")
        return crypto.public_key_pem(n, e), hashlib.sha256(der).hexdigest()
    except (OSError, ValueError, UnsupportedAlgorithm) as exc:
        raise ValueError("expected an RSA-4096 operator public key") from exc


def _private(info: os.stat_result) -> bool:
    return (
        stat.S_ISDIR(info.st_mode)
        and info.st_uid == os.getuid()
        and not (info.st_mode & 0o077)
    )


def _directory(path: Path) -> Path:
    dest = path.absolute()
    if not re.fullmatch(r"/[A-Za-z0-9_./-]+", str(dest)) or ".." in dest.parts:
        raise ValueError("unsafe installation directory")
    if dest.resolve() != dest:
        raise ValueError("directory links are not supported")
    parent = dest.parent.stat()
    if parent.st_uid != os.getuid() or parent.st_mode & 0o022:
        raise ValueError("choose an owned directory under a private parent")
    if dest.exists():
        info = dest.stat()
        if not _private(info) or any(dest.iterdir()):
            raise ValueError("choose an empty private directory")
    return dest


def _check_ports(settings):
    for name in _DEFAULTS:
        with socket.socket() as sock:
            try:
                sock.bind((_LOOPBACK, settings[name]))
            except OSError as exc:
                raise ValueError(f"{name} port unavailable") from exc


def _files(dest, public, settings):
    common = f"ARTEXPIT_PORT={settings['simulator_port']}\nOPERATOR_PUBKEY={dest}/operator-pub.pem\n"
    return {
        "operator-pub.pem": public,
        "standalone.env": common
        + f"ARTEXPIT_HOST={_LOOPBACK}\nARTEXPIT_STATE={dest}/state\n",
        "compose.env": common
        + f"ARTEXPIT_BIND={_LOOPBACK}\nCOMPOSE_PROJECT_NAME=loopwell-{secrets.token_hex(8)}\n",
        "loopwell.json": json.dumps(settings, indent=2, sort_keys=True) + "\n",
    }


def _install(dest: Path, files: dict[str, str]) -> None:
    dest.mkdir(mode=0o700, exist_ok=True)
    # Pin the directory while writing. The configuration is the final commit marker.
    fd = os.open(dest, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
    created: list[str] = []
    try:
        info = os.fstat(fd)
        if not _private(info) or os.listdir(fd):
            raise ValueError("installation directory changed")
        for name, content in files.items():
            handle = os.open(
                name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=fd
            )
            created.append(name)
            with os.fdopen(handle, "w") as out:
                out.write(content)
                out.flush()
                if name == "operator-pub.pem":
                    os.fchmod(handle, 0o644)
                os.fsync(handle)
    except OSError as exc:
        for name in reversed(created):
            os.unlink(name, dir_fd=fd)
        raise ValueError("could not write installation") from exc
    finally:
        os.close(fd)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--directory", required=True, type=Path)
    parser.add_argument("--public-key", required=True, type=Path)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--apply", metavar="SHA256")
    args = parser.parse_args(argv)
    try:
        settings = settings_from(args.config)
        public, digest = _public(args.public_key)
        dest = _directory(args.directory)
        _check_ports(settings)
        print(f"Directory   {dest}\nPublic key  SHA256 {digest}")
        print(f"Simulator   http://{_LOOPBACK}:{settings['simulator_port']}")
        print(
            f"Console     https://{_LOOPBACK}:{settings['console_port']} (planned)",
            flush=True,
        )
        if args.apply is None:
            print(
                "Preview only. Verify the fingerprint offline, then repeat with --apply SHA256."
            )
            return
        if args.apply != digest:
            raise ValueError("operator key fingerprint mismatch")
        _install(dest, _files(dest, public, settings))
        print("Configuration written. No services started.")
    except ValueError as exc:
        parser.error(str(exc))
    except (OSError, RuntimeError):
        parser.error("cannot access installation directory")


if __name__ == "__main__":
    main()
