"""Provision and check the private operator runtime without opening a network socket."""

import argparse
import datetime as dt
import hashlib
import ipaddress
import os
import secrets
import sqlite3
import ssl
import stat
from dataclasses import dataclass, field
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from .storage import MIGRATIONS, Store

HOST = "127.0.0.1"


@dataclass(frozen=True)
class Runtime:
    store: Store
    tls: ssl.SSLContext
    secret: bytes = field(repr=False)


def _location(home: Path):
    if not home.is_absolute() or home.resolve() != home or ".." in home.parts:
        raise ValueError("use an absolute management directory without links")
    parent = home.parent.stat()
    if parent.st_uid != os.getuid() or parent.st_mode & 0o022:
        raise ValueError("unsafe management parent directory")

    for path in (home, *home.parents):
        if _simulator(path) or (path != home and (path / "operator.sqlite3").exists()):
            raise ValueError("use a separate service directory")


def _simulator(path):
    markers = (
        "loopwell.json",
        "server-key.pem",
        "server-pub.pem",
        "activity.bin",
        "records.jsonl",
    )
    return any((path / name).exists() for name in markers) or any(
        path.glob("world-*.sqlite3")
    )


def _private(path, *, directory=False):
    info = path.lstat()
    kind = (
        stat.S_ISDIR(info.st_mode)
        if directory
        else stat.S_ISREG(info.st_mode) and info.st_nlink == 1
    )
    if (
        not kind
        or info.st_uid != os.getuid()
        or stat.S_IMODE(info.st_mode) != (0o700 if directory else 0o600)
    ):
        raise ValueError("insecure management file type, ownership or permissions")


def _write(path, data):
    with os.fdopen(
        os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
    ) as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def _certificate(folder):
    key = ec.generate_private_key(ec.SECP256R1())
    now = dt.datetime.now(dt.timezone.utc)
    name = x509.Name(
        [x509.NameAttribute(x509.NameOID.COMMON_NAME, "Loopwell local console")]
    )
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .serial_number(x509.random_serial_number())
        .public_key(key.public_key())
        .not_valid_before(now - dt.timedelta(minutes=1))
        .not_valid_after(now + dt.timedelta(days=90))
        .add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(HOST))]),
            False,
        )
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), True)
        .add_extension(
            x509.ExtendedKeyUsage([x509.ExtendedKeyUsageOID.SERVER_AUTH]), False
        )
        .sign(key, hashes.SHA256())
    )
    _write(
        folder / "tls-key.pem",
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ),
    )
    _write(folder / "local.pem", cert.public_bytes(serialization.Encoding.PEM))


def initialise(home: Path):
    _location(home)
    home.mkdir(mode=0o700)
    folder = home / "secrets"
    folder.mkdir(mode=0o700)
    secret = secrets.token_bytes(32)
    _write(folder / "seed.key", secret)
    _certificate(folder)
    Store(home / "operator.sqlite3", secret).initialise()


def verify_tls(context, certificate, host):
    """Exercise certificate trust, validity and IP matching entirely in memory."""
    client = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    client.load_verify_locations(cafile=str(certificate))
    to_server, to_client = ssl.MemoryBIO(), ssl.MemoryBIO()
    peers = [
        client.wrap_bio(to_client, to_server, server_hostname=host),
        context.wrap_bio(to_server, to_client, server_side=True),
    ]
    for _ in range(8):
        for peer in peers.copy():
            try:
                peer.do_handshake()
                peers.remove(peer)
            except ssl.SSLWantReadError:
                pass
        if not peers:
            return
    raise ValueError("local TLS handshake incomplete")


def _tls(folder):
    cert = folder / "local.pem"
    key = folder / "tls-key.pem"
    _private(cert)
    _private(key)
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.minimum_version = ssl.TLSVersion.TLSv1_3
    tls.load_cert_chain(cert, key, password=b"")
    verify_tls(tls, cert, HOST)
    return tls


def prepare(home: Path) -> Runtime:
    _location(home)
    _private(home, directory=True)
    folder = home / "secrets"
    _private(folder, directory=True)
    seed = folder / "seed.key"
    _private(seed)
    with seed.open("rb") as source:
        secret = source.read(33)
    if len(secret) != 32 or len(set(secret)) == 1:
        raise ValueError("invalid management secret")
    tls = _tls(folder)
    path = home / "operator.sqlite3"
    _private(path)
    for sidecar in home.glob("operator.sqlite3-*"):
        _private(sidecar)
    store = Store(path, secret)
    store.migrate(len(MIGRATIONS))
    return Runtime(store, tls, secret)


def reconcile(home: Path, current_digest: str) -> Runtime:
    """Use only a stopped, private copy matching independently trusted current evidence."""
    _location(home)
    _private(home, directory=True)
    path = home / "operator.sqlite3"
    _private(path)
    if any(home.glob("operator.sqlite3-*")):
        raise ValueError("expected a complete cold backup")
    with path.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != current_digest:
            raise ValueError("current access evidence required")
    ready = prepare(home)
    ready.store.invalidate_restored_access()
    return ready


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("action", choices=("init", "launch", "reconcile"))
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--host", choices=(HOST,), default=HOST)
    parser.add_argument("--current-sha256", metavar="SHA256")
    args = parser.parse_args(argv)
    if (args.action == "reconcile") != (args.current_sha256 is not None):
        parser.error("supply --current-sha256 only and always for reconcile")
    try:
        if args.action == "init":
            initialise(args.directory)
        ready = (
            reconcile(args.directory, args.current_sha256)
            if args.action == "reconcile"
            else prepare(args.directory)
        )
        if args.action == "launch":
            ready.store.record("startup")
        cert = x509.load_pem_x509_certificate(
            (args.directory / "secrets/local.pem").read_bytes()
        )
        print(f"Management checks passed for {HOST} (offline). No listener started.")
        print("TLS certificate SHA256", cert.fingerprint(hashes.SHA256()).hex())
    except (OSError, ValueError, RuntimeError, sqlite3.Error):
        parser.error(
            "check the management path, permissions, secrets, certificate and database"
        )


if __name__ == "__main__":
    main()
