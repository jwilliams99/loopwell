import json
import unittest
from pathlib import Path

import test_accounts

from artexpit import server


class Snapshots(unittest.TestCase):
    setUp = test_accounts.Accounts.setUp

    def create(self):
        status, body = self.a.send(
            "/api/v1/export", {}, **{"X-CSRF-Token": self.a.csrf}
        )
        self.assertEqual(status, 201)
        return json.loads(body)

    def test_snapshot_isolation_and_reset(self):
        self.a.login()
        self.b.login()
        first = self.create()
        self.assertEqual(first["revision"], 0)
        self.assertEqual(first["state"], "completed")
        self.assertEqual(self.b.send(first["status_url"])[0], 404)
        self.assertEqual(
            self.a.send(
                "/admin/shipments/SHP-000001",
                dict(event="dispatch", revision=0, csrf=self.a.csrf),
            )[0],
            302,
        )
        second = self.create()
        self.assertEqual(second["revision"], 1)
        self.cfg["store"] = server.Store(
            self.root, "local", server.content.model_for(self.cfg)
        )
        self.a.sessions = server.Sessions(900, 50)
        self.a.login()
        for job, state in ((first, "staged"), (second, "in_transit")):
            data = json.loads(self.a.send(job["data_url"])[1])
            self.assertEqual(data["items"][0]["state"], state)
            self.assertEqual(data["revision"], job["revision"])
            self.assertEqual(json.loads(self.a.send(job["status_url"])[1]), job)
            self.assertIn(job["id"].encode(), self.a.send("/admin/exports")[1])
            code, tail = self.a.send(job["archive_url"], Range="bytes=-5120")
            self.assertEqual((code, len(tail)), (206, 5120))
            self.assertIn(state.encode(), tail)
            self.assertEqual(
                json.loads(tail[:4096].rstrip(b"\x00").splitlines()[-1]),
                job["manifest"],
            )
        other = server.Store(self.root, "other", server.content.model_for(self.cfg))
        other.provision("a" * 64)
        sealed = Path(self.root) / "records.jsonl"
        sealed.write_bytes(b"sentinel")
        self.cfg["store"].reset()
        self.assertEqual(sealed.read_bytes(), b"sentinel")
        self.assertIsNotNone(other.lookup("a" * 64))
        self.assertEqual(self.cfg["store"].view(1)["revision"], 0)
        self.assertEqual(self.cfg["store"].exports(1), [])

    def test_offline_command_requires_exact_scope(self):
        import os
        import subprocess
        import sys

        from artexpit import content

        current = server.Store(self.root, "west", content.model_for(self.cfg))
        current.provision("1" * 64)
        env = dict(
            PATH=os.environ["PATH"],
            ARTEXPIT_STATE=str(self.root),
            SIMULATION_ID="west",
            FAKE_USERS=str(self.cfg["fake_users"]),
        )

        def run(name):
            return subprocess.run(
                [sys.executable, "-B", "tools/reset.py", "--confirm", name],
                env=env,
                capture_output=True,
            )

        self.assertNotEqual(run("east").returncode, 0)
        self.assertIsNotNone(current.lookup("1" * 64))
        self.assertEqual(run("west").returncode, 0)
        self.assertIsNone(current.lookup("1" * 64))

    def test_snapshot_capacity(self):
        self.cfg["capacity"] = 1
        self.a.login()
        one = self.create()
        self.assertEqual(
            self.a.send("/api/v1/export", {}, **{"X-CSRF-Token": self.a.csrf})[0], 503
        )
        self.assertEqual(self.a.send(one["status_url"])[0], 200)
