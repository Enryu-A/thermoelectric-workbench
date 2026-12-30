"""本地准入只读原始扫描数据，不需要调度器。"""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


GATE = Path(__file__).resolve().parents[1] / ".dsh/skills/thermoelectric/scripts/ngrid_gate.py"


class GridGate(unittest.TestCase):
    def test_gate(self):
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / "CONV.dat"
            for values, pick, ok in [([100, 101, 102], 12, True),
                                     ([100, 101, 102], 10, False),
                                     ([100, 101, 102, 130], 12, False),
                                     ([100, 101], 12, False),
                                     ([100, 102, 102], 12, False),
                                     ([5, "5.1", "5.1"], 12, False),
                                     ([5, "4.9", "4.9"], 12, False),
                                     ([1, 1, "1.01", "1.02"], 12, True),
                                     ([1, 1, "1.01", "1.0200000000000001"], 12, False),
                                     ([100, 90, 89], 12, False)]:
                grids = [10 + 2*i for i in range(len(values))]
                path.write_text("".join(f"{n} 300 {v} {v} {v} 5\n"
                                        for n, v in zip(grids, values)), encoding="utf8")
                proc = subprocess.run([sys.executable, "-B", "-X", "utf8", str(GATE),
                                       "--file", str(path), "--plan", " ".join(map(str, grids)),
                                       "--tmin", "300", "--maxiter", "50", "--select", str(pick)],
                                      cwd=name, capture_output=True, encoding="utf8")
                self.assertEqual(proc.returncode == 0, ok, proc.stdout)
