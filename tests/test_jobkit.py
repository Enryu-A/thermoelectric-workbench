"""Exercise all 27 candidate formats with synthetic cards and no external codes."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import jobkit
from tools._inputs import STAGES, skeleton, verify

from tools.teflow.examples import DIGEST, example, model


class InputTests(unittest.TestCase):
    def test_q2r_qe_xml_names_and_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            files = {"si.dyn0":b"2 2 2\n2\n", "si.dyn1.xml":b"one", "si.dyn2.xml":b"two"}
            card = model("q2r")
            card["groups"]["input"]["fildyn"] = "si.dyn.xml"
            card["assets"] = {k:hashlib.sha256(v).hexdigest() for k,v in files.items()}
            for k,v in files.items():
                (folder/k).write_bytes(v)
            for complete in (True, False):
                if not complete:
                    del card["assets"]["si.dyn2.xml"]
                prepared, result = jobkit.plan(json.dumps(card))
                for k,v in prepared.items():
                    (folder/k).write_bytes(v)
                if complete:
                    self.assertTrue(verify(folder, prepared, result, folder)["asset_bytes_checked"])
                else:
                    with self.assertRaisesRegex(ValueError, "动力学矩阵"):
                        verify(folder, prepared, result, folder)
            del card["assets"]["si.dyn0"]
            with self.assertRaisesRegex(ValueError,"索引"):
                jobkit.plan(json.dumps(card))

    def test_all_stages_render_and_verify_without_jobs(self):
        self.assertEqual(len(STAGES), 27)
        with tempfile.TemporaryDirectory() as temp:
            for stage, spec in STAGES.items():
                with self.subTest(stage=stage):
                    self.assertEqual(skeleton(stage)["stage"], stage)
                    self.assertNotIn("job", skeleton(stage))
                    out = Path(temp) / stage
                    out.mkdir()
                    files, card = jobkit.plan(json.dumps(model(stage)))
                    self.assertEqual(set(files), {spec["input"], "params.json", "manifest.sha256", "payload.sha256"})
                    for key, content in files.items():
                        (out / key).write_bytes(content)
                    self.assertFalse(verify(out, files, card)["asset_bytes_checked"])
                    if stage == "epw-nscf":
                        kpts = files[spec["input"]].decode().split("K_POINTS crystal\n")[1].splitlines()
                        self.assertEqual(int(kpts[0]), 8)
                        self.assertTrue(all(0 <= float(x) < 1 for row in kpts[1:] for x in row.split()[:3]))
                    if stage == "epw-ibte":
                        self.assertIn(b"iterative_bte = .true.", files[spec["input"]])
                    if stage == "vasp-scf":
                        self.assertIn(b"NSW = 0", files["INCAR"])

    def test_rejects_bad_cards(self):
        bad = model("epw-nscf")
        bad["origin"] = "centered"
        vasp = model("vasp-bands")
        del vasp["assets"]["CHGCAR"]
        for obj in [bad, vasp, model("scf") | {"job": {}}, model("scf") | {"mesh": [1, 0, 1]}]:
            with self.assertRaises(ValueError):
                jobkit.plan(json.dumps(obj))
        for path in ("../X", "manifest.sha256", "pseudo/x.upf", "case.", "pseudo"):
            c = model("scf")
            c["assets"][path] = DIGEST
            with self.assertRaises(ValueError):
                jobkit.plan(json.dumps(c))
        with self.assertRaises(ValueError):
            jobkit.plan('{"stage":"ph","stage":"q2r"}')
        # ShengBTE temperature range: accept valid numeric range, reject bools/partial/inverted.
        sheng_ok = model("shengbte")
        sheng_ok["groups"]["parameters"] = {"t_min": 300, "t_max": 600, "t_step": 100, "scalebroad": 1}
        self.assertIn(b"t_min = 300", jobkit.plan(json.dumps(sheng_ok))[0]["CONTROL"])
        for params in ({"t_min": True, "t_max": True, "t_step": True, "scalebroad": 1},
                       {"t_min": 300, "t_max": 600, "scalebroad": 1},
                       {"t_min": 600, "t_max": 300, "t_step": 50, "scalebroad": 1},
                       {"t_min": 300, "t_max": 600, "t_step": 0, "scalebroad": 1}):
            bad_sheng = model("shengbte")
            bad_sheng["groups"]["parameters"] = params
            with self.subTest(params=params), self.assertRaises(ValueError):
                jobkit.plan(json.dumps(bad_sheng))
        # VASP INCAR: reject unquoted injection (# or =), bad EDIFFG, non-positive NEDOS/NFREE.
        relax_ok = model("vasp-relax")
        relax_ok["tags"]["EDIFFG"] = -0.01
        self.assertIn(b"EDIFFG = -0.01", jobkit.plan(json.dumps(relax_ok))[0]["INCAR"])
        for stage, key, val in (("vasp-scf", "PREC", "Accurate ENCUT = 100"),
                                ("vasp-scf", "PREC", "Accurate # comment"),
                                ("vasp-relax", "EDIFFG", True),
                                ("vasp-relax", "EDIFFG", 0),
                                ("vasp-dos", "NEDOS", 0),
                                ("vasp-elastic", "NFREE", -2)):
            bad_vasp = model(stage)
            bad_vasp["tags"][key] = val
            with self.subTest(stage=stage, key=key, val=val), self.assertRaises(ValueError):
                jobkit.plan(json.dumps(bad_vasp))
        # EPW windows, coarse mesh commensurability, bool fsthick, and QE smearing degauss.
        for stage, updates in (("epw-coarse", {"dis_win_max": 4, "dis_froz_max": 6}),
                               ("epw-coarse", {"dis_froz_min": 5, "dis_froz_max": 4}),
                               ("epw-coarse", {"dis_froz_max": True}),
                               ("epw-coarse", {"nk1": 3}),
                               ("epw-ibte", {"fsthick": True}),
                               ("epw-ibte", {"nk2": 3})):
            bad_epw = model(stage)
            bad_epw["groups"]["inputepw"].update(updates)
            with self.subTest(stage=stage, updates=updates), self.assertRaises(ValueError):
                jobkit.plan(json.dumps(bad_epw))
        bad_smear = model("scf")
        bad_smear["groups"]["system"].update(occupations="smearing", smearing="mv", degauss=0)
        with self.assertRaises(ValueError):
            jobkit.plan(json.dumps(bad_smear))

    def test_cli_and_immutable_candidates(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            def call(*args, rc=0):
                p = subprocess.run([sys.executable, "-B", "-X", "utf8", ROOT / "tools/jobkit.py", *args],
                                   cwd=root, capture_output=True, encoding="utf-8")
                self.assertEqual(p.returncode, rc, p.stderr)
                return p.stdout
            self.assertEqual(len(call("list", "--brief").splitlines()), 27)
            call("card", "ph", "card.json")
            call("card", "ph", "card.json", rc=1)
            card = example("vasp-scf.json")
            paths = root / "assets"
            paths.mkdir()
            for name in card["assets"]:
                target = paths / name
                target.write_bytes(b"synthetic placeholder only")
                card["assets"][name] = hashlib.sha256(target.read_bytes()).hexdigest()
            (root / "input.json").write_text(json.dumps(card), encoding="utf-8")
            args = ("input.json", "folder", "--assets", "assets")
            self.assertTrue(json.loads(call("build", *args))["asset_bytes_checked"])
            call("build", *args, rc=1)
            result = json.loads(call("check", *args))
            self.assertFalse(result["submitted"] or result["scientific_release"])
            (root / "folder/additional.txt").write_bytes(b"extra")
            call("check", *args, rc=1)
            call("build", "input.json", "other")
            (paths / "POSCAR").write_bytes(b"changed")
            call("check", "input.json", "other", "--assets", "assets", rc=1)
            # Failed build must clean up the newly created folder instead of leaving manifest.sha256 behind.
            call("build", "input.json", "failed_build", "--assets", "assets", rc=1)
            self.assertFalse((root / "failed_build").exists())
            (root / "other/INCAR").write_bytes(b"modified")
            call("check", "input.json", "other", rc=1)
            self.assertEqual((root / "other/INCAR").read_bytes(), b"modified")
