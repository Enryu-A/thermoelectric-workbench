"""独立于实际材料的全网格和窗口约束。"""
from test_qe import LOG, SCF, Sandbox

NSCF = SCF.replace("'scf'", "'nscf'").replace("ibrav", "nbnd=3, ibrav").replace(
    "automatic\n4 4 4 0 0 0", "crystal\n2\n0 0 0 0.5\n0.5 0 0 0.5")
PH = """test
&inputph
prefix='sample' outdir='./temp!a/' ldisp=.true. epsil=.true.
nq1=1 nq2=1 nq3=1 fildvscf='dv' fildyn='a.dyn.xml'
/
"""
EPW = """--
&inputepw prefix='sample', outdir='./temp!a',
  nk1=2 nk2=1 nk3=1 nq1=1 nq2=1 nq3=1
  nbndsub=2, bands_skipped='exclude_bands = 1-1'
  dis_froz_min=-1.0 dis_froz_max=1 dis_win_max=2,
  degaussw=0.02 fsthick=0.2
  proj(1)='C:l=0;l=1'
/
"""
NSLOG = LOG.split("iteration #")[0].replace("points= 10", "points= 2") + """
cryst. coord.
k( 1) = ( 0.0 0.0 0.0), wk = 1.0
k( 2) = ( 0.5 0.0 0.0), wk = 1.0
End of band structure calculation
JOB DONE.
"""


class Precheck(Sandbox):
    def check(self, scf=SCF, nscf=NSCF, ph=PH, epw=EPW, log=NSLOG, code=1, scf_log=LOG,
              ph_log=None, upf=None):
        extra = ["--ph-out", self.put("ph.out", ph_log)] if ph_log else []
        if upf:
            self.put("C.upf", upf)
            extra += ["--upf-dir", "."]
        return self.cli("check_qe_epw", "--scf", self.put("scf", scf),
                        "--nscf", self.put("nscf", nscf), "--ph", self.put("ph", ph),
                        "--epw", self.put("epw", epw), "--scf-out", self.put("s.out", scf_log), *extra,
                        "--nscf-out", self.put("n.out", log), code=code)

    def test_different_integration_mesh(self):
        r = self.check(code=0)
        self.assertEqual(r["scf_sampling"]["grid"], [4, 4, 4])
        self.assertEqual(r["nk"], [2, 1, 1])
        self.assertEqual(r["nq"], [1, 1, 1])
        self.assertFalse(r["scientific_release"])
        self.assertEqual(r["window"]["excluded"], 1)
        self.assertTrue(r["warnings"])

    def test_grid_failure(self):
        for replacement in ("1.0 0 0 0.5", "0.25 0 0 0.5", "0.5 0 0 0.4"):
            with self.subTest(replacement=replacement):
                self.check(nscf=NSCF.replace("0.5 0 0 0.5", replacement))
        self.check(log=NSLOG.replace("0.5", "0.25"))
        self.check(ph=PH.replace("nq1=1", "nq1=2"))
        self.check(ph=PH.replace("nq1=1", "nq1=3"), epw=EPW.replace("nq1=1", "nq1=3"))
        self.check(log=NSLOG.replace("points= 2", "points= 1"))

    def test_epw_raw_coordinates_before_periodic_folding(self):
        for x in ("-0.5", "1.5"):
            raw = NSCF.replace("0.5 0 0 0.5", f"{x} 0 0 0.5")
            self.assertIn("BUG-007", str(self.check(nscf=raw)["issues"]))
            self.assertIn("BUG-007", str(self.check(log=NSLOG.replace("0.5", x))["issues"]))
        for x in ("1", "-1d-12"):
            self.assertIn("BUG-007", str(self.check(nscf=NSCF.replace(
                "\n0 0 0 0.5", f"\n{x} 0 0 0.5"))["issues"]))
        # 普通 QE 的晶体坐标不受 EPW 接口限制。
        ordinary = NSCF.replace("0.5 0 0 0.5", "-0.5 0 0 0.5")
        self.assertTrue(self.cli("check_qe_input", self.put("pw.in", ordinary), code=0)["ok"])

    def test_windows(self):
        for x, y in [("nbndsub=2", "nbndsub=3"), ("1-1", "1-2"),
                     ("dis_win_max=2", "dis_win_max=0"), ("dis_froz_min=-1", "dis_froz_min=2"),
                     ("fsthick=0.2", "fsthick=0.08"), ("proj(1)", "dis_win_min=0 proj(1)")]:
            with self.subTest(field=x):
                self.check(epw=EPW.replace(x, y))

    def test_incompatible_stages(self):
        self.check(nscf=NSCF.replace("C.upf", "C2.upf"))
        self.check(nscf=NSCF.replace("C 0 0 0", "C 0 0 0.1"))
        self.check(ph=PH.replace("sample", "other"))
        self.check(ph=PH.replace("fildvscf='dv'", ""))
        self.check(epw=EPW.replace("temp!a", "temp-b"))
        self.check(scf=SCF.replace("ibrav", "occupations='smearing',degauss=0.01,ibrav"))
        self.check(log=NSLOG + NSLOG)

    def pair(self, overrides="", code=0, log=None):
        nxt = EPW.replace("proj(1)", "epwread=.true. epwwrite=.false. scattering=.true. "
                          "elph=.true. carrier=.true. ncarrier=-1d18 nstemp=3 temps=300 500 "
                          + overrides + " proj(1)")
        extra = ["--epw2-out", self.put("epw2.out", log)] if log else []
        return self.cli("check_qe_epw", "--scf", self.put("s", SCF), "--nscf", self.put("n", NSCF),
                        "--ph", self.put("ph", PH), "--epw", self.put("first", EPW),
                        "--epw2", self.put("second", nxt), *extra, code=code)

    def test_fine_mesh_branch(self):
        mesh = "nkf1=8 nkf2=8 nkf3=8 nqf1=8 nqf2=8 nqf3=8"
        r = self.pair(mesh + " iterative_bte=.true.")
        self.assertEqual(r["epw2"]["channel"], "hole")
        self.assertEqual(r["epw2"]["temperatures_K"], [300, 400, 500])
        self.assertTrue(r["coverage"]["epw_pair"])
        unequal = mesh.replace("nqf2=8", "nqf2=12")
        self.pair(unequal + " iterative_bte=.true.", 1)
        self.pair(unequal + " iterative_bte=.false.")
        self.pair("iterative_bte=.true.", 1)
        self.pair("band_plot=.true.", 1)
        self.pair("efermi_read=.true.", 1)
        self.pair("wannierize=.true.", 1)
        self.pair("epbread=.true.", 1)

    def test_grid_echo(self):
        mesh = "nkf1=8 nkf2=8 nkf3=8 nqf1=8 nqf2=8 nqf3=8"
        log = ("Program EPW v.5.4.1 starts\nUsing uniform k-mesh:   8 8 8\n"
               "Fermi Surface thickness = 0.2 eV\nTotal program execution\nEPW : 1s CPU 1s WALL\n")
        result = self.pair(mesh, log=log)
        self.assertEqual(result["outputs"]["epw2"]["values"]["nkf"], [8]*3)
        self.pair(mesh, 1, log=log.replace("8 8 8", "8 4 8"))
        self.pair(mesh, 1, log=log.replace("0.2 eV", "0.5 eV"))
        self.pair(mesh, 1, log=log + "The iteration reached the maximum but did not converge.")

    def test_ph_range_and_echo(self):
        out = ("Program PHONON v.7.0 starts\nDynamical matrices for ( 1, 1, 1) uniform grid of q-points\n"
               "Convergence has been achieved\nJOB DONE.\n")
        self.assertEqual(self.check(ph_log=out, code=0)["outputs"]["ph"]["q_grid"], [1, 1, 1])
        self.check(ph_log=out.replace("1, 1, 1", "1, 1, 2"))
        for bad in ("tr2_ph=-1d-14", "start_q=2 last_q=4", "start_q=2 last_q=1"):
            self.check(ph=PH.replace("ldisp", bad + " ldisp"))

    def test_input_echo_mismatch(self):
        self.check(scf_log=LOG.replace("points= 10", "points= 800"))
        self.check(scf_log=LOG + "unit-cell volume = 843.54 (a.u.)^3\n",
                   log=NSLOG + "unit-cell volume = 525.44 (a.u.)^3\n")
        import hashlib
        upf = ('<UPF><PP_HEADER element="C" functional="PBE" '
               'pseudo_type="NC" z_valence="4"/><PP_MESH/></UPF>\n')
        md5 = hashlib.md5(upf.encode(), usedforsecurity=False).hexdigest()
        meta = "PseudoPot. # 1 for C read from file:\n./C.upf\nMD5 check sum: " + md5 + "\n"
        for text, code in [(meta, 0), (meta.replace("C.upf", "Z.upf"), 1),
                           (meta.replace(md5, "f"*32), 1)]:
            self.check(scf_log=LOG.replace("JOB DONE.", text + "JOB DONE."),
                       log=NSLOG.replace("JOB DONE.", text + "JOB DONE."), upf=upf, code=code)

    def test_two_channels_and_temperature_echo(self):
        head = "Temp [K] Fermi [eV] Hole density [cm^-3] Hole mobility [cm^2/Vs]\n"
        log = ("Program EPW v.5.4.1 starts\nTemperature 300.000 K\nTemperature 400.000 K\n"
               "Temperature 500.000 K\n" + head + "Total program execution\nEPW : 1s CPU 1s WALL\n")
        self.pair(log=log)
        self.pair(log=log.replace("400.000", "401.000"), code=1)
        both = log.replace(head, head + head.replace("Hole", "Elec"))
        self.pair(log=both, code=1)
        r = self.pair("int_mob=.true.", log=both)
        self.assertEqual(r["epw2"]["channel"], "both")
        self.assertEqual(r["outputs"]["epw2"]["values"]["mobility_headers"], ["electron", "hole"])
        # Format B (prtmob, IBTE two-line header) must also be matched so wrong-carrier logs fail.
        prtmob_hole = ("Temp Fermi Hole density Population SR Hole mobility\n"
                       "[K] [eV] [cm^-3] [h per cell] [cm^2/Vs]\n")
        prtmob_elec = prtmob_hole.replace("Hole", "Electron").replace("[h ", "[e ")
        mesh = "nkf1=8 nkf2=8 nkf3=8 nqf1=8 nqf2=8 nqf3=8 iterative_bte=.true."
        ibte_log = log.replace(head, prtmob_hole)
        r_hole = self.pair(mesh, log=ibte_log)
        self.assertEqual(r_hole["outputs"]["epw2"]["values"]["mobility_headers"], ["hole"])
        self.pair(mesh, log=log.replace(head, prtmob_elec), code=1)
        r_both = self.pair(mesh + " int_mob=.true.", log=log.replace(head, prtmob_hole + prtmob_elec))
        self.assertEqual(r_both["outputs"]["epw2"]["values"]["mobility_headers"], ["electron", "hole"])
        # 2D Format A [cm^-2] is recognized; mismatched density/mobility headers are ignored.
        r_2d = self.pair(log=log.replace("[cm^-3]", "[cm^-2]"))
        self.assertEqual(r_2d["outputs"]["epw2"]["values"]["mobility_headers"], ["hole"])
        mismatched = log.replace("Hole mobility", "Electron mobility")
        r_bad = self.pair(log=mismatched, code=1)
        self.assertNotIn("mobility_headers", r_bad["outputs"]["epw2"]["values"])

    def test_plot_and_projection_constraints(self):
        for opts in ("band_plot=.true. nkf1=1 nkf2=1 nkf3=1",
                     "band_plot=.true. filkf='k' nkf1=2 nkf2=1 nkf3=1",
                     "scdm_proj=.true.", "scdm_proj=.true. auto_projections=.true.",
                     "etf_mem=4", "etf_mem=3", "etf_mem=2 lscreen=.true."):
            self.check(epw=EPW.replace("proj(1)", opts+" proj(1)"))
        self.check(epw=EPW.replace("proj(1)", "band_plot=.true. filqf='q' proj(1)"), code=0)
