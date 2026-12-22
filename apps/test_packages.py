import json
from pathlib import Path
import tempfile
import shutil
import unittest
from forge.apps import inspect, manage, pack


class Packages(unittest.TestCase):
    def test_pilot_packages(self):
        root = Path(__file__).parent
        approved = set((root / "pilot-digests.txt").read_text().split())
        found = set()
        for path in (root / "packages").glob("*.dfapp"):
            self.assertEqual(pack(root / "examples" / path.stem), path.read_bytes())
            found.add(inspect(path.read_bytes())["digest"])
        self.assertEqual(found, approved)

    def test_lifecycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "src"
            shutil.copytree(Path(__file__).parent / "examples/calculator", src)
            store = root / "store"
            path = root / "test.dfapp"
            def run(action, key="org.example.calculator"):
                return manage(store, action, key, path)
            data = pack(src)
            self.assertEqual(pack(src), data)
            path.write_bytes(data)
            digest = run("inspect")["digest"]
            self.assertRaises(ValueError, run, "install", "bad")
            run("install", digest)
            self.assertEqual(run("open")["digest"], digest)
            self.assertRaises(ValueError, run, "install", digest)
            run("disable")
            self.assertRaises(ValueError, run, "open")
            run("enable")
            manifest = src / "manifest.json"
            m = json.loads(manifest.read_text("utf8"))
            m.update(version="2.0.0", permissions=["ai.generate"])
            manifest.write_text(json.dumps(m))
            path.write_bytes(pack(src))
            run("install", run("inspect")["digest"])
            self.assertEqual(run("open")["manifest"]["permissions"], ["ai.generate"])
            run("rollback")
            self.assertEqual(run("open")["digest"], digest)
            (store / (digest + ".dfapp")).write_bytes(path.read_bytes())
            self.assertRaises(ValueError, run, "open")
            self.assertEqual(run("remove"), [])
            self.assertFalse(list(store.glob("*.dfapp")))
            m["permissions"] = ["shell"]
            manifest.write_text(json.dumps(m))
            self.assertRaises(ValueError, pack, src)
            self.assertRaises(ValueError, inspect, data.replace(b"app.js", b"../a.x"))


if __name__ == "__main__":
    unittest.main()
