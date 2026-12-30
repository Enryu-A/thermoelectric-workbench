"""独立小算例，模拟 PWSCF 7.0 高详细度日志。"""
from test_qe import LOG, Sandbox


WARN = "c_bands:  1 eigenvalues not converged"
SCF = LOG.replace("End of self", f"Davidson diagonalization with overlap\n{WARN}\n"
                  "iteration #  2\nEnd of self")
TOTAL = """atom 1 type 1 force = -0.0  1.0D-7  -8.0D-8
atom 2 type 2 force =  0.0 -0.00000008  0.0"""
FORCES = f"""Forces acting on atoms (cartesian axes, Ry/au):

{TOTAL}
The non-local contrib.  to forces
atom 1 type 1 force = 1.1 2.3 4.0
atom 2 type 2 force = 7.0 6.0 5.0
The SCF correction term to forces
atom 1 type 1 force = 0.0 0.00000011 0.0
atom 2 type 2 force = 0.0 -0.00000011 0.0
Total force = 0.000000   Total SCF correction = 0.000000
SCF correction compared to forces is large: reduce conv_thr to get better values"""
RELAX = LOG.replace("atoms/cell = 1", "atoms/cell = 2\nnumber of atomic types = 2").replace(
    "JOB DONE.", f"""{FORCES}
bfgs converged in 4 scf cycles
Begin final coordinates
ATOMIC_POSITIONS (crystal)
C 0 0 0 1 0 1
O 0 0 0.5
End final coordinates
JOB DONE.""")


class ScfBlocks(Sandbox):
    def parse(self, text, stage="scf", code=0):
        return self.cli("parse_qe", self.put("pw.out", text), "--stage", stage, code=code)

    def test_recovered_in_same_cycle(self):
        text = LOG + SCF.replace(WARN, WARN + "\n" + WARN)
        report = self.parse(text)
        self.assertFalse(report["scientific_release"])
        warning = report["warnings"]["中间迭代本征值未收敛"]
        self.assertEqual(warning, {"count": 2, "last_line": text.splitlines().index(WARN) + 2})
        self.assertEqual(report["values"]["scf_iterations"], 9)

    def test_not_recovered(self):
        for text in (SCF.replace("iteration #  2", ""), SCF.replace(WARN, "other not converged"),
                     SCF.replace("been achieved", "NOT been achieved"),
                     SCF.replace("iteration #  2", "iteration #  1\niteration #  2"),
                     SCF.replace("iteration #  2", "iteration #  2\n" + WARN),
                     SCF.replace("JOB DONE.", WARN + "\nJOB DONE."),
                     SCF.replace("JOB DONE.", "maximum number of steps has been reached\nJOB DONE.")):
            with self.subTest(text=text):
                self.assertIn("未收敛", self.parse(text, code=1)["issues"])
        self.parse(SCF.replace("JOB DONE.", ""), code=1)
        self.parse(SCF.replace("End of self-consistent calculation", ""), code=1)

    def test_non_scf_still_fails(self):
        log = "Program PWSCF v.7.0 starts\nnumber of atoms/cell = 1\nnumber of k points= 1\n"
        log += f"{WARN}\nEnd of band structure calculation\nJOB DONE.\n"
        self.assertIn("未收敛", self.parse(log, "nscf", 1)["issues"])

    def test_total_and_free_component(self):
        report = self.parse(RELAX, "relax")
        self.assertIn("力的 SCF 修正较大", report["warnings"])
        self.assertEqual(report["values"]["max_abs_force_component_Ry_bohr"], 1e-7)
        self.assertEqual(report["values"]["max_abs_free_force_component_Ry_bohr"], 8e-8)
        line = report["lines"]["max_abs_force_component_Ry_bohr"]
        self.assertIn("Forces acting", RELAX.splitlines()[line-1])

    def test_bad_total_cannot_borrow_contributions(self):
        a, b = TOTAL.splitlines()
        for rows in ("", a, b, b+"\n"+a, TOTAL+"\n"+a, TOTAL.replace("type 2", "type 3"),
                     TOTAL.replace("atom 2", "atom 1"), TOTAL.rsplit(" ", 1)[0],
                     TOTAL + " 3", TOTAL.replace("1.0D-7", "*****")):
            with self.subTest(rows=rows):
                report = self.parse(RELAX.replace(TOTAL, rows), "relax", 1)
                self.assertNotIn("max_abs_force_component_Ry_bohr", report["values"])
                self.assertIn("缺少末轮完整原子力", report["issues"])
        self.parse(RELAX.replace(FORCES, FORCES + "\n" + FORCES), "relax", 1)
        self.parse(RELAX.replace(FORCES, ""), "relax", 1)
