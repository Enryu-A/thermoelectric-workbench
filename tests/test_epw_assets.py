"""Small self-contained checks of the PH/EPW XML handoff without external solvers."""
from pathlib import Path
import tempfile
import unittest

from tools import _inputs as core
from tools.teflow.epw_assets import _proof, _q_files, stage


class QeHandoff(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.ph = self.root / "ph"
        self.ph0 = self.ph / "out/_ph0"
        self.data = self.ph0 / "a.phsave"
        self.data.mkdir(parents=True)
        self.cfg = {"fildyn": "dyn.xml", "fildvscf": "dvscf"}
        self.control = (
            "<Root><Q_POINTS><NUMBER_OF_Q_POINTS>2</NUMBER_OF_Q_POINTS>"
            "<MESH_DIMENSIONS>2 1 1</MESH_DIMENSIONS>"
            '<UNITS_FOR_Q-POINT UNITS="2 pi / a"/>'
            "<Q-POINT_COORDINATES>0 0 0 0.5 0 0</Q-POINT_COORDINATES></Q_POINTS></Root>"
        )
        self.put(self.data / "control_ph.xml", self.control)
        self.put(self.ph / "dyn0", "2 1 1\n2\n0 0 0\n.5 0 0\n")
        for k, x in enumerate([0., .5], 1):
            self.put(self.data / f"patterns.{k}.xml", self.pattern(k))
            self.put(self.ph / f"dyn{k}.xml", self.dyn(x))
        self.put(self.ph0 / "a.dvscf1", "gamma")
        self.put(self.ph0 / "a.q_2/a.dvscf1", "second")
        self.put(self.data / "notes.xml", "not an input")

    def put(self, path, text):
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(text.encode())

    def pattern(self, k):
        return f"<Root><IRREPS_INFO><QPOINT_NUMBER>{k}</QPOINT_NUMBER></IRREPS_INFO></Root>"

    def dyn(self, x):
        return f"<Root><GEOMETRY_INFO><AT>1 0 0 0 1 0 0 0 1</AT></GEOMETRY_INFO><DYNAMICAL_MAT_.1><Q_POINT>{x} 0 0</Q_POINT></DYNAMICAL_MAT_.1></Root>"

    def files(self):
        return _q_files(self.ph, "a", self.cfg, [2, 1, 1])

    def test_q_layout_and_allowlist(self):
        count, files = self.files()
        self.assertEqual(count, 2)
        self.assertEqual(files["save/a.dvscf_q2"].read_bytes(), b"second")
        self.assertEqual(files["a.dyn0.xml"].name, "dyn0")
        self.assertEqual(files["save/a.dyn_q2.xml"].name, "dyn2.xml")
        self.assertNotIn("save/a.phsave/notes.xml", files)
        self.assertFalse((self.ph / "save").exists())

    def test_reject_inconsistent_or_ambiguous_q_data(self):
        cases = [(self.data / "control_ph.xml", self.control.replace("2 pi / a", "crystal")),
                 (self.data / "patterns.2.xml", self.pattern(1)),
                 (self.ph / "dyn2.xml", self.dyn(0.0)), (self.ph / "dyn2.xml", self.dyn("nan")),
                 (self.ph / "dyn0", "2 1 1\n3\n0 0 0\n"), (self.ph0 / "a.q_2/a.dvscf1", "")]
        for target, value in cases:
            original = target.read_bytes()
            self.put(target, value)
            with self.subTest(file=target.name), self.assertRaises(ValueError):
                self.files()
            target.write_bytes(original)
        self.put(self.ph0 / "a.q_2/a.dvscf2", "second pool")
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            self.files()

    def test_preserve_potential_hashes_and_reject_content_change(self):
        inputs = [self.root / name for name in ("scf", "ph", "nscf")]
        header = '<PP_HEADER pseudo_type="USPP" is_paw="false"/>\n'
        orig = header.encode()
        saved = orig.replace(b"\n", b"\r\n")
        assets = {"pseudo/A.upf": core.sha(orig)}
        for directory in inputs:
            self.put(directory / "pseudo/A.upf", header)
            self.put(directory / "out/a.save/A.upf", saved.decode())
        for name in ("data-file-schema.xml", "charge-density.dat"):
            relative = "out/a.save/" + name
            self.put(inputs[0] / relative, name)
            assets[relative] = core.sha(name.encode())
        wave = "out/a.save/wfc1.dat"
        for source in inputs[:2]:
            self.put(source / wave, "wave")
        assets[wave] = core.sha(b"wave")
        cards = [dict(prefix="a", species=[["A", 1., "A.upf"]], assets=assets.copy()) for _ in inputs]
        result = _proof(*inputs, cards, [{}, {}, {}])[0]
        self.assertFalse(result["equal_bytes"])
        self.assertTrue(result["equal_after_crlf"])
        self.assertNotEqual(result["original_sha256"], result["saved_sha256"])
        for key, bad in ((wave, "0"*64), ("out/a.save/wfc2.dat", core.sha(b"extra"))):
            cards[1]["assets"][key] = bad
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "wavefunction"):
                _proof(*inputs, cards, [{}, {}, {}])
            cards[1]["assets"] = assets.copy()
        self.put(inputs[1] / wave, "different")
        with self.assertRaisesRegex(ValueError, "wavefunction"):
            _proof(*inputs, cards, [{}, {}, {}])
        self.put(inputs[1] / wave, "wave")
        self.put(inputs[-1] / "out/a.save/A.upf", header + "altered")
        with self.assertRaisesRegex(ValueError, "different saved potential"):
            _proof(*inputs, cards, [{}, {}, {}])

    def test_phsave_rejects_extra_q_files(self):
        for name in ("patterns.12.xml", "dynmat.12.1.xml", "patterns.0.xml", "dynmat.2.99.xml"):
            item = self.data / name
            self.put(item, self.pattern(12))
            with self.subTest(file=name), self.assertRaisesRegex(ValueError, "phsave|representation"):
                self.files()
            item.unlink()

    def test_duplicate_q_even_when_index_control_and_xml_agree(self):
        for x, message in ((0., "duplicate"), (1., "duplicate"), (.45, "off-grid"), (-.5, "")):
            with self.subTest(x=x):
                self.put(self.data / "control_ph.xml", self.control.replace("0.5", str(x)))
                self.put(self.ph / "dyn0", f"2 1 1\n2\n0 0 0\n{x} 0 0\n")
                self.put(self.ph / "dyn2.xml", self.dyn(x))
                if message:
                    with self.assertRaisesRegex(ValueError, message):
                        self.files()
                else:
                    self.assertEqual(self.files()[0], 2)

    def test_destination_guard_before_writes(self):
        paths = [self.root / name for name in ("scf", "ph", "nscf")]
        for path in paths:
            path.mkdir(exist_ok=True)
        for dest in (paths[1] / "results", self.root, paths[0]):
            with self.assertRaisesRegex(ValueError, "fresh destination"):
                stage(*paths, self.root / "absent.json", dest)
        self.assertFalse((paths[1] / "results").exists())


if __name__ == "__main__":
    unittest.main()
