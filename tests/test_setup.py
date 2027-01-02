"""Host-only installation contract. No real keys, state or Docker daemon."""

import contextlib
import hashlib
import io
import json
import os
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from artexpit import crypto, server, stats
from management import setup


class Setup(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.private, cls.public = crypto.generate_pem_pair()
        cls.digest = hashlib.sha256(
            crypto._pem_body(cls.public, "PUBLIC KEY")
        ).hexdigest()

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve()
        self.key = self.root / "key"
        self.key.write_text(self.public)
        self.dest = self.root / "instance"
        self.config = self.root / "choice"
        with socket.socket() as a, socket.socket() as b:
            for sock in (a, b):
                sock.bind(("127.0.0.1", 0))
            self.ports = [a.getsockname()[1], b.getsockname()[1]]
        self.settings = dict(
            version=1, simulator_port=self.ports[0], console_port=self.ports[1]
        )
        self.config.write_text(json.dumps(self.settings))

    def invoke(self, *args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            try:
                setup.main(
                    [
                        "--directory",
                        str(self.dest),
                        "--public-key",
                        str(self.key),
                        "--config",
                        str(self.config),
                        *args,
                    ]
                )
            finally:
                self.message = output.getvalue()
        return self.message

    def rejected(self, reason):
        with self.assertRaises(SystemExit):
            self.invoke("--apply", self.digest)
        self.assertIn(reason, self.message)
        self.assertNotIn("Traceback", self.message)

    def test_reject_invalid_configuration(self):
        for raw in [
            "[]",
            "{}",
            "{",
            '{"version":1,"version":1}',
            '{"version":true}',
            '{"version":2}',
            '{"version":1,"console_port":18010}',
            '{"version":1,"simulator_port":80}',
            '{"version":1,"console_port":65536}',
            '{"version":1,"console_port":1.2}',
            '{"version":1,"host":"0.0.0.0"}',
            '{"version":1,"password":"sensitive"}',
            "x" * 17000,
            "[" * 1500,
        ]:
            with self.subTest(raw=raw[:60]):
                self.config.write_text(raw)
                self.rejected("configuration")
                self.assertNotIn("sensitive", self.message)
                self.assertFalse(self.dest.exists())

    def test_public_only(self):
        for key in (
            self.private,
            self.public + self.private,
            "bogus",
            crypto.generate_pem_pair(2048)[1],
        ):
            self.key.write_text(key)
            self.rejected("public key")
            self.assertNotIn("PRIVATE", self.message)
            self.assertFalse(self.dest.exists())

    def test_unsafe_inputs(self):
        self.key.unlink()
        self.key.symlink_to(self.config)
        self.rejected("public key")
        self.key.unlink()
        os.mkfifo(self.key)
        self.rejected("public key")

    def test_unsafe_outputs(self):
        for name in (
            "bad$expand",
            "line\nbreak",
            "path:extra",
            "../escape",
            "via link",
        ):
            self.dest = self.root / name
            self.rejected("directory")
        self.dest = self.root / "alias"
        self.dest.symlink_to(self.root)
        self.rejected("directory")
        self.dest = self.dest / "child"
        self.rejected("directory")
        self.dest = self.root / "shared"
        self.dest.mkdir()
        self.dest.chmod(0o777)
        self.rejected("directory")

    def test_collision_or_changed_fingerprint(self):
        with socket.socket() as used:
            used.bind(("127.0.0.1", self.ports[1]))
            self.rejected("port")
        with self.assertRaises(SystemExit):
            self.invoke("--apply", "wrong")
        self.assertIn("fingerprint", self.message)
        self.assertFalse(self.dest.exists())

    def test_interrupted_write(self):
        self.dest.mkdir(mode=0o700)
        with patch("os.fsync", side_effect=[None, OSError("disk full")]):
            self.rejected("write")
        self.assertEqual(list(self.dest.iterdir()), [])
        self.invoke("--apply", self.digest)
        self.assertTrue((self.dest / "loopwell.json").exists())

    def test_preview_and_apply(self):
        preview = self.invoke()
        self.assertIn(self.digest, preview)
        self.assertIn(f"http://127.0.0.1:{self.ports[0]}", preview)
        self.assertIn(f"https://127.0.0.1:{self.ports[1]}", preview)
        self.assertFalse(self.dest.exists())
        self.invoke("--apply", self.digest)
        self.assertEqual(self.dest.stat().st_mode & 0o777, 0o700)
        files = {p.name: p.read_text() for p in self.dest.iterdir()}
        self.assertEqual(json.loads(files["loopwell.json"]), self.settings)
        self.assertEqual(files["operator-pub.pem"], self.public)
        self.assertEqual((self.dest / "operator-pub.pem").stat().st_mode & 0o777, 0o644)
        self.assertEqual(len(files), 4)
        self.rejected("directory")
        self.assertEqual(files, {p.name: p.read_text() for p in self.dest.iterdir()})
        env = dict(line.split("=", 1) for line in files["standalone.env"].splitlines())
        with patch.dict(os.environ, env, clear=True):
            cfg = server._config()
        self.assertEqual((cfg["host"], cfg["port"]), ("127.0.0.1", self.ports[0]))
        self.assertEqual(cfg["state"], self.dest / "state")
        self.assertEqual(
            stats.load_public_key(cfg["operator_pub"]), stats.load_public_key(self.key)
        )
        compose = dict(line.split("=", 1) for line in files["compose.env"].splitlines())
        self.assertRegex(
            compose.pop("COMPOSE_PROJECT_NAME"), r"^loopwell-[a-f0-9]{16}$"
        )
        self.assertEqual(
            compose,
            {
                "ARTEXPIT_BIND": "127.0.0.1",
                "ARTEXPIT_PORT": str(self.ports[0]),
                "OPERATOR_PUBKEY": str(cfg["operator_pub"]),
            },
        )
        template = Path("docker-compose.yml").read_text()
        for name in compose:
            self.assertIn("$" + "{" + name + ":-", template)

    def test_defaults(self):
        self.assertEqual(
            setup.validate({"version": 1}),
            dict(version=1, simulator_port=18010, console_port=18011),
        )
