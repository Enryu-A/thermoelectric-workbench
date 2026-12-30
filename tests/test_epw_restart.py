"""EPW 重启：使用合成 stdout，从 CLI 检查块、判据及导出的归属。"""
import csv
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / ".dsh/skills/thermoelectric/scripts/parse_epw_mobility.py"
RUN = "     Program EPW v.5.4.1 starts on ...\n"
SOLVE = "     Start solving iterative Boltzmann Transport Equation\n"
END = "     Total program execution\n"
OK = "     IBTE is converged with value for hole mobility of 3.0D+00\n"
BAD = "     The iteration reached the maximum but did not converge.\n"
HEADER = ("Temp Fermi Hole density Population SR Hole mobility\n"
          "[K] [eV] [cm^-3] [h per cell] [cm^2/Vs]\n=====================\n")
ROW = "300 1 1D+18 0.1 3 0 0\n0 3 0\n0 0 3\n"
TABLE = HEADER + ROW
ELEC = TABLE.replace("Hole", "Electron")


class Restart(unittest.TestCase):
    def parse(self, log, *flags, old=None):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "run.out").write_text(log, encoding="utf-8")
            if old:
                (work / "run_hole_ibte.csv").write_text(old, encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, "-B", "-X", "utf8", str(SCRIPT), "run.out",
                 "--mstar-h", "1", "--mstar-e", "1", "--label", "IBTE", *flags],
                cwd=work, capture_output=True, encoding="utf-8", timeout=30)
            self.assertIn(proc.returncode, (0, 1), proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)
            self.output = proc.stdout
            self.code = proc.returncode
            self.csv = (work / "run_mu_tau.csv").read_text(encoding="utf-8")
            self.rows = list(csv.DictReader(line for line in self.csv.splitlines()
                                            if not line.startswith("#")))
            self.pairs = {p.name: p.read_text(encoding="utf-8") for p in work.glob("*_ibte.csv")}

    def test_empty_restart_and_partial_header(self):
        for tail in (END + RUN, RUN, SOLVE, "Iteration number: 2\n", "Iteration number:", HEADER,
                     "Temp Fermi Hole density\n", "Restarting IBTE\n", END + TABLE):
            with self.subTest(tail=tail):
                self.parse(TABLE + OK + tail)
                self.assertFalse(self.pairs)
                self.assertEqual(self.code, 1)
                self.assertIn("本轮求解状态 = unknown", self.csv)
                self.assertNotIn("已收敛", self.output)
                self.assertEqual(self.rows[-1]["block_status"], "unknown")

    def test_new_run_has_own_verdict_and_grid(self):
        self.parse(RUN + "Temperature 500 K\n" + TABLE.replace("300", "500") + BAD + END
                   + RUN + SOLVE + "Iteration number: 1\n" + TABLE + OK + END)
        self.assertEqual([r["run_idx"] for r in self.rows], ["1", "2"])
        self.assertEqual(self.rows[-1]["iteration"], "1")
        self.assertEqual(self.rows[-1]["block_status"], "converged")
        pair = self.pairs["run_hole_ibte.csv"]
        self.assertIn("block_idx=2", pair)
        self.assertIn("第 20 行 IBTE is converged", pair)
        self.assertAlmostEqual(float(pair.splitlines()[-1].split(",")[1]),
                               3 * 9.1093837015e-31 / 1.602176634e-19 * 1e11, places=6)

    def test_same_run_new_solve(self):
        self.parse(RUN + SOLVE + TABLE + OK + SOLVE + TABLE)
        self.assertEqual([r["solve_idx"] for r in self.rows], ["1", "2"])
        self.assertFalse(self.pairs)
        self.parse(SOLVE + TABLE + BAD + SOLVE + TABLE + OK)
        self.assertIn("run_hole_ibte.csv", self.pairs)

    def test_iteration_reset_and_missing_last_table(self):
        self.parse("Iteration number: 8\n" + TABLE + OK + "Iteration number: 1\n" + TABLE)
        self.assertFalse(self.pairs)
        self.parse("Iteration number: 1\n" + TABLE + "Iteration number: 2\n" + OK)
        self.assertFalse(self.pairs)

    def test_limit_announced_after_empty_iteration(self):
        self.parse(SOLVE + "Iteration number: 50\n" + TABLE + "Iteration number: 51\n" + BAD)
        self.assertEqual(self.rows[-1]["block_status"], "not_converged")
        self.assertIn("hole = not_converged", self.csv)
        self.assertFalse(self.pairs)

    def test_explicit_block(self):
        log = TABLE + TABLE + OK
        for idx in ("1", "99"):
            with self.subTest(idx=idx):
                self.parse(log, "--block", idx)
                self.assertEqual(len(self.rows), 2)
                self.assertFalse(self.pairs)
                self.assertEqual(self.code, 1)
        self.parse(log, "--block", "2")
        self.assertIn("block_idx=2", self.pairs["run_hole_ibte.csv"])

    def test_only_declared_channel(self):
        self.parse(TABLE + ELEC + OK.replace("hole", "electron"))
        self.assertEqual(set(self.pairs), {"run_elec_ibte.csv"})
        self.assertEqual([r["block_status"] for r in self.rows], ["unknown", "converged"])
        self.assertIn("本轮求解状态 = unknown", self.csv)
        self.parse(TABLE + ELEC + OK + OK.replace("hole", "elec"))
        self.assertEqual(set(self.pairs), {"run_hole_ibte.csv", "run_elec_ibte.csv"})

    def test_conflict_and_unbound_verdict(self):
        for log in (TABLE + BAD + OK, TABLE + OK + BAD, OK + TABLE, TABLE + END + OK,
                    TABLE + OK.replace("3.0D+00", "*****"), TABLE + OK + TABLE):
            with self.subTest(log=log):
                self.parse(log)
                self.assertFalse(self.pairs)

    def test_incomplete_grid_and_truncated_tensor(self):
        for log in ("Temperature 500.000 K\n" + TABLE, TABLE + ROW.replace("300", "500") + TABLE,
                    TABLE + ROW, TABLE + "500 1 1D+18 0.1 3 0 0\n", TABLE + HEADER):
            with self.subTest(log=log):
                self.parse(log + OK)
                self.assertFalse(self.pairs)
        self.parse(TABLE + OK, "--temperatures", "300", "500")
        self.assertFalse(self.pairs)
        self.parse(TABLE + ROW.replace("300", "500") + OK, "--temperatures", "300", "500")
        self.assertEqual(self.code, 0)
        self.assertIn("run_hole_ibte.csv", self.pairs)

    def test_stale_pair_is_preserved_and_flagged(self):
        self.parse(TABLE + OK + RUN, old="previous\n")
        self.assertEqual(self.pairs, {"run_hole_ibte.csv": "previous\n"})
        self.assertIn("本次未更新", self.output)
        self.assertEqual(self.code, 1)
