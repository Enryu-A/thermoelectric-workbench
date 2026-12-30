"""Small finite-displacement calculation with ASE EMT and Phonopy. No scheduler."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys

for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[var] = "1"

import ase
from ase import Atoms
from ase.build import bulk
from ase.calculators.emt import EMT
import numpy as np
import phonopy
from phonopy import Phonopy
from phonopy.structure.atoms import PhonopyAtoms
import scipy
from scipy.optimize import minimize_scalar
import yaml


def energy(a):
    cell = bulk("Al", "fcc", a=a)
    cell.calc = EMT()
    return cell.get_potential_energy()


def calc(a, size, distance, dest=None):
    primitive = bulk("Al", "fcc", a=a)
    unit = PhonopyAtoms(symbols=primitive.get_chemical_symbols(),
                        cell=primitive.cell.array, scaled_positions=primitive.get_scaled_positions())
    ph = Phonopy(unit, supercell_matrix=[size]*3, primitive_matrix=np.eye(3))
    ph.generate_displacements(distance=distance, is_plusminus=True)
    forces = []
    for displaced in ph.supercells_with_displacements:
        frame = Atoms(symbols=displaced.symbols, scaled_positions=displaced.scaled_positions,
                      cell=displaced.cell, pbc=True)
        frame.calc = EMT()
        forces.append(frame.get_forces())
    drift = float(np.max(np.abs(np.sum(forces,axis=1))))
    if drift > 1e-7:
        raise ValueError("large force drift")
    ph.forces = np.asarray(forces)
    ph.produce_force_constants(fc_calculator="traditional", show_drift=False)
    g, x, l = [0,0,0], [.5,0,.5], [.5,.5,.5]
    nodes = [g, x, g, l]
    paths = [np.linspace(i, j, 31) for i,j in zip(nodes, nodes[1:])]
    bands = ph.run_band_structure(paths, path_connections=[True,True,False], labels=["Γ","X","Γ","L"])
    freq = np.concatenate(bands.frequencies, axis=0)
    dist = np.concatenate(bands.distances, axis=0)
    if not np.isclose(dist[30], 1/a) or not np.isclose(dist[-1], (2+np.sqrt(3)/2)/a):
        raise ValueError("unexpected reciprocal-space distance or 2pi convention")
    if freq.shape != (93,3) or not np.isfinite(freq).all():
        raise ValueError("three branches expected for an fcc primitive cell")
    if np.max(abs(freq[[0,61]])) > 1e-3:
        raise ValueError("review translation invariance at Gamma before plotting")
    if dest:
        bands.write_yaml(filename=str(dest/"band.yaml"))
        ph.save(filename=str(dest/"phonopy.yaml"), settings={"force_sets":True})
        primitive.write(dest/"Al.vasp", format="vasp", direct=True, vasp5=True)
    return freq, dict(supercell=size, amplitude_A=distance, max_force_drift_eVA=drift,
                      displaced_cells=len(forces), gamma_abs_THz=float(np.max(abs(freq[0]))),
                      X_THz=freq[30].tolist(), L_THz=freq[-1].tolist())


def run(root, folder):
    root = root.resolve()
    if not (root/"tools/flow.py").is_file():
        raise ValueError("--workbench must point to the checkout root")
    dest = folder.resolve()
    if dest.is_relative_to(root):
        raise ValueError("use a new directory outside the checkout")
    dest.mkdir()
    analysis = dest/"analysis"
    analysis.mkdir()
    result = minimize_scalar(energy, bounds=(3.8,4.3), method="bounded", options={"xatol":1e-8})
    a = float(result.x)
    if not result.success or not 3.81 < a < 4.29 or result.fun >= min(energy(a-.01),energy(a+.01)):
        raise ValueError("check EMT equilibrium")
    # Sample the finite-cell and finite-displacement changes separately.
    freq, main = calc(a, 4, .01, dest)
    checks = []
    for n, amplitude in ((5,.01), (4,.005)):
        other, diag = calc(a,n,amplitude)
        diag["max_abs_change_THz"] = float(np.max(abs(other-freq)))
        checks.append(diag)
    def cli(script, *args):
        return subprocess.run([sys.executable, "-B", "-X", "utf8", str(root/"tools"/script), *map(str,args)],
                              cwd=root, check=True, capture_output=True, encoding="utf-8").stdout
    table = analysis/"plot.csv"
    report = json.loads(cli("flow.py","phonopy-band",dest/"band.yaml",table,"--frequency-unit","THz",
                            "--distance-unit","1/angstrom"))
    with table.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    exported = np.array([float(row["y"]) for row in rows]).reshape(3,-1).T
    error = float(np.max(abs(exported-freq)))
    if error > 1e-6 or len(rows)!=279:
        raise ValueError("band.yaml -> workbench conversion mismatch")
    cli("research.py","--standalone","--data",analysis,"--out",dest/"phonons.html")
    record = dict(example="fcc Al / ASE EMT / finite displacements", scientific_release=False,
                  engine_run=True, scheduler_used=False, python=platform.python_version(),
                  versions={"ase":ase.__version__,"phonopy":phonopy.__version__,"numpy":np.__version__,
                            "scipy":scipy.__version__,"PyYAML":yaml.__version__},
                  cubic_a_A=a, energy_eV_per_atom=float(result.fun), main=main, sensitivity=checks,
                  path="Gamma-X-Gamma-L", imported=report, max_roundtrip_THz=error,
                  sha256={p.relative_to(dest).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                          for p in dest.rglob("*") if p.is_file()})
    with (dest/"evidence.json").open("x",encoding="utf-8",newline="\n") as f:
        json.dump(record,f,indent=2,allow_nan=False)
        f.write("\n")
    print(json.dumps({k:v for k,v in record.items() if k!="sha256"},ensure_ascii=False,allow_nan=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dest", type=Path)
    p.add_argument("--workbench", type=Path, default=Path(__file__).resolve().parents[2])
    args = p.parse_args()
    try:
        run(args.workbench, args.dest)
    except subprocess.CalledProcessError as exc:
        p.error(exc.stderr)
