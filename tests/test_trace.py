"""Independent checks for scalar transport conversion."""
import contextlib
import csv
import io
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import trace


class TraceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.out = self.work / "transport.csv"
        self.args = [str(ROOT / "examples/trace.txt"), str(self.out), "--material", "Synthetic",
                     "--model", "M1", "--temperature", "500", "--positive-means", "p",
                     "--carrier", "n", "--tau-fs", "10", "--kl-conv", "1.2",
                     "--volume-a3", "100", "--verified-scalar"]

    def reject(self, args):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
            trace.main(args)
        self.assertEqual(error.exception.code, 2)

    def test_units_and_open_circuit(self):
        trace.main(self.args)
        with self.out.open(encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual([float(r["n_cm3"]) for r in rows], [1e18, 1e19, 1e20])
        for key, value in dict(S_uVK=-200, sigma_Sm=1e5, PF_mWmK2=4, ke_closed_WmK=2.8,
                               ke_open_WmK=.8, total_WmK=2, ZT=1).items():
            self.assertAlmostEqual(float(rows[1][key]), value)
        self.assertTrue(rows[1]["evidence"].endswith("-line-4"))
        before = self.out.read_bytes()
        self.reject(self.args)
        self.assertEqual(before, self.out.read_bytes())

    def test_hole_channel(self):
        args = self.args[:]
        args[args.index("--carrier")+1] = "p"
        trace.main(args)
        with self.out.open(encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual([r["carrier"] for r in rows], ["p"])
        self.assertAlmostEqual(float(rows[0]["sigma_Sm"]), 80000)

    def test_no_implicit_model_or_temperature_matching(self):
        self.reject(self.args[:-1])
        for name, bad in [("--temperature", "500.001"), ("--tau-fs", "0"), ("--volume-a3", "NaN"),
                          ("--material", "=x"), ("--kl-conv", "-1"), ("--tau-fs", "inf")]:
            args = self.args[:]
            args[args.index(name)+1] = bad
            self.reject(args)
        self.assertFalse(self.out.exists())

    def test_malformed_duplicate_and_unphysical_rows(self):
        path = self.work / "raw.txt"
        row = "0 500 -0.001 0 -0.0002 1D19 0 2.8D14 0 0\n"
        for content in (row + row, row + "bad\n", row.replace("2.8D14", "1e10"),
                        row.replace("1D19", "NaN"), row.replace("1D19", "-1D19")):
            path.write_text(content, encoding="utf-8")
            self.reject([str(path), *self.args[1:]])
            self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
