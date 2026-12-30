"""QE 文本工具的隔离测试。纯合成片段，不是材料计算或硅回归。"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / ".dsh/skills/qe/scripts"
SCF = """&control calculation='scf', prefix='sample', outdir='./temp!a', /
&system ibrav=0, nat=1, ntyp=1, ecutwfc=40, ecutrho=240 /
&electrons conv_thr=1d-9 /
ATOMIC_SPECIES
C 12 C.upf
ATOMIC_POSITIONS {crystal}
C 0 0 0
CELL_PARAMETERS angstrom
2 0 0
0 3 0
0 0 4
K_POINTS automatic
4 4 4 0 0 0
"""
LOG = """Program PWSCF v.7.0 starts on test
number of atoms/cell = 1
number of electrons = 4.00
kinetic-energy cutoff = 40.00 Ry
charge density cutoff = 240.00 Ry
number of k points= 10
number of Kohn-Sham states= 3
iteration #  1  ecut= 40.00
End of self-consistent calculation
highest occupied, lowest unoccupied level (ev): -0.4  1.2
!    total energy = -1.00000D+01 Ry
convergence has been achieved in 9 iterations
JOB DONE.
"""


class Sandbox(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="QE 临时 ")
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)

    def put(self, name, data):
        p = self.work / name
        p.write_text(data, encoding="utf-8", newline="\n")
        return p

    def cli(self, script, *args, code=0):
        completed = subprocess.run([sys.executable, "-B", "-X", "utf8", SCRIPTS / (script + ".py"),
                                    *map(str, args)], cwd=self.work, capture_output=True,
                                   encoding="utf-8", timeout=60)
        self.assertEqual(completed.returncode, code, completed.stdout + completed.stderr)
        self.assertNotIn("Traceback", completed.stderr)
        return json.loads(completed.stdout if code != 2 else completed.stderr)


class Input(Sandbox):
    def check(self, data, *args, code=0):
        return self.cli("check_qe_input", self.put("pw.in", data), *args, code=code)

    def test_quotes_and_card(self):
        report = self.check(SCF.replace("prefix='sample'", "prefix='x!y=a,b''c' ! test\n"))
        self.assertEqual(report["card"]["settings"]["prefix"], "x!y=a,b'c")
        self.assertEqual(report["card"]["k_points"]["grid"], [4]*3)
        self.assertTrue(report["warnings"])

    def test_structure_and_bravais(self):
        card = self.check(SCF)["card"]
        self.assertEqual(card["atomic_positions"]["unit"], "crystal")
        self.assertEqual(card["cell_parameters"]["unit"], "angstrom")
        params = SCF.replace("CELL_PARAMETERS angstrom\n2 0 0\n0 3 0\n0 0 4\n", "")
        self.check(params.replace("ibrav=0", "ibrav=4, A=3, C=6"))
        for value in ["4, A=3", "8, celldm(1)=3, celldm(3)=2", "5, A=2, cosAB=-0.5",
                      "6, A=3, celldm(3)=2", "14, A=3,B=5,C=8, cosAB=-0.9,cosAC=0.9,cosBC=0.9"]:
            self.check(params.replace("ibrav=0", "ibrav="+value), code=1)

    def test_misplaced_calculation(self):
        data = SCF.replace("calculation='scf',", "").replace("&system", "&system calculation='nscf',")
        self.assertIn("&CONTROL", self.check(data, code=1)["issues"][0])

    def test_upf_and_soc(self):
        upf = '<UPF><PP_HEADER element="C" functional="PBE" pseudo_type="NC" ' \
              'has_so="T" z_valence="4.0D0"/><PP_MESH/></UPF>'
        self.put("C.upf", upf)
        data = SCF.replace("ibrav", "noncolin=.true., lspinorb=.true., ibrav")
        info = self.check(data, "--upf-dir", ".")["card"]["species"]["C"]["header"]
        self.assertEqual(info["z_valence"], 4)
        self.assertEqual(len(info["sha256"]), 64)
        self.put("C.upf", upf.replace('has_so="T"', 'has_so="F"'))
        self.check(data, "--upf-dir", ".", code=1)
        self.check(SCF.replace("C.upf", "../C.upf"), "--upf-dir", ".", code=1)
        self.put("C.upf", upf.replace('element="C"', 'element="O"'))
        self.check(SCF, "--upf-dir", ".", code=1)

    def test_bad_cards(self):
        for old, new in [("nat=1", "nat=2"), ("ntyp=1", "ntyp=2"),
                         ("2 0 0", "0 0 4"), ("angstrom", "ev"), ("ibrav=0", "ibrav=1"),
                         ("ibrav=0", "ibrav=0, lspinorb=.true."),
                         ("ibrav=0", "ibrav=0, occupations='smearing'"),
                         ("scf", "vc-relax")]:
            with self.subTest(new=new):
                self.check(SCF.replace(old, new), code=1)

    def test_version_and_sampling(self):
        self.check(SCF + "HUBBARD (ortho-atomic)\nU C-2p 2.0\n", code=1)
        self.check(SCF.replace("ibrav", "lda_plus_u=.true., Hubbard_U(1)=5, ibrav"),
                   "--version", "modern", code=1)
        grid = SCF.replace("automatic\n4 4 4 0 0 0", "crystal\n1\n0 0 0 1")
        self.check(grid.replace("ibrav", "occupations='tetrahedra', ibrav"), code=1)
        self.check(grid.replace("0 0 0 1", "0 0 0 0"), code=1)
        self.check(grid.replace("0 0 0 1", "0 0 0 0").replace("'scf'", "'bands'"))

    def test_invalid_numeric_and_grammar(self):
        for old, new in [("ecutwfc=40", "ecutwfc=NaN"), ("4 4 4", "4.2 4 4"),
                         ("ecutwfc=40", "ecutwfc=40 eV"), ("nat=1", "nat=1, nat=2"),
                         ("C 0 0 0", "O 0 0 0"), ("'scf'", "'scf")]:
            with self.subTest(new=new):
                self.check(SCF.replace(old, new), code=2)


class Logs(Sandbox):
    def parse(self, log, stage="scf", code=0):
        return self.cli("parse_qe", self.put("test.out", log), "--stage", stage, code=code)

    def test_scf(self):
        report = self.parse(LOG)
        self.assertFalse(report["scientific_release"])
        self.assertEqual(report["values"]["energy_Ry"], -10)
        self.assertAlmostEqual(report["values"]["sampled_gap_eV"], 1.6)
        self.assertIn("total energy", LOG.splitlines()[report["lines"]["energy_Ry"]-1])

    def test_incomplete_or_failed(self):
        for data in [LOG.replace("JOB DONE.", ""), LOG.replace("been achieved", "NOT been achieved"),
                     LOG + LOG[:120], LOG + "iteration # 1\n", LOG + "Error in routine abc\n",
                     LOG.replace("JOB DONE.", "iteration #  1  ecut= 40.00\nJOB DONE."),
                     LOG.replace("-1.00000D+01", "NaN")]:
            with self.subTest(tail=data[-35:]):
                self.parse(data, code=1)
        self.parse("JOB DONE.", code=2)
        self.parse(LOG, "nscf", code=1)
        self.parse(LOG, "ph", code=2)

    def test_relax(self):
        text = LOG.replace("JOB DONE.", """Forces acting on atoms (cartesian axes, Ry/au):
atom 1 type 1 force = 0.004 -0.003 0.000
Total force = 0.005
total stress (Ry/bohr**3) (kbar) P= -1.0
0 0 0 -1 0 0
0 0 0 0 -1 0
0 0 0 0 0 -1
bfgs converged in 4 scf cycles
Begin final coordinates
CELL_PARAMETERS (angstrom)
2 0 0
0 3 0
0 0 4
ATOMIC_POSITIONS (crystal)
C 0 0 0
End final coordinates
JOB DONE.""")
        v = self.parse(text, "vc-relax")["values"]
        self.assertEqual(v["max_abs_force_component_Ry_bohr"], .004)
        self.assertEqual(v["stress_kbar"][2][2], -1)
        self.parse(text.replace("bfgs converged", "stopped"), "vc-relax", 1)
        self.parse(text, "relax", 1)
        self.assertEqual(v["final_geometry"]["atomic_positions"]["rows"], [["C", 0, 0, 0]])
        for missing in ("C 0 0 0", "2 0 0\n0 3 0\n0 0 4", "0 0 0 0 0 -1", "End final coordinates"):
            self.parse(text.replace(missing, ""), "vc-relax", 1)
        self.parse(text.replace("0 3 0", "2 0 0"), "vc-relax", 1)
        fixed = text.replace("CELL_PARAMETERS (angstrom)\n2 0 0\n0 3 0\n0 0 4\n", "")
        self.parse(fixed, "relax")
        second_scf = "iteration #" + LOG.split("iteration #")[1].split("JOB DONE.")[0]
        result = self.parse(text.replace("bfgs converged", second_scf + "bfgs converged"),
                            "vc-relax", 1)
        self.assertNotIn("max_abs_force_component_Ry_bohr", result["values"])
        self.assertNotIn("stress_kbar", result["values"])

    def test_other_programs(self):
        ph = "Program PHONON v.7.0 starts\nConvergence has been achieved\nJOB DONE."
        self.parse(ph, "ph")
        self.parse(ph.replace("Convergence", "No"), "ph", 1)
        epw = "Program EPW v.5.4.1 starts\nTotal program execution\nEPW : 1s CPU 2s WALL\n"
        result = self.parse(epw, "epw")
        self.assertFalse(result["scientific_release"])
        self.parse(epw + "Program EPW v.5.4.1 starts\n", "epw", 1)
        self.parse(epw.replace("Total program execution", "JOB DONE."), "epw", 1)
        self.parse(epw + "Iteration number: 20\nMax error 0.26\n", "epw", 1)
        self.parse(epw + " 0.48E-03 Max error\n", "epw", 1)
        self.parse(epw + "The iteration reached the maximum but did not converge.", "epw", 1)


class Scan(Sandbox):
    def points(self):
        args = ["--axis", "cutoff", "--tol-mev-atom", "0.5"]
        for i, e in enumerate(("-10.00000", "-10.00002", "-10.00003")):
            cutoff = str(40 + 5*i)
            args += ["--point", self.put(f"{i}.in", SCF.replace("=40", "="+cutoff)),
                     self.put(f"{i}.out", LOG.replace("= 40.00", "= "+cutoff+".00").replace("-1.00000D+01", e))]
        return args

    def test_plateau(self):
        args = self.points()
        report = self.cli("qe_convergence", *args)
        self.assertAlmostEqual(report["last_three_span_meV_atom"], 0.40817, places=4)
        self.assertIsNone(self.cli("qe_convergence", *args[:-3], code=1)["energy_plateau"])
        args[3] = "0.4"
        self.assertFalse(self.cli("qe_convergence", *args, code=1)["energy_plateau"])

    def test_broken_series(self):
        for invalid in [LOG.replace("JOB DONE.", ""), LOG.replace("= 1\n", "= 9\n"), LOG]:
            args = self.points()
            self.put("1.out", invalid)
            report = self.cli("qe_convergence", *args, code=1)
            self.assertIn(2, report["failed_points"])
            self.assertIsNone(report["energy_plateau"])
            self.assertNotIn("delta_meV_atom", report["points"][2])
        args = self.points()
        self.put("2.in", SCF.replace("=40", "=50").replace("2 0 0", "5 0 0"))
        self.cli("qe_convergence", *args, code=1)

    def test_k_and_rho(self):
        for axis in ("k", "ecutrho"):
            args = ["--axis", axis, "--tol-mev-atom", "0.5"]
            for i in range(3):
                if axis == "k":
                    inp = SCF.replace("4 4 4", f"{4+i} 4 4")
                    out = LOG.replace("points= 10", f"points= {10+i}")
                else:
                    inp = SCF.replace("240", str(240+20*i))
                    out = LOG.replace("240.00", f"{240+20*i}.00")
                args += ["--point", self.put(f"{i}.in", inp), self.put(f"{i}.out", out)]
            result = self.cli("qe_convergence", *args)
            self.assertEqual(result["last_three_span_meV_atom"], 0)
            if axis == "k":
                self.put("2.in", inp.replace("6 4 4 0", "6 4 4 1"))
                self.cli("qe_convergence", *args, code=1)

    def test_wrong_meta_does_not_make_plateau(self):
        for trial in ("k_count", "nbnd", "upf"):
            args = self.points()
            for i in range(3):
                p, q = args[5 + i*3:7 + i*3]
                inp, out = p.read_text("utf-8"), q.read_text("utf-8")
                if trial == "k_count" and i == 1:
                    out = out.replace("points= 10", "points= 5")
                elif trial == "nbnd":
                    inp = inp.replace("ibrav", "nbnd=3, ibrav")
                    if i == 1:
                        out = out.replace("states= 3", "states= 2")
                elif trial == "upf":
                    out = out.replace("iteration #", "PseudoPot. # 1 for C read from file:\n"
                                      "C.upf\nMD5 check sum: " + "f"*32 + "\niteration #")
                self.put(p.name, inp)
                self.put(q.name, out)
            if trial == "upf":
                self.put("C.upf", '<UPF><PP_HEADER element="C" functional="PBE" '
                         'pseudo_type="NC" z_valence="4"/><PP_MESH/></UPF>')
                args += ["--upf-dir", "."]
            report = self.cli("qe_convergence", *args, code=1)
            self.assertIsNone(report["energy_plateau"])
            self.assertIn(2, report["failed_points"])
