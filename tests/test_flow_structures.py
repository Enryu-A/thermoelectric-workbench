"""Numerical checkpoints for a synthetic optimization and k point handoff."""
from pathlib import Path
import tempfile
import unittest

from tools import materials
from tools.teflow import config, prepare, structures
from tools.teflow.examples import model

ROOT = Path(__file__).resolve().parents[1]
FINAL = """Forces acting on atoms (cartesian axes, Ry/au):
atom 1 type 1 force = 0.00001 -0.00003 0.000
Total force = 0.000032
total stress (Ry/bohr**3) (kbar) P= -0.1
0 0 0 -0.1 0 0
0 0 0 0 -0.1 0
0 0 0 0 0 -0.1
bfgs converged in 4 scf cycles
Begin final coordinates
CELL_PARAMETERS (angstrom)
2 0 0
1 4 0
0 0 5
ATOMIC_POSITIONS (angstrom)
X 1 2 1
End final coordinates
JOB DONE."""


class Geometry(unittest.TestCase):
    def setUp(self):
        env = tempfile.TemporaryDirectory()
        self.addCleanup(env.cleanup)
        self.root = Path(env.name)

    def test_skew_vc_and_guards(self):
        p = config.load(run_root=str(self.root))
        prepare.prepare(model("vc-relax"), p, "relaxed")
        run = self.root / "relaxed"
        sample = (ROOT/"examples/mini/scf.txt").read_text(encoding="utf-8").format(cutoff=45, energy=-10)
        log = sample.replace("atoms/cell = 2", "atoms/cell = 1").replace("JOB DONE.", FINAL)
        (run/"run.log").write_text(log, encoding="utf-8")
        output = self.root/"cell.vasp"
        with self.assertRaises(ValueError):
            structures.relaxed(run, output)
        (run/"run.status").write_text("0\n", encoding="ascii")
        result = structures.relaxed(run, output)
        self.assertFalse(result["scientific_release"])
        lattice, tail = materials.poscar(output)
        self.assertEqual(lattice[1].tolist(), [1, 4, 0])
        self.assertEqual(list(map(float,tail[-1].split())), [.25, .5, .2])
        for old, new in (("X 1 2 1", "X 1 2 1 0 1 1"), ("X 1 2 1", "Y 1 2 1"),
                         ("bfgs converged", "stopped"), ("45 Ry", "44 Ry")):
            (run/"run.log").write_text(log.replace(old,new),encoding="utf-8")
            with self.subTest(new=new), self.assertRaises(ValueError):
                structures.relaxed(run, self.root/"rejected.vasp")

    def test_fixed_bohr_and_unknown_scale(self):
        card = model("relax")
        atom = {"unit":"bohr", "rows":[["X",1,0,0]]}
        geometry = {"atomic_positions":atom}
        row = structures._qe_cell(card, geometry).splitlines()[-1]
        self.assertAlmostEqual(float(row.split()[0])*card["cell"][0][0], .529177210903, places=11)
        atom["unit"] = "alat"
        with self.assertRaises(ValueError):
            structures._qe_cell(card, geometry)

    def test_regular_mesh_and_reciprocal_segments(self):
        cell = ROOT/"examples/si/Si.vasp"
        mesh = self.root/"mesh"
        structures.vasp_inputs(cell, mesh, [8,6,4], "gamma", None, None)
        self.assertEqual((mesh/"KPOINTS").read_text().splitlines()[2:], ["Gamma","8 6 4","0 0 0"])
        self.assertEqual(materials.poscar(mesh/"POSCAR")[0].tolist(), materials.poscar(cell)[0].tolist())
        self.assertFalse((mesh/"POTCAR").exists())
        with self.assertRaises(FileExistsError):
            structures.vasp_inputs(cell, mesh, [4,4,4], "mp", None, None)
        bands = self.root/"bands"
        structures.vasp_inputs(cell, bands, None, None, ROOT/"examples/mini/path.json", 41)
        self.assertIn("41\nLine-mode\nReciprocal\n0 0 0\n0.5 0 0\n\n", (bands/"KPOINTS").read_text())
        with self.assertRaises(ValueError):
            structures.vasp_inputs(cell, self.root/"bad", [4,0,4], "mp", None, None)
        restarted = self.root/"CONTCAR"
        restarted.write_text(cell.read_text().strip()+"\n\n0 0 0\n0 0 0\n")
        structures.vasp_inputs(restarted, self.root/"new", [4,4,4], "mp", None, None)
        restarted.write_text(cell.read_text().strip()+"\n\n0 0 0\n0 1 0\n")
        with self.assertRaises(ValueError):
            structures.vasp_inputs(restarted, self.root/"nonzero", [4,4,4], "mp", None, None)
