"""Offline HTML, pinned scripts and non-destructive CLI."""

import base64
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from research_lab.site import build, write_html
from test_research_project import dataset, put


class SiteTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def command(self, *options, mode=False):
        return subprocess.run(
            [
                sys.executable,
                "-B",
                "-X",
                "utf8",
                *(["-m", "tools.research"] if mode else [str(ROOT / "tools/research.py")]),
                *map(str, options),
            ],
            encoding="utf8",
            cwd=ROOT if mode else self.root,
            capture_output=True,
            timeout=60,
        )

    def test_no_overwrite_and_no_output_inside_sources(self):
        folder = self.root / "中文 路径"
        dataset(folder)
        out = self.root / "view.html"
        a = self.command("--root", folder, "--out", out)
        self.assertEqual(a.returncode, 0, a.stderr)
        original = out.read_bytes()
        self.assertEqual(self.command("--standalone", "--out", out).returncode, 2)
        self.assertEqual(out.read_bytes(), original)
        for args in [["--root", folder], ["--standalone", "--data", folder]]:
            self.assertEqual(self.command(*args, "--out", folder / "inside.html").returncode, 2)
        self.assertFalse((folder / "inside.html").exists())
        self.assertEqual(self.command("--standalone", "--out", self.root / "view.js").returncode, 2)
        self.assertEqual(self.command("--standalone", "--root", folder).returncode, 2)

    def test_standalone_module_and_loader(self):
        d = self.root / "empty.html"
        result = self.command("--standalone", "--out", d, mode=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("startLab()", d.read_text(encoding="utf-8"))
        launcher = (ROOT / "打开科研工作台.cmd").read_text(encoding="ascii")
        self.assertIn('"%~dp0tools\\research.py" --open', launcher)

    def test_no_external_assets_and_payload_escaped(self):
        d = build()
        bad = "</script><script>document.body.replaceChildren()</script>&"
        d["issues"] = [{"path": bad, "reason": "(A&B)"}]
        dest = self.root / "安全.html"
        write_html(dest, d)
        html = dest.read_text(encoding="utf-8")
        payload = json.loads(
            re.search(r'<script type="application/json" id="data">(.*?)</script>', html, re.S)[1]
        )
        self.assertEqual(payload["issues"][0]["path"], bad)
        self.assertNotIn(bad, html)
        self.assertEqual(html.count("<script"), 2)
        self.assertIn("connect-src 'none'", html)
        self.assertNotRegex(html, r'<(script|link|img)\b[^>]+(?:src|href)="https?:')
        code = re.search(r"<script>(.*?)</script>", html, re.S)[1].encode()
        pin = base64.b64encode(sha256(code).digest()).decode()
        self.assertIn("script-src 'sha256-" + pin + "'", html)
        self.assertFalse(payload["release"])
        self.assertEqual(len(payload["build"]), 64)
        with self.assertRaises(FileExistsError):
            write_html(dest, d)

    def test_missing_root_and_bad_dataset_are_separate(self):
        with self.assertRaises(ValueError):
            build(self.root)
        put(self.root / "plots.json", "{bad}")
        data = build(data=self.root)
        self.assertFalse(data["charts"])
        self.assertEqual(len(data["issues"]), 1)

    def test_multi_root_file_indices(self):
        folder = self.root / "project"
        dataset(folder)
        tables = self.root / "data"
        put(tables / "tau.csv", "T_K,tau_e_fs,tau_h_fs\n300,1,2")
        d = build(folder, tables)
        i = d["tables"][0]["source"]
        self.assertGreaterEqual(i, d["roots"][1]["from"])
        self.assertEqual(d["files"][i]["path"], "tau.csv")
        self.assertTrue(d["roots"][0]["uri"].startswith("file:"))
