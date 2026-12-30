"""合成的 Wannier 与声子算例。只通过项目公开命令检查。"""
from test_qe import Sandbox


WIN = """num_wann : 2 ! 目标维数
num_bands = 3
mp_grid 2 1 1
dis_win_min = -2
dis_win_max = 2
dis_froz_min = -1d0
dis_froz_max = 1 # 闭区间
"""
EIG = """1 1 -2
2 1 -1
3 1 3
1 2 -1
2 2 1
3 2 2
"""


class Windows(Sandbox):
    def check(self, win=WIN, eig=EIG, code=0):
        return self.cli("check_wannier_windows", "--win", self.put("a.win", win),
                        "--eig", self.put("a.eig", eig), code=code)

    def test_closed_boundaries(self):
        r = self.check()
        self.assertEqual((r["min_outer"], r["max_frozen"]), (2, 2))
        self.assertEqual(r["k_count"], 2)
        self.assertFalse(r["scientific_release"])
        self.assertEqual(len(r["sources"]["eig"]["sha256"]), 64)

    def test_two_local_failures_despite_enough_bands(self):
        # k=1 仅 -1 在外窗。k=2 的 -1、1、1 均需冻结。
        r = self.check(eig=EIG.replace("-2", "-3").replace("3 2 2", "3 2 1"), code=1)
        self.assertEqual(r["outer_shortfall"], [{"k_index": 1, "states": 1}])
        self.assertEqual(r["frozen_excess"], [{"k_index": 2, "states": 3}])
        self.assertFalse(r["scientific_release"])

    def test_defaults_and_empty_frozen(self):
        base = WIN.split("dis_win_min")[0]
        r = self.check(base)
        self.assertEqual(r["outer_eV"], [-2, 3])
        self.assertIsNone(r["frozen_eV"])
        self.assertEqual(self.check(base+"dis_froz_max=-1")["frozen_eV"], [-2, -1])
        self.assertTrue(self.check(base+"dis_froz_min=0\ndis_froz_max=0.2")["warnings"])

    def test_bad_window_or_eig(self):
        for bad in ("dis_win_min=0", "dis_spheres_num=1"):
            self.check(WIN+bad, code=2)
        for bad in (WIN.replace("2 1 1", "2 1"), WIN.split("dis_froz_max")[0],
                    WIN.replace("= -2", "= 0"), WIN.replace("= 3", "= 2")):
            self.check(bad, code=2)
        for bad in (EIG[:-6], EIG+EIG, EIG.replace("2 2 1", "1 2 1"),
                    EIG.replace("2 1 -1", "2 1 -4"), EIG.replace("-2", "nan"), "&plot nbnd=3"):
            self.check(eig=bad, code=2)


class Phonons(Sandbox):
    REF = " &plot nbnd= 3, nks= 2 /\n0 0 0\n0 8.0655 16.1311\n0.5 0 0\n-8.0655 0 8.0655\n"
    EPW = " &plot nbnd= 3, nks= 2 /\n0 0 0\n2 1 0\n0.5 0 0\n0 1 -1\n"

    def check(self, ref=REF, epw=EPW, tol="0.001", code=0):
        return self.cli("compare_qe_phonons", "--matdyn", self.put("a.freq", ref),
                        "--epw", self.put("phband.freq", epw), "--tol-cm1", tol, code=code)

    def test_sorted_signed_and_converted(self):
        r = self.check()
        self.assertFalse(r["scientific_release"])
        self.assertEqual((r["negative_matdyn"], r["negative_epw"]), (1, 1))
        self.assertTrue(r["warnings"])
        # 由 h、c 和元电荷独立换算，输入频率取四位小数。
        factor = 1.602176634e-22 / (6.62607015e-34 * 299792458 * 100)
        self.assertAlmostEqual(r["max_cm1"], factor-8.0655, places=8)
        self.assertAlmostEqual(r["rms_cm1"], ((3*(factor-8.0655)**2+(2*factor-16.1311)**2)/6)**0.5,
                               places=8)

    def test_local_mismatch_and_threshold(self):
        r = self.check(epw=self.EPW.replace("0 1 -1", "0 1 1"), code=1)
        self.assertEqual(r["negative_flag_changes"], 1)
        self.assertEqual(r["worst"]["q_index"], 2)
        # 第 1 项差 8.0655，第 2 项差 1 meV，换算后后者略大。
        self.assertEqual(r["worst"]["frequency_rank"], 2)
        self.assertEqual(r["worst"]["matdyn_cm1"], 0)
        self.assertEqual(r["worst"]["epw_meV"], 1)
        self.check(ref=self.REF.replace("0 8.0655", "1 8.0655", 1), tol="1")
        self.check(ref=self.REF.replace("0 8.0655", "1 8.0655", 1), tol="0.99", code=1)

    def test_multiline_and_fixed_width(self):
        head = " &plot nbnd=9, nks=1 /\n          -12.000000-12.000000-12.000000\n"
        r = self.check(head+"0 0 0 0 0 0\n0 0 0\n", head+"0 0 0 0 0 0 0 0 0\n")
        self.assertEqual(r["modes"], 9)
        self.assertEqual(r["worst"]["q_cartesian_2pi_alat"], [-12]*3)

    def test_malformed_mismatched_or_reused(self):
        for bad in (self.REF, self.EPW.replace("0.5", "-0.5"), self.EPW+"0\n",
                    self.EPW.replace("-1", "nan"), self.EPW[:-3], self.EPW.replace("= 3", "= 2"),
                    self.EPW.replace("= 2", "= 1").split("0.5")[0], "0 1 2 3"):
            self.check(epw=bad, code=2)
        self.check(tol="0", code=2)
