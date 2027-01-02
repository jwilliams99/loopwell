"""Only the fixed, aggregate snapshot crosses into management."""

import io
import os
import tempfile
import threading
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from artexpit import activity, server


class Activity(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.shared = self.root / "activity"
        self.shared.mkdir()
        self.file = self.shared / "activity.bin"
        self.source = SimpleNamespace(failed=False)
        self.clock = self.enterContext(
            patch.object(activity, "now", return_value=100000)
        )
        self.counters = activity.Counters()

    def read(self):
        return activity.read(self.shared)

    def test_reject_untrusted_input(self):
        with self.assertRaises(FileNotFoundError):
            self.read()
        self.counters.publish(self.shared, self.source)
        good = self.file.read_bytes()
        for bad in (
            good[:-1],
            good + b"x",
            b"BAD!" + good[4:],
            good[:20] + b"\x02" + good[21:],
            bytes([255]) * len(good),
            good[:-1] + b"\x05",
            good[:30] + b"\xff" * 8 + good[38:],
        ):
            self.file.write_bytes(bad)
            with self.assertRaises(ValueError):
                self.read()
        self.file.write_bytes(good)
        self.assertEqual(len(good), 2901)
        real = self.file.rename(self.root / "other")
        self.file.symlink_to(real)
        with self.assertRaises(OSError):
            self.read()
        self.file.unlink()
        os.link(real, self.file)
        with self.assertRaises(ValueError):
            self.read()
        self.file.unlink()
        os.mkfifo(self.file)
        with self.assertRaises(ValueError):
            self.read()
        link = self.root / "alias"
        link.symlink_to(self.shared)
        with self.assertRaises((ValueError, OSError)):
            activity.read(link)

    def test_window_and_restart(self):
        for code in (100, 204, 302, 404, 503):
            self.counters.add(code, 30)
        self.counters.publish(self.shared, self.source)
        first = self.read()
        self.assertEqual(first.rows, ((1, 1, 1, 1, 1, 150),))
        self.assertFalse(first.stale)
        self.assertTrue(first.recording)
        self.clock.return_value += 30
        self.assertFalse(self.read().stale)
        self.clock.return_value += 1
        self.assertTrue(self.read().stale)
        self.clock.return_value += 3509
        self.counters.publish(self.shared, self.source)
        self.assertEqual(len(self.read().rows), 60)
        self.assertEqual(self.read().rows[0], first.rows[0])
        self.clock.return_value += 60
        self.counters.add(201, 42)
        self.counters.publish(self.shared, self.source)
        self.assertEqual(self.read().rows, ((0,) * 6,) * 59 + ((0, 1, 0, 0, 0, 42),))
        self.clock.return_value += 120
        activity.Counters().publish(self.shared, self.source)
        restarted = self.read()
        self.assertGreater(restarted.started, first.started)
        self.assertEqual(restarted.rows, ((0,) * 6,))

    def test_future_clock_and_rollback(self):
        self.counters.add(200, 12)
        self.counters.publish(self.shared, self.source)
        self.clock.return_value -= 120
        with self.assertRaises(ValueError):
            self.read()
        self.counters.publish(self.shared, self.source)
        self.assertEqual(self.read().rows, ((0,) * 6,))

    def test_failed_publication_preserves_previous_snapshot(self):
        self.counters.publish(self.shared, self.source)
        old = self.file.read_bytes()
        self.counters.add(503, 100)
        self.source.failed = True
        with patch("os.replace", side_effect=OSError("full")), redirect_stderr(
            io.StringIO()
        ) as err:
            self.counters.publish(self.shared, self.source)
        self.assertIn("unavailable", err.getvalue())
        self.assertEqual(list(self.shared.iterdir()), [self.file])
        self.assertEqual(self.file.read_bytes(), old)
        self.counters.publish(self.shared, self.source)
        self.assertFalse(self.read().recording)
        self.assertEqual(self.read().rows[-1], (0, 0, 0, 0, 1, 100))

    def test_opt_in_and_idle_heartbeat(self):
        with patch.dict(os.environ, {}, clear=True):
            config = server._config()
        config["state"] = self.root / "state"
        with activity.monitor(config, self.source) as disabled:
            self.assertIsNone(disabled)
        self.assertFalse(self.file.exists())
        with patch.dict(os.environ, {"ARTEXPIT_ACTIVITY_DIR": str(self.shared)}):
            config = server._config()
        signal = threading.Event()
        original = os.replace

        def replaced(*args, **kwargs):
            original(*args, **kwargs)
            signal.set()

        with patch.object(activity, "INTERVAL", 0.02), patch("os.replace", replaced):
            with activity.monitor(config, self.source) as enabled:
                self.assertIsNotNone(enabled)
                self.assertTrue(signal.wait(2))
                self.clock.return_value += 2
                signal.clear()
                self.assertTrue(signal.wait(2))
            self.assertEqual(self.read().updated, self.clock.return_value)
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o640)

    def test_restart_after_interrupted_replacement(self):
        partial = self.shared / (".activity-" + "0" * 24)
        partial.write_bytes(b"interrupted")
        with activity.monitor(
            dict(activity_dir=self.shared, state=self.root / "state"), self.source
        ):
            pass
        self.assertTrue(self.read().recording)
        self.assertEqual(partial.read_bytes(), b"interrupted")

    def test_refuse_overlap_before_creating_private_state(self):
        state = self.shared / "private"
        cfg = dict(server._config(), activity_dir=str(self.shared), state=state)
        with patch.object(server, "_config", return_value=cfg), self.assertRaisesRegex(
            ValueError, "isolate"
        ):
            server.serve()
        self.assertFalse(state.exists())

    def test_refuse_key_in_feed(self):
        self.file.write_bytes(b"placeholder")
        cfg = dict(
            server._config(),
            activity_dir=str(self.shared),
            state=self.root / "private",
            operator_pub=self.file,
        )
        with patch.object(server, "_config", return_value=cfg), self.assertRaisesRegex(
            ValueError, "isolate"
        ):
            server.serve()
        self.assertFalse(cfg["state"].exists())
        self.assertEqual(self.file.read_bytes(), b"placeholder")

    def test_bind_failure_preserves_existing_snapshot(self):
        self.counters.add(200, 50)
        self.counters.publish(self.shared, self.source)
        original = self.file.read_bytes()
        cfg = dict(
            server._config(), activity_dir=str(self.shared), state=self.root / "private"
        )
        with (
            patch.object(server, "_config", return_value=cfg),
            patch.object(server.stats, "open_recorder", return_value=self.source),
            patch.object(server, "Store"),
            patch.object(server, "_Server", side_effect=OSError("in use")),
            patch.multiple(
                server.TarpitHandler, recorder=None, cfg=None, sessions=None
            ),
            self.assertRaisesRegex(OSError, "in use"),
        ):
            server.serve()
        self.assertEqual(self.file.read_bytes(), original)

    def test_isolated_directory(self):
        config = {"state": self.root / "state", "activity_dir": str(self.shared)}
        alias = self.root / "alias"
        alias.symlink_to(self.shared)
        for path in (
            self.root,
            alias,
            self.root / "state",
            self.root / "state" / "feed",
            Path("."),
        ):
            with self.subTest(path=path), self.assertRaises(ValueError):
                with activity.monitor(
                    dict(config, activity_dir=str(path)), self.source
                ):
                    self.fail()
        (self.shared / "operator.pem").touch()
        with self.assertRaises(ValueError):
            with activity.monitor(config, self.source):
                self.fail()
