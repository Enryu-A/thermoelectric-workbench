"""Portable runner, evidence and transfer checks. No actual solvers or submissions."""
from argparse import Namespace
import csv
import json
import math
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import replay, flow
from tools._inputs import STAGES, file_hash
from tools.teflow import catalog, config, diagnostics, monitor, prepare, results
from tools.teflow.examples import model
from tools.teflow.phonopy_band import convert

SAMPLE = ROOT / "examples/mini"
SCRIPT = ROOT / ".dsh/skills/thermoelectric/scripts"


def records(path):
    with path.open(encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


class Cases(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="te flow ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.p = config.load(run_root=str(self.root/"runs"))

    def test_profiles_and_all_program_conventions(self):
        for scheduler in ("local", "pbs", "slurm"):
            profile = config.load(ROOT/f"config/{scheduler}.example.json")
            for stage in STAGES:
                with self.subTest(stage=stage, scheduler=scheduler):
                    script = prepare.script(stage, profile, "case")
                    self.assertNotIn("sbatch ", script)
                    self.assertNotIn("qsub ", script)
                    self.assertEqual(" -in " in script, STAGES[stage]["exe"].endswith(".x"))
                    self.assertEqual("#PBS" in script, scheduler == "pbs")
                    self.assertEqual("#SBATCH" in script, scheduler == "slurm")
                    self.assertIn("sha256sum -c payload.sha256", script)
                    self.assertEqual(catalog.pathway(stage)[-1],stage)
            if shutil.which("bash"):
                script = prepare.script("scf", profile, "case")
                subprocess.run(["bash","-n"], input=script, text=True, check=True)
        self.assertEqual(set(catalog.pathway("epw-ibte")), {"scf","epw-nscf","ph","epw-coarse","epw-ibte"})
        settings=dict(scheduler="pbs", ranks=8, nodes=2, threads=2, launcher=["mpirun","-np","{ranks}"],
                      queue="short", memory_mb=1024, pbs_style="select")
        script=prepare.script("scf",config.validate(settings),"job")
        self.assertIn("select=2:ncpus=8:mpiprocs=4:ompthreads=2:mem=1024mb",script)
        self.assertIn("mpirun -np 8 pw.x -in scf.in",script)
        with self.assertRaises(ValueError):
            prepare.script("scf",config.validate({"ranks":2}),"job")
        for bad in ({"queue":"q\nbad"}, {"ranks":True}, {"walltime":"1:00:65"}, {"refresh_seconds":1},
                    {"launcher":["mpirun","{bad}"]}, {"password":"no"}, {"environment":{"TOKEN":"no"}}):
            with self.assertRaises(ValueError):
                config.validate(bad)

    def test_input_binding_asset_tree_and_immutable_outputs(self):
        folder=self.root/"assets"
        (folder/"out/demo.save").mkdir(parents=True)
        for key in ("KPOINTS","POSCAR","POTCAR","out/demo.save/more.dat"):
            (folder/key).write_text("synthetic test",encoding="utf-8")
        card=prepare.bind(model("vasp-scf"),folder,trees=["out/demo.save"])
        self.assertIn("out/demo.save/more.dat",card["assets"])
        with self.assertRaises(ValueError):
            prepare.bind(card,folder,trees=[".."])
        run=prepare.prepare(card,self.p,"first",folder)
        self.assertTrue(run["asset_bytes_checked"])
        self.assertFalse(run["submitted"] or run["scientific_release"])
        with self.assertRaises(FileExistsError):
            prepare.prepare(card,self.p,"first",folder)
        (folder/"POSCAR").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            prepare.bind(card,folder)
        with self.assertRaises(ValueError):
            prepare.prepare(card,self.p,"second",folder)
        self.assertFalse((self.p["run_root"]/"second/run.sh").exists())

    @unittest.skipUnless(shutil.which("bash"), "Bash is needed to exercise a generated script")
    def test_bash_standin_local_pbs_slurm_and_exit_evidence(self):
        assets=self.root/"inputs"
        assets.mkdir()
        for key in ("KPOINTS","POSCAR","POTCAR"):
            (assets/key).write_bytes(b"Synthetic placeholder only")
        card=prepare.bind(model("vasp-scf"),assets)
        for scheduler, code in (("local",0),("pbs",7),("slurm",0)):
            # Invoke a harmless Bash stand-in from a temporary directory, never a scheduler.
            settings=self.p | dict(scheduler=scheduler,launcher=["bash","-c",'echo "$NOTE $OMP_NUM_THREADS"; exit '+str(code)],
                                   environment={"NOTE":"test $HOME"}, threads=2)
            path=Path(prepare.prepare(card,settings,scheduler,assets)["directory"])
            def launch():
                return subprocess.run(["bash","-c",'export PBS_O_WORKDIR="$PWD" SLURM_SUBMIT_DIR="$PWD"; bash run.sh'],
                                      cwd=path,capture_output=True,encoding="utf-8",timeout=15)
            run=launch()
            self.assertEqual(run.returncode,code,run.stdout+run.stderr)
            self.assertEqual((path/"run.status").read_text().strip(),str(code))
            self.assertEqual((path/"run.log").read_text().strip(),"test $HOME 2")
            if scheduler=="local":
                rows=monitor.snapshot(self.p | {"jobs":[dict(id="local",workdir=str(path))]})["jobs"]
                self.assertEqual(rows[0]["state"],"completed")
                self.assertFalse(rows[0]["log"]["end_marker"])
            self.assertNotEqual(launch().returncode,0)
            self.assertEqual((path/"run.status").read_text().strip(),str(code))

    def test_sweep_directions_and_missing_points(self):
        for stage,axis in (("scf","k"),("ph","q"),("epw-serta","nkf"),("epw-ibte","nqf"),
                           ("shengbte","ngrid"),("vasp-scf","ENCUT")):
            rows=list(prepare.variants(model(stage),axis,[4,6]))
            self.assertNotEqual(rows[0],rows[1])
        with self.assertRaises(ValueError):
            list(prepare.variants(model("bands"),"k",[2,4]))
        prepare.sweep(model("scf"),self.p,"scan","ecutwfc",[35,40])
        path=self.p["run_root"]/"scan"
        text=(SAMPLE/"scf.txt").read_text(encoding="utf-8").format(cutoff=40,energy=-10)
        (path/"point-001/run.log").write_text(text,encoding="utf-8")
        output=self.root/"convergence.csv"
        self.assertFalse(results.collect(path,output)["ok"])
        self.assertEqual([r["status"] for r in records(output)],["missing","missing"])

    def test_scientific_limits_and_mismatched_temperature(self):
        kl=SAMPLE/"BTE.KappaTensorVsT_CONV"
        self.assertFalse(diagnostics.inspect("shengbte",kl,9)["ok"])
        self.assertTrue(diagnostics.inspect("shengbte",kl,10)["ok"])
        with self.assertRaises(ValueError):
            diagnostics.inspect("shengbte",SAMPLE/"tau.csv",10)
        args=Namespace(source=ROOT/"examples/trace.txt",conv=kl,tau=self.root/"tau.csv",carrier="n",material="X",
                       model="M",maxiter=10,output=self.root/"transport.csv",positive_means="p",volume_a3=100)
        args.tau.write_text("T_K,carrier,tau_fs,evidence\n501,n,10,synthetic\n",encoding="utf-8")
        with self.assertRaises(ValueError):
            results.combine(args)
        self.assertFalse(args.output.exists())
        args.tau.write_text("T_K,mu_e_cm2Vs,mu_h_cm2Vs,tau_e_fs,tau_h_fs\n500,10,20,10,20\n",encoding="utf-8")
        results.combine(args)
        point=records(args.output)[1]
        self.assertEqual(point["tau_kind"],"DP")
        self.assertAlmostEqual(float(point["ZT"]),1)
        self.assertEqual(float(point["n_cm3"]),1e19)
        table=self.root/"OUTCAR"
        text="vasp.6.4\n ENCUT = 420.0 eV\naborting loop because EDIFF is reached\n free energy TOTEN = -1D+01 eV\n"
        table.write_text(text+"General timing and accounting informations for this job:\n",encoding="utf-8")
        v=diagnostics.inspect("vasp-scf",table)
        self.assertTrue(v["ok"])
        self.assertEqual(v["values"]["free_energy_eV"],-10)
        self.assertFalse(diagnostics.inspect("vasp-relax",table)["ok"])
        table.write_text(text+"vasp.6.4\nfree energy TOTEN = -3 eV",encoding="utf-8")
        self.assertFalse(diagnostics.inspect("vasp-scf",table)["ok"])
        self.assertFalse(v["scientific_release"])

    def test_vasp_to_workbench(self):
        source=self.root/"bands"
        header="2 2 1 1\nfixture\n0\n0\nfixture\n4 5 2\n"
        points="\n".join(f"{i/100} 0 0 1\n1 -1 1\n2 {i*i/100} 0" for i in range(-2, 3))
        source.write_text(header+points,encoding="utf-8")
        args=Namespace(source=source,output=self.root/"mass.csv",band=2,cell=ROOT/"examples/cubic.vasp",
                       first=1,last=5,center=3,direction="xx",material="X",model="M",carrier="n")
        results.mass(args)
        series=records(args.output)
        self.assertAlmostEqual(float(series[0]["k_invA"]),-math.pi*.01)
        self.assertEqual(series[2]["carrier"],"n")
        args.output=self.root/"bands.csv"
        args.first,args.last,args.zero_ev,args.break_before=1,2,-1,[4]
        results.vasp_bands(args)
        bands=records(args.output)
        self.assertEqual(len(bands),10)
        self.assertEqual(bands[3]["break_before"],"1")
        self.assertEqual(float(bands[0]["y"]),0)
        source.write_text("header\n"*5+"3 -1 2 1 1\n-1 1 2 3 4\n3 5 6 7 8\n",encoding="utf-8")
        args.output=self.root/"dos.csv"
        args.reference="fermi"
        results.vasp_dos(args)
        dos=records(args.output)
        self.assertEqual([float(r["x"]) for r in dos],[-2,2,-2,2])
        self.assertEqual(dos[-1]["series"],"down")
        self.assertEqual(float(dos[-1]["y"]),6)

    def test_phonopy_segment_evidence(self):
        dest=self.root/"plot.csv"
        report=convert(SAMPLE/"band.yaml",dest,"THz","relative")
        self.assertEqual(report["negative_samples"],1)
        self.assertEqual(report["minimum"],-.02)
        self.assertEqual(sum(int(r["break_before"]) for r in records(dest)),3)

    def test_legacy_kappa_and_born_failures(self):
        api=runpy.run_path(str(SCRIPT/"collect_kappa.py"))
        self.assertEqual(api["pick_T"]([(300,1)],301),(None,False))
        table=self.root/"BTE.KappaTensorVsT_CONV"
        table.write_text("500 1D0 0 0 0 2 0 0 0 3 6\n",encoding="utf-8")
        self.assertEqual(api["read_kappa"](table)[0][-1],2)
        table.write_text("500 1 0 0 0 2 0 0 0 3\n",encoding="utf-8")
        with self.assertRaises(ValueError):
            api["read_kappa"](table)
        born=self.root/"BORN"
        born.write_text("default\n"+"1 "*19,encoding="utf-8")
        with self.assertRaises(SystemExit):
            runpy.run_path(str(SCRIPT/"make_control.py"))["read_born"](born,1)

    def test_modal_accumulation_and_rta(self):
        from tools.teflow.kappa_modes import cumulative
        table = SAMPLE / "thermal_conductivity_freq.dat"
        reference = SAMPLE / "BTE.KappaTensorVsT_RTA"
        dest = self.root / "plot.csv"
        summary = cumulative(table, dest, reference, 500, 1e-5)
        self.assertEqual((summary["modes"], summary["frequencies"]), (4, 3))
        self.assertEqual([float(r["y"]) for r in records(dest)[:3]], [.1, .6, 1.])
        for temp, path in [(400,reference), (500,SAMPLE/"BTE.KappaTensorVsT_CONV")]:
            with self.assertRaises(ValueError):
                cumulative(table, self.root/"bad.csv", path, temp, 1e-5)
        wrong = self.root / reference.name
        wrong.write_text("500 1.2 0 0 0 1.2 0 0 0 1.2\n",encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "xx sum"):
            cumulative(table, self.root/"bad.csv", wrong, 500, 1e-5)
        self.assertFalse((self.root/"bad.csv").exists())

    def test_recorded_inputs_and_outputs(self):
        from tools.teflow.records import record
        from tools.research_lab.site import build
        assets = self.root / "assets"
        assets.mkdir()
        for name in ("POTCAR", "POSCAR", "KPOINTS"):
            (assets / name).write_text("not a real asset", encoding="utf-8")
        card = prepare.bind(model("vasp-scf"), assets)
        prepare.sweep(card, self.p, "vasp", "ENCUT", [350, 400], assets)
        run = self.p["run_root"] / "vasp/point-001"
        self.assertEqual((run/"POTCAR").read_bytes(), b"not a real asset")
        (run/"OUTCAR").write_text("vasp.6.4.0\n ENCUT = 350 eV\n", encoding="utf-8")
        (run/"run.status").write_text("2\n", encoding="ascii")
        sheng = model("shengbte")
        sheng["groups"]["parameters"]["maxiter"] = 50
        prepare.prepare(sheng, self.p, "lattice")
        kappa = self.p["run_root"] / "lattice"
        shutil.copyfile(SAMPLE/"BTE.KappaTensorVsT_CONV", kappa/"BTE.KappaTensorVsT_CONV")
        archive = self.root / "archive"
        out = record([run, kappa], archive, "Sample", "method", "test")
        self.assertFalse(out["runs"][0]["parser_ok"])
        self.assertEqual(out["runs"][0]["exit"], 2)
        self.assertTrue(out["runs"][1]["parser_ok"])
        self.assertFalse(list(archive.rglob("POTCAR")))
        self.assertFalse(list(archive.rglob("OUTCAR")))
        lab = build(root=archive)
        self.assertEqual(lab["issues"], [])
        by_stage = {r["params"]["stage"]: r["params"] for r in lab["tasks"][0]["runs"]}
        for layer in ["plan", "input"]:
            self.assertEqual(by_stage["vasp-scf"][layer]["encut"], 350)
            self.assertEqual(by_stage["shengbte"][layer]["ngrid(:)"], "2×2×2")
        with self.assertRaises(ValueError):
            record([run], archive, "Sample", "method", "test")
        (run/"INCAR").write_text("ENCUT = 900\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            record([run], archive, "Sample", "method", "edited")
        sheng["groups"]["flags"]["convergence"] = "false"
        with self.assertRaises(ValueError):
            prepare.prepare(sheng, self.p, "bad")

    def test_replay(self):
        dest=self.root/"fixture"
        page=replay.replay(dest)
        self.assertIn("connect-src 'none'",page.read_text(encoding="utf-8"))
        rows=records(dest/"analysis/transport.csv")
        point=rows[1]
        self.assertAlmostEqual(float(point["n_cm3"])/1e19,1.80800285456,places=8)
        self.assertAlmostEqual(float(point["ke_open_WmK"]),.8)
        self.assertAlmostEqual(float(point["ZT"]),1)
        self.assertEqual([float(r["value"]) for r in records(dest/"analysis/convergence.csv")],[-10,-10.005,-10.0052])
        manifest=config.read_json(dest/"evidence.json")
        self.assertFalse(manifest["solver_executed"] or manifest["submitted"])
        for file, digest in manifest["sha256"].items():
            self.assertEqual(file_hash(dest/file),digest)
        with self.assertRaises(FileExistsError):
            replay.replay(dest)
