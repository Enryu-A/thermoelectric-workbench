"""Synthetic converged and confounded calculations. Includes the offline JS kernels."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from research_lab import convergence, parameters
from research_lab.sources import Catalog
from research_lab.transport import tables
from test_research_project import put


class AnalysisTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.key = "steps/01_cut/try-001"
        self.folder = self.root / self.key
        self.run = {"key": self.key, "state": "technical", "checks": [], "exit": 0}
        self.metrics = {
            "energy_Ry": -20,
            "gap_eV": 1.5,
            "forces_Ry_bohr": [0] * 6,
            "stress_kbar": [0] * 9,
            "Gamma_rel_VBM_eV": [0, 1.5],
        }
        self.card = {
            "positions": [["X", 0, 0, 0], ["X", 0, 0.5, 0.5]],
            "mesh": [4] * 3,
            "groups": {"system": {"ecutwfc": 60, "ecutrho": 480}},
        }

    def put_point(self, name, w=60, r=480):
        key = self.folder / "input" / name
        p = put(key / "params.json", {**self.card, "groups": {"system": {"ecutwfc": w, "ecutrho": r}}})
        f = put(
            key / "scf.in", f"&SYSTEM\n ecutwfc={w}, ecutrho={r}\n/\nK_POINTS automatic\n4 4 4 0 0 0\n"
        )
        put(self.folder / "results" / name / "output/scf.json", self.metrics)
        return {
            "w": w,
            "r": r,
            "k": 4,
            "card": hashlib.sha256(p.read_bytes()).hexdigest(),
            "sha256": hashlib.sha256(f.read_bytes()).hexdigest(),
            "input": name + "/scf.in",
        }

    def sets(self):
        return convergence.collect(Catalog(self.root), self.root, [self.run])

    def test_single_factor_and_joint_control(self):
        rows = [
            self.put_point("pt1"),
            self.put_point("pt2", 65),
            self.put_point("pt3", 70),
            self.put_point("pt4", 80, 620),
        ]
        put(self.folder / "input/plan.json", {"points": rows})
        d = self.sets()[0]
        p = d["points"]
        self.assertEqual(d["axis"], "ecutwfc")
        self.assertEqual([r["joint"] for r in p], [False, False, False, True])
        self.assertFalse(any(r["why"] for r in p))
        self.assertAlmostEqual(p[0]["values"]["energy"], -136056.93123)
        self.assertEqual(p[0]["values"]["gap"], 1500)
        self.assertEqual(len(p[0]["refs"]), 4)

    def test_guard_missing_output_and_hash_change(self):
        rows = [
            self.put_point("pt1"),
            self.put_point("pt2", 65),
            {"input": "pt3/scf.in", "k": 4, "w": 70, "r": 480},
        ]
        rows[0]["card"] = "a" * 64
        put(self.folder / "input/plan.json", {"points": rows})
        s = self.sets()[0]["points"]
        self.assertIn("摘要", s[0]["why"])
        self.assertFalse(s[1]["why"])
        self.assertFalse(s[2]["values"])
        self.assertTrue(s[2]["why"])
        self.run["exit"] = 1
        self.assertTrue(self.sets()[0]["points"][1]["why"])

    def test_actual_scan_fields_missing_controls_and_echo(self):
        rows = [self.put_point(f"pt{i}", w) for i, w in enumerate((60, 65, 70), 1)]
        f = self.folder / "input/pt2/scf.in"
        original = f.read_text()

        def assess(change):
            put(f, change)
            rows[1]["sha256"] = hashlib.sha256(f.read_bytes()).hexdigest()
            put(self.folder / "input/plan.json", {"points": rows})
            return self.sets()[0]["points"]

        for key, value in [("nbnd", "40"), ("degauss", "0.02"), ("noncolin", ".true.")]:
            with self.subTest(extra=key):
                p = assess(original.replace("ecutrho=480", f"ecutrho=480, {key}={value}"))
                self.assertNotIn(key, p[0]["params"])
                self.assertIn(key, p[1]["params"])
        p = assess(original.replace("4 4 4 0", "4 4 4 1"))
        self.assertNotEqual(p[1]["params"]["offset"], p[0]["params"]["offset"])
        for text in [
            "",
            original.split("K_POINTS")[0],
            original.replace("ecutwfc=65, ", ""),
            original.replace(", ecutrho=480", ""),
        ]:
            self.assertTrue(assess(text)[1]["why"])
        self.assertFalse(assess(original)[1]["why"])
        echo = self.folder / "results/pt2/output/parsed.json"
        put(echo, {"end_marker": True, "values": {"ecutwfc_Ry": 710}})
        self.assertIn("回显", self.sets()[0]["points"][1]["why"])
        put(echo, {"end_marker": True, "values": {"ecutwfc_Ry": 65}})
        self.assertFalse(self.sets()[0]["points"][1]["why"])
        put(echo, {"end_marker": False, "values": {"ecutwfc_Ry": 65}})
        self.assertIn("回显", self.sets()[0]["points"][1]["why"])

    def test_pw_card_boundaries_and_unknown_controls(self):
        src = "&SYSTEM\n nat=1, ntyp=1, edir=2, gdir=3\n/\n"
        cards = "ATOMIC_SPECIES\nFe 55.85 Fe.upf\nATOMIC_POSITIONS crystal\nFe 0 0 0\n"
        model = "HUBBARD (ortho-atomic)\nU Fe-3d 5.0\nJ0 Fe-3d 1\nV Fe-3d Fe-3d 1 2 4\n"
        mesh = "K_POINTS automatic\n4 4 4 0 0 0\n"
        original = parameters.parse_input(src + cards + model + mesh)
        self.assertEqual((original["edir"], original["gdir"]), (2, 3))
        self.assertEqual(original["HUBBARD 投影"], "ortho-atomic")
        self.assertEqual(original["mesh"], "4×4×4")
        self.assertNotIn(parameters.UNPARSED, original)
        self.assertNotIn("Fe-3d", str(original))
        changed = model.replace("5.0", "5d0 ! same U").replace("HUBBARD (", "hubbard(")
        self.assertEqual(original, parameters.parse_input(src + mesh + cards + changed))
        for extra in ("J0 Fe-3d 2", "V Fe-3d Fe-3d 1 2 6", "U Fe-4d 5"):
            other = parameters.parse_input(src + cards + model + extra + "\n" + mesh)
            self.assertNotEqual(original["hubbard"], other["hubbard"])
        for extra in (
            "HUBBARD atomic\n",
            "HUBBARD (unknown)\nU Fe-3d 5\n",
            "HUBBARD atomic\nU Fe-3d NaN\n",
            model + model,
            mesh,
            "ATOMIC_FORCES\nFe 0 0 0\n",
            "PRIVATE_FIXTURE\nX 42\n",
        ):
            p = parameters.parse_input(src + cards + mesh + extra)
            self.assertIn(parameters.UNPARSED, p)
            self.assertNotIn("PRIVATE_FIXTURE", str(p))
        self.assertNotIn(parameters.UNPARSED, parameters.parse_input("a title\n&inputph\n nq1=4\n/\n"))

    @unittest.skipUnless(shutil.which("node"), "JavaScript scan assessment needs Node.js")
    def test_model_cards_in_single_factor_assessment(self):
        same = "HUBBARD (ortho-atomic)\nU Fe-3d 5.0\n"
        cases = [
            (same, same, same),
            (same, same.replace("5.0", "5d0 ! same energy"), same),
            (same, same.replace("5.0", "6.0"), same.replace("5.0", "7.0")),
            (same, "", same),
            ("", same, ""),
            (same, same.replace("ortho-", ""), same),
            ("ATOMIC_FORCES\nFe 0 0 0\n",) * 3,
        ]
        scans = []
        for case in cases:
            rows = []
            for i, suffix in enumerate(case, 1):
                row = self.put_point("pt" + str(i), w=20 + i * 10)
                path = self.folder / "input" / row["input"]
                put(path, path.read_text(encoding="utf-8") + suffix)
                row["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
                rows.append(row)
            put(self.folder / "input/plan.json", {"points": rows})
            scans.append(self.sets()[0])
        self.assertIn("待核", scans[-1]["points"][0]["why"])
        js = """
        const P = require('./tools/research_lab/web/physics.js')
        const sets = JSON.parse(require('node:fs').readFileSync(0,'utf8'))
        console.log(JSON.stringify(sets.map(s=>P.assess(s,'energy',0.1))))
        """
        res = subprocess.run(
            ["node", "-e", js],
            input=json.dumps(scans),
            capture_output=True,
            encoding="utf-8",
            check=True,
            cwd=ROOT,
            timeout=20,
        )
        seen = json.loads(res.stdout)
        self.assertEqual([a["stable"] for a in seen], [True, True, None, None, None, None, None])
        self.assertIn("hubbard", seen[2]["rows"][1]["reason"])

    def test_unplanned_runs_remain_diagnostic(self):
        runs = []
        for i, w in enumerate([60, 65, 70], 1):
            path = self.folder.parent / f"try-{i:03d}"
            put(
                path / "input/params.json",
                {**self.card, "groups": {"system": {"ecutwfc": w, "ecutrho": 480}}},
            )
            put(
                path / "input/scf.in",
                f"&SYSTEM\n ecutwfc={w}, ecutrho=480\n/\nK_POINTS automatic\n4 4 4 0 0 0\n",
            )
            put(path / "output/scf.json", self.metrics)
            runs.append({**self.run, "key": path.relative_to(self.root).as_posix()})
        s = convergence.collect(Catalog(self.root), self.root, runs)[0]
        self.assertEqual(len(s["points"]), 3)
        self.assertTrue(s["partial"])
        self.assertIn("计划", s["scope"])

    def test_vibration_sweep_keeps_signed_square(self):
        put(
            self.folder / "output/extracted_values.json",
            {
                "k": [4, 6],
                "epsilon_inf": [5, 5.1],
                "born_raw_sum_mean_diag": [0.1, 0.08],
                "freq_thz": {"asr": [[-0.1, 0.3, 0.8], [-0.2, 0.1, 0.9]]},
            },
        )
        s = self.sets()[0]
        self.assertTrue(s["partial"])
        self.assertAlmostEqual(s["points"][1]["values"]["asr_signed2"], -0.04)

    def test_table_discovery_is_named_read_only_and_skips_comments(self):
        for name in [
            "transport.csv",
            "ibte_mu_tau.csv",
            "ke_A.csv",
            "zt_peak.csv",
            "ignore.csv",
            "tau.csv",
        ]:
            put(self.root / name, "# OMITTED_PATH\nT_K,n_cm3\n300,1e19\n")
        put(self.root / "BTE.KappaTensorVsT_CONV", "300 1 0 0 0 1 0 0 0 1 3\n500 2 0 0 0 2 0 0 0 2 5")
        table, charts = tables(Catalog(self.root), self.root, "", "")
        self.assertEqual(len(table), 5)
        self.assertEqual(len(charts), 1)
        self.assertNotIn("OMITTED_PATH", str(table))

    @unittest.skipUnless(shutil.which("node"), "Node.js is needed only for the JavaScript test runner")
    def test_node_kernels(self):
        r = subprocess.run(
            ["node", "--test", "--test-reporter=tap", str(ROOT / "tests/test_research_web.cjs")],
            capture_output=True,
            cwd=self.root,
            encoding="utf-8",
            errors="replace",
            timeout=90,
        )
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"# pass [1-9]\d*")
        self.assertIn("# fail 0", r.stdout)
        self.assertIn("# skipped 0", r.stdout)
