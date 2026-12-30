"""Local example safety and scientific column checks. Never start a solver here."""
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from examples.real import si_qe as si


class SiExample(unittest.TestCase):
    def test_projected_total_stays_on_its_own_grid(self):
        header = "# E (eV)  dos(E)    pdos(E)\n"
        rows = "-1.1 3 2\n0 5 4\n1.1 6 3\n"
        self.assertEqual(si.projection_total(header + rows),
                         "# E (eV) dos(E)\n-1.1 3\n0 5\n1.1 6\n")
        for sample in (header.replace("eV", "Ry") + rows, header.replace("dos(", "ldos(") + rows,
                       header + rows.replace(" 4", " nan"), header + "1 1 1 1\n", rows):
            with self.subTest(sample=sample), self.assertRaises(ValueError):
                si.projection_total(sample)

    def test_execute_is_explicit_and_single_use(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(si.subprocess, "run") as submit:
            base = Path(tmp)
            cfg = base / "local.json"
            si.config.write_json(cfg, {"run_root": "existing"})
            (base / "existing").mkdir()
            full = ["all", "--config", str(cfg), "--assets", str(base / "inputs"),
                    "--dest", str(base / "report")]
            for args in (full, full + ["--execute-local"],
                         ["report", "--config", str(cfg), "--dest", str(base / "new"), "--execute-local"],
                         ["nscf", "--config", str(cfg)]):
                with self.subTest(args=args), redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                    si.main(args)
            self.assertFalse((base / "report").exists())
            submit.assert_not_called()

    def test_requires_matching_potential_before_preparation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            assets = root / "assets"
            (assets / "pseudo").mkdir(parents=True)
            (assets / "pseudo/Si.upf").write_text("placeholder", encoding="utf-8")
            p = si.config.load(run_root=str(root / "results"))
            with self.assertRaisesRegex(ValueError, "changed asset"):
                si.create("cutoff", p, assets)
            self.assertFalse(p["run_root"].exists())

    def test_reject_remote_parallel_and_ambiguous_handoff(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for n, overrides in enumerate(({"scheduler": "pbs"}, {"scheduler": "slurm"},
                                           {"launcher": ["mpirun"]}, {"threads": 2}, {"ranks": 2})):
                cfg = root / f"{n}.json"
                si.config.write_json(cfg, overrides)
                with self.assertRaises(ValueError):
                    si.profile(cfg)
            for name in ("si.fc.xml", "si.fc.xml.xml"):
                (root / name).write_text("demo", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unambiguous"):
                si.step_card("matdyn", root)

    def test_frequency_crosscheck_rejects_an_unrelated_path(self):
        charts = [dict(kind=kind, series=[{"y": [0.] * 61}] * n, x=list(range(61)))
                  for kind, n in zip(("bands", "dos", "dos", "phonon"), (12, 1, 3, 6))]
        charts[-1]["coords"] = [[0., 0., 0.]] * 61
        points = [dict(cart=[0., 0., 0.], modes=[{"f": 0.} for _ in range(6)]) for _ in range(61)]
        data = dict(charts=charts, modes=[dict(points=points[:3]), dict(points=points)], issues=[])
        self.assertEqual(si.compare_modes(data)["max_delta_THz"], 0)
        points[-1]["cart"][2] = .25
        with self.assertRaisesRegex(ValueError, "flfrq"):
            si.compare_modes(data)
        points[-1]["cart"][2] = 0
        points[-1]["modes"][1]["f"] = .01
        with self.assertRaisesRegex(ValueError, "flfrq"):
            si.compare_modes(data)


if __name__ == "__main__":
    unittest.main()
