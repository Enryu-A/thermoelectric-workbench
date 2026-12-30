"""Transfer reviewed structures between PW cards and VASP 5 Direct files."""
from __future__ import annotations

from itertools import groupby
from pathlib import Path

from .. import _inputs as core
from .config import read_json, write_json
from .diagnostics import inspect
from .records import frozen_inputs

need = core.need


def _direct(lattice, labels, positions):
    import numpy as np
    from ..materials import matrix_lines

    cell = np.asarray(lattice, dtype=float)
    xyz = np.asarray(positions, dtype=float)
    need(cell.shape == (3, 3) and np.all(np.isfinite(cell)) and np.linalg.det(cell) > 1e-12,
         "expected right-handed cell in angstrom")
    need(xyz.shape == (len(labels), 3) and labels and np.all(np.isfinite(xyz)), "check atom coordinates")
    order, counts = zip(*[(item, len(list(group))) for item, group in groupby(labels)])
    need(len(set(order)) == len(order), "non-contiguous species. Review atom order before conversion")
    lines = ["Reviewed geometry candidate", "1.0", *matrix_lines(cell), " ".join(order),
             " ".join(map(str, counts)), "Direct", *matrix_lines(xyz)]
    return "\n".join(lines) + "\n"


def _qe_cell(card, geometry):
    import numpy as np
    from ..research_lab.phonon import BOHR_ANGSTROM

    def scale(unit):
        need(unit in ("angstrom", "bohr"), "explicit angstrom or bohr required. Check alat manually")
        return 1.0 if unit == "angstrom" else BOHR_ANGSTROM

    lattice = np.asarray(card["cell"], dtype=float)
    if card["stage"] == "vc-relax":
        cell = geometry["cell_parameters"]
        lattice = np.asarray(cell["rows"], dtype=float) * scale(cell["unit"])
    atoms = geometry["atomic_positions"]
    rows = atoms["rows"]
    labels = [row[0] for row in rows]
    need(labels == [row[0] for row in card["positions"]], "atom order or count changed")
    need(all(len(row) == 4 for row in rows), "constrained positions. Preserve constraints manually")
    xyz = np.asarray([row[1:] for row in rows], dtype=float)
    if atoms["unit"] != "crystal":
        need(abs(np.linalg.det(lattice)) > 1e-12, "singular cell")
        xyz = np.linalg.solve(lattice.T, (xyz * scale(atoms["unit"])).T).T
    return _direct(lattice, labels, xyz)


def relaxed(folder, output):
    """Use the parser's complete final block. Retain the original fixed cell in relax."""
    from ..materials import write_new
    folder = folder.resolve(strict=True)
    need(not output.resolve().is_relative_to(folder), "keep the extracted cell outside the run directory")
    _, _, card = frozen_inputs(folder)
    stage = card["stage"]
    need(stage in ("relax", "vc-relax"), "requires a prepared QE relaxation")
    status = folder / "run.status"
    log = folder / "run.log"
    need(status.is_file() and not status.is_symlink() and status.read_text(encoding="ascii").strip() == "0",
         "need a successful run.status")
    need(log.is_file() and not log.is_symlink(), "expected local run.log")
    report = inspect(stage, log)
    need(report["ok"], " / ".join(report["issues"]))
    for key in ("ecutwfc", "ecutrho"):
        actual = report["values"].get(key + "_Ry")
        need(actual is not None and abs(actual - card["groups"]["system"][key]) <= 0.005,
             "missing or mismatched " + key)
    body = _qe_cell(card, report["values"]["final_geometry"])
    write_new(output, body)
    return {"stage": stage, "source": report["source"], "geometry_sha256": core.file_hash(output),
            "scientific_release": False, "pending": "verify stress, forces, species and constraints"}


def vasp_inputs(source, dest, mesh, center, path, points):
    """Generate only regular k meshes or user-defined reciprocal line segments."""
    import numpy as np
    from ..materials import poscar, write_new

    digest = core.file_hash(source)
    lattice, tail = poscar(source, allow_zero_velocities=True)
    need(core.file_hash(source) == digest, "structure changed during read")
    labels = [s for s, n in zip(tail[0].split(), tail[1].split()) for _ in range(int(n))]
    body = _direct(lattice, labels, [[float(t.replace("D", "E").replace("d", "e")) for t in line.split()]
                                     for line in tail[3:]])
    info = {"source_sha256": digest, "volume_A3": float(np.linalg.det(lattice)),
            "species_order": tail[0].split(), "scientific_release": False}
    if mesh is not None:
        need(len(mesh) == 3 and all(map(core.positive, mesh)) and center in ("gamma", "mp") and points is None,
             "specify a positive three-integer --mesh and --center gamma or mp")
        mode = "Gamma" if center == "gamma" else "Monkhorst-Pack"
        kpoints = "Regular mesh\n0\n" + mode + "\n" + " ".join(map(str, mesh)) + "\n0 0 0\n"
        info.update(mesh=mesh, center=center)
    else:
        need(center is None and core.positive(points) and points >= 2, "specify --points >= 2 for each line segment")
        segments = read_json(path)
        need(isinstance(segments, list) and segments, "expected a list of endpoint pairs")
        lines = ["User-defined path", str(points), "Line-mode", "Reciprocal"]
        for segment in segments:
            need(len(segment) == 2 and all(isinstance(pt, list) and len(pt) == 3 and
                 all(map(core.number, pt)) for pt in segment) and segment[0] != segment[1],
                 "each segment requires two distinct fractional k points")
            lines.extend([" ".join(map(str, row)) for row in segment] + [""])
        kpoints = "\n".join(lines) + "\n"
        info.update(segments=segments, points_per_segment=points)
    dest.mkdir(mode=0o700)
    for name, content in (("POSCAR", body), ("KPOINTS", kpoints)):
        write_new(dest / name, content)
        info[name] = core.file_hash(dest / name)
    write_json(dest / "structure.json", info)
    return info
