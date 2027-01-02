"""Verify only disposable local preview artefacts."""

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from release import probe, verify


class Candidates(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.revision = "a" * 40
        for name in verify.FILES:
            (self.folder / name).write_bytes(name.encode())
        (self.folder / "commit").write_text(self.revision + "\n")
        manifest = verify.inventory(self.folder)
        self.key = Ed25519PrivateKey.generate()
        self.public = self.key.public_key()
        (self.folder / "SHA256SUMS").write_bytes(manifest)
        (self.folder / "SHA256SUMS.sig").write_bytes(self.key.sign(manifest))

    def test_cli_accepts_only_the_expected_public_key_type(self):
        from cryptography.hazmat.primitives.asymmetric import ed448

        path = self.folder / "public"
        for key in (self.public, ed448.Ed448PrivateKey.generate().public_key()):
            path.write_bytes(
                key.public_bytes(
                    serialization.Encoding.PEM,
                    serialization.PublicFormat.SubjectPublicKeyInfo,
                )
            )
            with (
                patch.object(
                    sys,
                    "argv",
                    ["verify.py", str(self.folder), str(path), self.revision],
                ),
                redirect_stdout(io.StringIO()) as output,
            ):
                if key is self.public:
                    verify.main()
                    self.assertIn("verified", output.getvalue())
                else:
                    with self.assertRaisesRegex(SystemExit, "Ed25519"):
                        verify.main()

    def test_probe_checks_limits_before_start_and_stops_service(self):
        state = self.folder / "state"
        state.mkdir()
        cgroup = self.folder / "cgroup"
        cgroup.mkdir()
        (cgroup / "cpu.max").write_text("200000 100000")
        limit = cgroup / "memory.max"
        proc = self.folder / "proc/42"
        proc.mkdir(parents=True)
        (proc / "status").write_text("Name: python\nVmRSS: 15000 kB\nVmHWM: 18000 kB\n")
        self.assertEqual(probe.memory(proc), {"VmRSS": 15000, "VmHWM": 18000})
        with (
            patch.object(probe, "STATE", state),
            patch.object(probe, "CGROUP", cgroup),
            patch.object(probe, "PROC", self.folder / "proc"),
            patch.object(probe, "NETWORK", self.folder / "net"),
            patch.object(probe.os, "getuid", return_value=65532),
            patch.dict(probe.os.environ, ARTEXPIT_PORT="18010"),
            patch.object(probe.subprocess, "Popen") as launch,
            patch.object(probe, "Visit") as visit,
            redirect_stdout(io.StringIO()),
        ):
            probe.NETWORK.mkdir()
            with self.assertRaisesRegex(SystemExit, "networking"):
                probe.main()
            (probe.NETWORK / "bonding_masters").touch()
            for interface in ("lo", "tunl0"):
                (probe.NETWORK / interface).mkdir()
                (probe.NETWORK / interface / "flags").write_text("0x1")
            with self.assertRaisesRegex(SystemExit, "networking"):
                probe.main()
            (probe.NETWORK / "tunl0" / "flags").write_text("0x80")
            limit.write_text("1024")
            with self.assertRaisesRegex(SystemExit, "two CPUs"):
                probe.main()
            launch.assert_not_called()
            limit.write_text(str(2 * 1024**3))
            service = launch.return_value.__enter__.return_value
            service.pid = 42
            service.stdout = io.StringIO("artexpit listening on 127.0.0.1:18010\n")
            service.returncode = 0
            probe.main()
            self.assertEqual(visit.return_value.request.call_count, 20)
            service.terminate.assert_called_once()
            service.wait.assert_called_once()
            with self.assertRaisesRegex(SystemExit, "empty"):
                probe.main()

    def test_operator_bundle_requires_its_own_signed_inventory(self):
        with self.assertRaises(ValueError):
            verify.check(self.folder, self.public, self.revision, console=True)
        for name in verify.CONSOLE[1:]:
            (self.folder / name).write_bytes(name.encode())
        manifest = verify.inventory(self.folder, console=True)
        (self.folder / "SHA256SUMS").write_bytes(manifest)
        (self.folder / "SHA256SUMS.sig").write_bytes(self.key.sign(manifest))
        verify.check(self.folder, self.public, self.revision, console=True)
        with self.assertRaises(ValueError):
            verify.check(self.folder, self.public, self.revision)
        for name in verify.CONSOLE[1:]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                (self.folder / name).write_bytes(b"changed")
                try:
                    verify.check(self.folder, self.public, self.revision, console=True)
                finally:
                    (self.folder / name).write_bytes(name.encode())

    def test_requires_trusted_key_and_revision(self):
        verify.check(self.folder, self.public, self.revision)
        with self.assertRaises(InvalidSignature):
            verify.check(
                self.folder, Ed25519PrivateKey.generate().public_key(), self.revision
            )
        with self.assertRaises(ValueError):
            verify.check(self.folder, self.public, "b" * 40)

    def test_reject_changes_to_either_archive_or_its_evidence(self):
        for name in ("SHA256SUMS", "SHA256SUMS.sig", *verify.FILES):
            with self.subTest(name=name):
                path = self.folder / name
                original = path.read_bytes()
                path.write_bytes(original + b"x")
                with self.assertRaises((ValueError, InvalidSignature)):
                    verify.check(self.folder, self.public, self.revision)
                path.write_bytes(original)

    def test_reject_missing_and_linked_input(self):
        image = self.folder / "arm64.tar"
        image.rename(self.folder / "other")
        with self.assertRaises(ValueError):
            verify.check(self.folder, self.public, self.revision)
        image.symlink_to("other")
        with self.assertRaises(ValueError):
            verify.check(self.folder, self.public, self.revision)
