"""One exported definition must reproduce the same isolated business."""

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from artexpit import business, generate
from artexpit.storage import Store
from artexpit.world import World

CHOICES = dict(
    industry="wholesale", size="small", complexity="busy", seed="2430b13ed54a1278"
)


class Businesses(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.root / "business.json"
        self.definition = business.generate(CHOICES)

    def test_closed_input(self):
        valid = {"version": 1, **CHOICES}
        self.assertEqual(self.definition, business.validate(valid))
        for bad in (
            None,
            [],
            {},
            CHOICES,
            dict(valid, version=True),
            dict(valid, version=2),
            dict(valid, seed="abc"),
            dict(valid, industry=[]),
            dict(valid, complexity=0),
            dict(valid, size="../../example"),
            dict(valid, company="<script>"),
        ):
            with self.subTest(data=bad), self.assertRaises(ValueError):
                business.validate(bad)
        for bad in (
            {"version": 1},
            {"size": None},
            {"seed": True},
            {"domain": "example.org"},
            [],
        ):
            with self.assertRaises(ValueError):
                business.generate(bad)

    def test_load(self):
        raw = json.dumps({"version": 1, **CHOICES})
        for data in (
            raw.replace("{", '{"version":1,'),
            raw + " " * 16384,
            "[" * 1500,
            "{",
            "null",
        ):
            self.path.write_text(data)
            with self.assertRaises(ValueError):
                business.load(self.path)
        self.path.write_text(raw)
        link = self.root / "symlink"
        link.symlink_to(self.path)
        for path in (link, self.root, self.root / "missing"):
            with self.assertRaises(ValueError):
                business.load(path)
        self.assertEqual(business.load(self.path), self.definition)

    def test_generation_and_links(self):
        identities = set()
        for industry in business.INDUSTRIES:
            definition = business.generate(dict(CHOICES, industry=industry))
            model = World.from_definition(definition)
            view = generate.preview(definition)
            self.assertEqual(
                view["definition"], dict(CHOICES, industry=industry, version=1)
            )
            self.assertEqual(view["identity"], model.identity)
            self.assertEqual(view["counts"]["users"], 12)
            self.assertEqual(view["counts"]["orders"], 72)
            self.assertEqual(view["employees"], model.rows("users", limit=3))
            self.assertEqual(view["order"], model.get("orders", "ORD-000001"))
            self.assertEqual(view["customer"]["id"], view["order"]["customer_id"])
            self.assertTrue(view["domain"].endswith(".internal"))
            self.assertIn(view["company"].split()[0], view["application"])
            identities.add(model.identity)
            for kind in model.resources:
                item = model.rows(kind, start=model.count(kind) - 1)[0]
                for attr, ref in model.references.items():
                    if attr in item:
                        self.assertIsNotNone(model.get(ref, item[attr]))
            self.assertIsNone(model.get("users", "13"))
            self.assertIsNone(model.get("orders", "ORD-000073"))
        self.assertEqual(len(identities), 3)

    def test_seed_selects_omitted_fields(self):
        options = {"seed": CHOICES["seed"]}
        with unittest.mock.patch("secrets.choice", side_effect=AssertionError):
            self.assertEqual(business.generate(options), business.generate(options))
        self.assertEqual(
            len(
                {
                    World.from_definition(
                        business.generate(dict(CHOICES, industry=k))
                    ).get("users", "1")["department"]
                    for k in business.INDUSTRIES
                }
            ),
            3,
        )

    def test_bound_view(self):
        from artexpit import server

        with unittest.mock.patch.object(server.persona, "BUSINESS", self.definition):
            cfg = server._config()
            self.assertEqual(cfg["simulation"], self.definition.scope)
            self.assertIn(
                self.definition.sector.navigation, server.content.render_landing(cfg)
            )
            self.assertEqual(
                server.content.model_for(cfg).identity, self.definition.identity
            )
        with self.assertRaises(ValueError):
            World("other", 12, business=self.definition)

    def test_scope_and_capacity(self):
        seen = set()
        for key, value in (
            ("size", "large"),
            ("complexity", "quiet"),
            ("seed", "0000000000000000"),
        ):
            d = business.generate(dict(CHOICES, **{key: value}))
            seen.add(d.scope)
            store = Store(self.root, d.scope, World.from_definition(d))
            self.assertIsNone(store.lookup("a" * 64))
            self.assertEqual(store.provision("a" * 64).role, "dispatcher")
        self.assertEqual(len(seen), 3)
        self.assertNotIn(self.definition.scope, seen)
        self.assertNotEqual(self.definition.scope, "default")

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, "-B", "-m", "artexpit.generate", *args],
            capture_output=True,
            timeout=10,
        )

    def test_export_and_replay(self):
        args = [part for k, v in CHOICES.items() for part in ("--" + k, v)]
        created = self.cli("create", self.path, *args)
        self.assertEqual(created.returncode, 0, created.stderr)
        self.assertEqual(self.path.stat().st_mode & 0o077, 0)
        before = self.path.read_bytes()
        self.assertNotEqual(self.cli("create", self.path).returncode, 0)
        self.assertEqual(self.path.read_bytes(), before)
        data = json.loads(self.cli("preview", self.path).stdout)
        self.assertEqual(data, generate.preview(self.definition))
        self.assertEqual(data, json.loads(self.cli("preview", self.path).stdout))
        self.path.unlink()
        self.assertNotEqual(self.cli("preview", self.path).returncode, 0)
        self.assertEqual(self.cli("create", self.path).returncode, 0)
        random = business.load(self.path)
        self.assertEqual(random, business.validate(json.loads(self.path.read_bytes())))

    def test_cli_in_process(self):
        with redirect_stdout(io.StringIO()) as stream:
            generate.main(["create", str(self.path), "--industry", "freight"])
            generate.main(["preview", str(self.path)])
        self.assertEqual(
            json.loads(stream.getvalue())["definition"]["industry"], "freight"
        )
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            generate.main(["create", str(self.path)])
        self.assertEqual(set(business.choices()), {"industry", "size", "complexity"})
        self.assertEqual(business.generate(CHOICES), self.definition)
        self.assertNotEqual(business.generate({}).seed, business.generate({}).seed)

    def test_simulator_contract(self):
        self.path.write_text(json.dumps({"version": 1, **CHOICES}))
        env = dict(
            os.environ,
            ARTEXPIT_BUSINESS=str(self.path),
            ARTEXPIT_COMPANY="Ignored",
            FAKE_USERS="ignored",
            SIMULATION_ID="default",
            ARTEXPIT_STATE=str(self.root),
        )
        code = """from artexpit import server, content, persona, assets
import json
cfg=server._config()
world=content.model_for(cfg)
store=server.Store(cfg["state"],cfg["simulation"],world)
dispatcher=store.provision("a"*64)
auditor=store.provision("b"*64)
assert dispatcher.role=="dispatcher" and auditor.role=="auditor"
assert store.lookup("a"*64)==dispatcher
key=store.export(dispatcher,2)
assert store.snapshot(auditor.id,key) is None
snapshot=store.snapshot(dispatcher.id,key)
print(json.dumps([cfg["simulation"],cfg["fake_users"],persona.COMPANY,content.manifest(snapshot),content.api_object("orders","ORD-000001",cfg),content.render_landing(cfg),content.render_dashboard(cfg),assets.render_logo_svg(),content.render_env(cfg),assets.render_openapi(cfg)]))
"""

        def start():
            return json.loads(
                subprocess.check_output(
                    [sys.executable, "-B", "-c", code], env=env, timeout=10
                )
            )

        result = start()
        self.assertEqual(result, start())
        preview = generate.preview(self.definition)
        self.assertEqual(result[:3], [self.definition.scope, 12, preview["company"]])
        self.assertEqual(result[3]["world"], preview["identity"])
        self.assertEqual(result[3]["counts"], preview["counts"])
        self.assertEqual(result[4], preview["order"])
        self.assertIn(preview["application"], result[5])
        self.assertIn(preview["navigation"], result[6])
        self.assertIn(preview["colour"], result[7])
        self.assertNotIn("osprey", str(result).lower())
        self.assertIn(preview["domain"], result[8])
        self.assertFalse((self.root / "world-default.sqlite3").exists())
