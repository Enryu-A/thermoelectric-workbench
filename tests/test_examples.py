"""Exercise the documented commands without third-party libraries or a network."""
import base64
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def payload(path):
    body = path.read_text(encoding="utf-8")
    script = body.split("<script>", 1)[1].split("</script>", 1)[0]
    actual = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    if "script-src 'sha256-" + actual + "'" not in body:
        raise AssertionError("offline script hash mismatch")
    return json.loads(body.split('id="data">', 1)[1].split("</script>", 1)[0])


class Examples(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def cli(self, tool, *args, success=True):
        r = subprocess.run([sys.executable, "-B", "-I", "-S", "-X", "utf8", "tools/"+tool+".py", *args],
                           encoding="utf-8", capture_output=True, cwd=ROOT, timeout=30)
        self.assertEqual(r.returncode == 0, success, r.stderr)
        return r.stdout

    def test_documented_examples(self):
        file = self.root / "snapshot.html"
        self.cli("research", "--standalone", "--data", "examples", "--out", file)
        db = payload(file)
        self.assertFalse(db["tasks"] or db["issues"] or db["release"])
        self.assertEqual({t["name"] for t in db["tables"]}, {"transport.csv", "convergence.csv"})
        self.assertEqual(len(db["modes"]), 1)
        self.assertEqual(len(db["charts"]), 1)
        before = file.read_bytes()
        self.cli("research", "--standalone", "--out", file, success=False)
        self.assertEqual(file.read_bytes(), before)

    def test_explicit_scope_and_new_outputs(self):
        file = self.root / "out.html"
        self.cli("research", "--out", file, success=False)
        self.cli("research", "--root", "examples", "--standalone", "--out", file, success=False)
        self.cli("research", "--standalone", "--data", self.root, "--out", file, success=False)
        self.assertFalse(file.exists())
        self.cli("research", "--standalone", "--out", file)
        db = payload(file)
        self.assertFalse(db["roots"] or db["files"] or db["issues"] or db.get("publicDemo"))

    def test_demo_has_only_the_fixture_and_rebuilds_exactly(self):
        file = self.root / "demo.html"
        self.cli("build_demo", file)
        self.assertEqual(file.read_bytes(), (ROOT / "docs/index.html").read_bytes())
        db = payload(file)
        self.assertTrue(db["publicDemo"])
        self.assertEqual([f["path"] for f in db["files"]], ["demo.dyn1.xml"])
        self.assertFalse(db["files"][0]["open"])
        self.assertEqual(len(db["modes"][0]["points"][0]["modes"]), 6)
        for key in ["roots", "tasks", "created", "snapshot", "problems", "release", "issues", "scans", "tables"]:
            self.assertFalse(db[key])
        self.cli("build_demo", file, success=False)

    def test_section_navigation_and_script_index(self):
        self.assertIn("7.2", self.cli("guide", "pipeline", "7.2"))
        self.assertIn("FORCE_SETS", self.cli("guide", "errors", "--find", "FORCE_SETS"))
        folder = ROOT / ".dsh/skills/thermoelectric/scripts"
        for script in folder.glob("*.py"):
            self.assertIn(script.name, self.cli("guide", "scripts", script.name))
        self.cli("guide", "pipeline", "99.4", success=False)
        for guide in (ROOT / ".dsh/skills").glob("*/SKILL.md"):
            front = guide.read_text(encoding="utf-8").split("---", 2)[1]
            self.assertRegex(front, rf"(?m)^name: {re.escape(guide.parent.name)}$")
            self.assertRegex(front, r"(?m)^description: .+")


if __name__ == "__main__":
    unittest.main()
