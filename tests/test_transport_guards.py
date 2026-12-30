"""Synthetic tests for the public scripts."""

import csv

import math

from pathlib import Path

import subprocess

import sys

import tempfile

import unittest

from test_epw_restart import END, HEADER, OK, ROW, RUN, SCRIPT, SOLVE

class TransportGuards(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="输运 ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def cli(self, script, *args):
        p = subprocess.run([sys.executable, "-B", "-X", "utf8", script, *args],
                           cwd=self.root, capture_output=True, encoding="utf-8", timeout=60)
        self.assertNotIn("Traceback", p.stderr)
        return p.returncode, p.stdout + p.stderr

    def epw(self, n, body=ROW, header=HEADER, verdict=OK, mass="1", kind="h",
            label="IBTE", prefix="out", extra=()):
        (self.root/"run.out").write_text(RUN + SOLVE + header + body + verdict + END,
                                         encoding="utf-8")
        args = ["run.out", "--out", prefix, "--label", label, "--mstar-" + kind, mass]
        if n is not None:
            args.append("--ncarrier=" + n)
        return self.cli(SCRIPT, *args, *extra)

    def test_seven_points_and_one_bad_temperature(self):
        temps = [str(t) for t in range(300, 901, 100)]
        body = "".join(ROW.replace("300", t) for t in temps)
        flags = ["--temperatures", *temps]
        rc, log = self.epw("-1e18", body, extra=flags)
        self.assertEqual(rc, 0, log)
        dest = self.root/"out_hole_ibte.csv"
        prior = dest.read_bytes()
        data = [r for r in prior.decode().splitlines() if r and r[0].isdigit()]
        self.assertEqual(len(data), 7)
        self.assertAlmostEqual(float(data[0].split(",")[1]),
                               3 * 9.1093837015e-31 / 1.602176634e-19 * 1e11, places=6)
        rc, log = self.epw("-1e18", body.replace("500 1 1D+18", "500 1 1D+19"), extra=flags)
        self.assertEqual(rc, 1, log)
        self.assertIn("500", log)
        self.assertIn("本次未更新", log)
        self.assertEqual(dest.read_bytes(), prior)
        diagnostic = (self.root/"out_mu_tau.csv").read_text(encoding="utf-8")
        self.assertIn("ncarrier", diagnostic)
        self.assertIn("仅供诊断", diagnostic)
        self.assertIn("hole = converged", diagnostic)

    def test_wrong_sign_density_dimension_or_method(self):
        for n, kw in [("1e18", {}), ("-1e20", {}), ("-1e18", {"header": HEADER.replace("-3", "-2")}),
                      ("-1e18", {"body": ROW.replace("1D+18", "-1D+18")}),
                      ("-1e18", {"label": "SERTA"}), ("-1e18", {"kind": "e"})]:
            with self.subTest(n=n, kw=kw):
                rc, log = self.epw(n, **kw)
                self.assertNotEqual(rc, 0, log)
                self.assertFalse(list(self.root.glob("out_hole_*.csv")))
                self.assertFalse(list(self.root.glob("out_elec_*.csv")))

    def test_invalid_mass_or_ncarrier(self):
        for n, m in [("0", "1"), ("inf", "1"), ("nan", "1"), (None, "-1"),
                     ("-1e18", "0"), (None, "inf"), (None, "nan")]:
            with self.subTest(n=n, mass=m):
                rc, log = self.epw(n, mass=m)
                self.assertNotEqual(rc, 0, log)
                self.assertFalse(list(self.root.glob("out_hole_*.csv")))

    def test_electron_and_print_precision(self):
        opts = dict(header=HEADER.replace("Hole", "Elec"), kind="e",
                    verdict=OK.replace("hole", "electron"))
        body = ROW.replace("1D+18", "0.10000D+19")
        rc, log = self.epw("1.00004e18", body=body, **opts)
        self.assertEqual(rc, 0, log)
        self.assertTrue((self.root/"out_elec_ibte.csv").exists())
        for i, (token, n) in enumerate([("0.10000D+19", "1.00006e18"),
                                        ("1.000000E+18", "1.000004e18"),
                                        ("1D+18", "1.1e18")]):
            with self.subTest(token=token):
                rc, log = self.epw(n, body=ROW.replace("1D+18", token), prefix=str(i), **opts)
                self.assertEqual(rc, 1, log)
                self.assertFalse((self.root/f"{i}_elec_ibte.csv").exists())

    def test_epw_close_temperatures_keep_distinct_keys(self):
        temps = ["400.2001", "400.2002"]
        block = "".join(ROW.replace("300", t) for t in temps)
        rc, log = self.epw("-1e18", block, extra=["--temperatures", *temps])
        self.assertEqual(rc, 0, log)
        for name in ("out_hole_ibte.csv", "out_mu_tau.csv"):
            with (self.root/name).open(encoding="utf-8") as f:
                rows = csv.DictReader(line for line in f if not line.startswith("#"))
                self.assertEqual([float(r["T_K"]) for r in rows], list(map(float, temps)))

if __name__ == "__main__":
    unittest.main()
