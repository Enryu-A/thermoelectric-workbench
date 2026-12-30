"""Synthetic tests for the public scripts."""

import csv

import math

import os

import runpy

import subprocess

import sys

import tempfile

import unittest

from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]

SCRIPTS = ROOT / ".dsh/skills/thermoelectric/scripts"

def load(name):
    return runpy.run_path(str(SCRIPTS / (name + ".py")))

def xi_3d():
    """Xi et al. (2012) 式 22。用 SI 基本常数复算，不复用被测程序的系数。"""
    q = 1.602176634e-19
    hbar = 6.62607015e-34 / (2 * math.pi)
    mass = 0.5 * 9.1093837015e-31
    mu = (2 * math.sqrt(2 * math.pi) * q * 50e9 * hbar**4 /
          (3 * (1.380649e-23 * 300)**1.5 * (2 * q)**2 * mass**2.5))
    return mu * 1e4, mu * mass / q * 1e15

class Calculation(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)

    def cli(self, name, *args):
        return subprocess.run(
            [sys.executable, "-B", "-X", "utf8", SCRIPTS / (name + ".py"), *args],
            cwd=self.work, capture_output=True, encoding="utf-8", timeout=45)

    def write(self, name, content):
        path = self.work / name
        path.write_text(content, encoding="utf-8")
        return path

    def poscar(self, scale="1", mode="Direct"):
        return self.write("POSCAR", f"Si\n{scale}\n2 0 0\n0 2 0\n0 0 2\nSi\n1\n{mode}\n0.5 0 0\n")

    def test_xi_mobility(self):
        result = self.cli("calc_mobility", "--C11", "50", "--E1e", "2", "--E1h", "-2",
                          "--me", "0.5", "--mh", "0.5", "--Tmax", "300")
        self.assertEqual(result.returncode, 0, result.stderr)
        with (self.work / "result/mu_tau_vs_T.csv").open(encoding="utf-8") as f:
            row = next(csv.DictReader(f))
        np.testing.assert_allclose([float(row["mu_e_cm2Vs"]), float(row["tau_e_fs"])],
                                   xi_3d(), rtol=2e-5)

    def test_control_target_volume(self):
        self.poscar("-27")
        self.write("BORN", "1\n1 0 0 0 1 0 0 0 1\n0 0 0 0 0 0 0 0 0\n")
        result = self.cli("make_control", "--ngrid", "12", "12", "12")
        if result.returncode:
            self.assertRegex(result.stderr + result.stdout, r"负|体积|negative|volume")
            return
        axes = [[float(x) for x in line.split("=")[1].split()]
                for line in result.stdout.splitlines() if "lattvec(:" in line]
        np.testing.assert_allclose(axes, np.eye(3) * 3)

    def test_vasp_stress_sign(self):
        # VASP 压应力为正。工程剪切 γ 和轴向应变均取 ±0.01。
        for axis, tag in enumerate(("e1", "e2", "e3", "e6", "e4", "e5")):
            for suffix, sign in (("p", -1), ("m", 1)):
                folder = self.work / "strains" / (tag + suffix)
                folder.mkdir(parents=True)
                values = [6, 6, 6, 0, 0, 0] if axis < 3 else [0] * 6
                values[axis] = 18 if axis < 3 else 6
                self.write(folder / "OUTCAR", "in kB " + " ".join(str(sign*x) for x in values) + "\n")
        result = self.cli("calc_cij", "--strain", "0.01")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertRegex(result.stdout, r"C11\s*=\s*180\.0")

    def test_epw_tensor_trace(self):
        block = ("Temp Fermi Hole density Population SR Hole mobility\n"
                 "[K] [eV] [cm^-3] [h per cell] [cm^2/Vs]\n"
                 "=========================\n"
                 "300 1 1D+18 0.1 1 0.2 0\n0.2 3 0\n0 0 5\n")
        blocks, _ = load("parse_epw_mobility")["parse_blocks"](block)
        self.assertEqual(blocks[0]["temps"][0]["mavg"], 3)

    def test_epw_channel_status(self):
        block = ("Temp Fermi Hole density Population SR Hole mobility\n"
                 "[K] [eV] [cm^-3] [h per cell] [cm^2/Vs]\n"
                 "=========================\n"
                 "300 1 1D+18 0.1 1 0.2 0\n0.2 3 0\n0 0 5\n")
        path = self.write("mixed.out", block +
                          "IBTE is converged with value for electron mobility of 3\n"
                          "Total program execution\n")
        self.cli("parse_epw_mobility", path, "--mstar-h", "0.7095", "--label", "IBTE")
        self.assertFalse(list(self.work.glob("*hole*.csv")))

    def test_epw_restart_without_verdict(self):
        block = ("Temp Fermi Hole density Population SR Hole mobility\n"
                 "[K] [eV] [cm^-3] [h per cell] [cm^2/Vs]\n"
                 "=========================\n"
                 "300 1 1D+18 0.1 1 0 0\n0 3 0\n0 0 5\n")
        path = self.write("joined.out", block +
                          "IBTE is converged with value for hole mobility of 3\n"
                          "Total program execution\nProgram EPW\n" +
                          block.replace("0 0 5", "0 0 11"))
        result = self.cli("parse_epw_mobility", path, "--mstar-h", "0.7095", "--label", "IBTE")
        self.assertTrue((self.work / "joined_mu_tau.csv").exists(), result.stderr)
        self.assertFalse(list(self.work.glob("*hole*.csv")))

    def test_control_target_volume_cartesian(self):
        path = self.poscar("-27", "Cartesian")
        _, _, _, _, positions, _ = load("make_control")["read_poscar"](path)
        # 分数坐标 0.5/2 不随全局长度缩放而变。
        self.assertAlmostEqual(positions[0][0], 0.25)

    def test_make_control_syntax_selective_dynamics_and_bounds(self):
        self.write("BORN", "1\n1 0 0 0 1 0 0 0 1\n0 0 0 0 0 0 0 0 0\n")
        self.write("POSCAR", "Si\n1.0\n2 0 0\n0 2 0\n0 0 2\nSi\n1\nSelective dynamics\nDirect\n0.25 0 0 T T F\n")
        self.assertNotEqual(self.cli("make_control").returncode, 0)
        p = self.work / "POSCAR"
        self.write("POSCAR", p.read_text(encoding="utf-8").replace("T T F", "T T T"))
        res = self.cli("make_control", "--ngrid", "4", "4", "4", "--norientations", "2")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("convergence=.TRUE.", res.stdout)
        self.assertIn("orientations(:,1)=1 0 0", res.stdout)
        self.assertIn("orientations(:,2)=0 1 0", res.stdout)
        self.assertNotIn("orientations(:,3)", res.stdout)
        self.assertIn("0.25000000", res.stdout)
        res_rta = self.cli("make_control", "--no-iter")
        self.assertEqual(res_rta.returncode, 0, res_rta.stderr)
        self.assertIn("convergence=.FALSE.", res_rta.stdout)
        for bad_args in (("--norientations", "4"), ("--norientations", "-1"),
                         ("--ngrid", "0", "4", "4"), ("--T", "500", "300", "50"),
                         ("--T", "300", "500", "0"), ("--lfactor", "0")):
            with self.subTest(bad_args=bad_args):
                self.assertNotEqual(self.cli("make_control", *bad_args).returncode, 0)

    def test_calc_cij_unstable_degenerate_and_locale(self):
        # Degenerate C11 == C12 with C44 > 0 must not crash with ZeroDivisionError.
        for axis, tag in enumerate(("e1", "e2", "e3", "e6", "e4", "e5")):
            for suffix, sign in (("p", -1), ("m", 1)):
                folder = self.work / "deg" / (tag + suffix)
                folder.mkdir(parents=True)
                values = [10, 10, 10, 0, 0, 0] if axis < 3 else [0] * 6
                if axis >= 3:
                    values[axis] = 6
                self.write(folder / "OUTCAR", "in kB " + " ".join(str(sign * x) for x in values) + "\n")
        res = self.cli("calc_cij", "--dir", "deg", "--strain", "0.01", "--outdir", "out_deg")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("不通过，结构可能失稳", res.stdout)
        self.assertTrue((self.work / "out_deg/elastic.txt").is_file())
        # Negative Cij under non-UTF8 locale must not raise UnicodeEncodeError.
        for axis, tag in enumerate(("e1", "e2", "e3", "e6", "e4", "e5")):
            for suffix, sign in (("p", 1), ("m", -1)):
                folder = self.work / "neg" / (tag + suffix)
                folder.mkdir(parents=True)
                values = [6, 6, 6, 0, 0, 0] if axis < 3 else [0] * 6
                values[axis] = 18 if axis < 3 else 6
                self.write(folder / "OUTCAR", "in kB " + " ".join(str(sign * x) for x in values) + "\n")
        env = dict(os.environ, PYTHONUTF8="0")
        p = subprocess.run([sys.executable, "-B", str(SCRIPTS / "calc_cij.py"),
                            "--dir", "neg", "--strain", "0.01", "--outdir", "out_neg"],
                           cwd=self.work, env=env, capture_output=True, timeout=45)
        self.assertEqual(p.returncode, 0, p.stderr)
        saved = (self.work / "out_neg/elastic.txt").read_text(encoding="utf-8")
        self.assertIn("e1p/ 与 e1m/", saved)
        for bad in ("0", "-0.01", "nan"):
            with self.subTest(strain=bad):
                self.assertNotEqual(self.cli("calc_cij", "--dir", "deg", "--strain", bad).returncode, 0)

    def test_collect_kappa_xvals_alignment_and_nonfinite(self):
        (self.work / "N4").mkdir()
        (self.work / "N6").mkdir()
        self.write("N4/BTE.KappaTensorVsT_CONV",
                   "300 nan 0 0 0 10 0 0 0 10 5\n300 10 0 0 0 10 0 0 0 10 5\n")
        self.write("N6/BTE.KappaTensorVsT_CONV", "300 12 0 0 0 12 0 0 0 12 5\n")
        for bad in ("300 nan 0 0 0 10 0 0 0 10 5", "350 10 0 0 0 10 0 0 0 10 5"):
            self.write("N4/BTE.KappaTensorVsT_CONV", bad + "\n")
            self.assertNotEqual(self.cli("collect_kappa", "N4", "--T", "300", "--out", "bad").returncode, 0)
            self.assertFalse((self.work / "bad.csv").exists())
        self.write("N4/BTE.KappaTensorVsT_CONV", "300 10 0 0 0 10 0 0 0 10 5\n")
        self.assertNotEqual(self.cli("collect_kappa", "N4", "N5", "N6", "--out", "bad").returncode, 0)
        res = self.cli("collect_kappa", "N4", "N6",
                       "--xvals", "4.5", "6.5", "--out", "kres")
        self.assertEqual(res.returncode, 0, res.stderr)
        with (self.work / "kres.csv").open(encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual([(r["dir"], float(r["x"]), float(r["kappa_avg"])) for r in rows],
                         [("N4", 4.5, 10.0), ("N6", 6.5, 12.0)])
        bad = self.cli("collect_kappa", "N4", "N6", "--xvals", "4.5", "--out", "kbad")
        self.assertNotEqual(bad.returncode, 0)

    def test_ngrid_missing_row(self):
        """13 档连 FAIL 行都未写入时，也不能给出推荐。"""
        gate = SCRIPTS / "ngrid_gate.py"
        self.write("CONV.dat", "10 300 100 100 100 5\n11 300 101 101 101 5\n"
                   "12 300 102 102 102 5\n14 300 102 102 102 5\n")
        result = subprocess.run([sys.executable, "-B", "-X", "utf8", str(gate), "--summary"],
                                cwd=self.work, env=dict(os.environ, TMIN="300", MAXITER="10",
                                                        NGRID_LIST="10 11 12 13 14"),
                                capture_output=True, encoding="utf-8", timeout=15)
        self.assertFalse(result.stderr, result.stderr)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("缺少有效数据：13", result.stdout)
        self.assertNotIn("推荐采用 ngrid =", result.stdout)

    def test_ngrid_failed_last_point(self):
        gate = SCRIPTS / "ngrid_gate.py"
        self.write("CONV.dat", "10 300 100 100 100 5\n11 300 101 101 101 5\n"
                   "12 300 102 102 102 5\n13 MPI_FAIL(9)\n")
        result = subprocess.run([sys.executable, "-B", "-X", "utf8", str(gate), "--summary"],
                                cwd=self.work, env=dict(os.environ, TMIN="300", MAXITER="10",
                                                        NGRID_LIST="10 11 12 13"),
                                capture_output=True, encoding="utf-8", timeout=15)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("MPI_FAIL(9)", result.stdout)
        self.assertNotIn("推荐采用 ngrid =", result.stdout)

if __name__ == "__main__":
    unittest.main()
