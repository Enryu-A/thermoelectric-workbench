"""Reproduce a small, fixed Si/QE example. Preparation never starts a solver."""
from __future__ import annotations

import argparse
from copy import deepcopy
import csv
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools import _inputs as core
from tools.research_lab import site
from tools.teflow import config, diagnostics, monitor, prepare, records, results
from tools.teflow.examples import model

UPF = "669fb75395a9d26973b0ea1ce8223bbcb30d3396c5d48bf5e794d1243c52375a"
LEVELS = [45.0, 50.0, 55.0]
SWEEP = [f"cutoff/point-{i:03d}" for i in range(1, 4)]
PARENT = {"nscf": SWEEP[-1], "dos": "nscf", "projwfc": "nscf",
          "bands": SWEEP[-1], "bands-pp": "bands", "phonons": SWEEP[-1],
          "q2r": "phonons", "matdyn": "q2r"}
PATH = [[0, 0, 0, 20], [.5, 0, .5, 20], [0, 0, 0, 20], [.5, .5, .5, 1]]
TICKS = [[1, "Γ"], [21, "X"], [41, "Γ"], [61, "L"]]
PDOS = [f"si.pdos_atm#{atom}(Si)_wfc#{orbital}"
        for atom in (1, 2) for orbital in ("1(s)", "2(p)")]
need = core.need


def profile(path):
    p = config.load(path)
    need(p["scheduler"] == "local" and not p["ssh_host"] and not p["launcher"]
         and p["ranks"] == p["threads"] == 1, "this example requires a local one-core profile")
    need(not p["run_root"].is_relative_to(ROOT), "set run_root outside the checkout")
    return p


def scf(level):
    silicon = ROOT / "examples/si"
    card = results.attach_structure(config.read_json(silicon / "scf.json"), silicon / "Si.vasp")
    card["assets"]["pseudo/Si.upf"] = UPF
    card["groups"]["system"].update(ecutwfc=level, ecutrho=400)
    card["groups"]["electrons"]["conv_thr"] = 1e-9
    return card


def stage_name(name):
    return "scf" if name in SWEEP else ("ph" if name == "phonons" else name)


def real_file(folder, name):
    file = folder / name
    need(file.is_file() and file.resolve() == file and file.stat().st_size > 0, "missing or linked " + name)
    return file


def step_card(name, source):
    """Bind only this step's named upstream products into a separate working copy."""
    stage = stage_name(name)
    extra, trees = [], ["out/si.save"]
    if stage in ("bands", "nscf"):
        card = scf(LEVELS[-1])
        card["stage"] = stage
        card["groups"]["system"]["nbnd"] = 12
        if stage == "bands":
            del card["mesh"], card["offset"]
            card["path"] = deepcopy(PATH)
        else:
            card["mesh"] = [6, 6, 6]
            card["groups"]["system"]["occupations"] = "tetrahedra"
    else:
        card = model(stage)
        card["assets"] = {}
        if "prefix" in card:
            card["prefix"] = "si"
        groups = card["groups"]
        if stage == "dos":
            groups["dos"].update(fildos="si.dos", deltae=.05)
        elif stage == "projwfc":
            groups["projwfc"].update(filpdos="si", deltae=.05)
        elif stage == "bands-pp":
            groups["bands"].update(filband="si.bands", lsym=False)
        elif stage == "ph":
            groups["inputph"].update(fildyn="si.dyn.xml", fildvscf="dvscf", epsil=False,
                                     tr2_ph=1e-12, nq1=2, nq2=2, nq3=2)
            card["assets"]["pseudo/Si.upf"] = UPF
        elif stage == "q2r":
            groups["input"].update(fildyn="si.dyn.xml", flfrc="si.fc.xml", zasr="crystal")
            trees = []
            extra = ["si.dyn0", "si.dyn1.xml", "si.dyn2.xml", "si.dyn3.xml"]
        elif stage == "matdyn":
            trees = []
            # QE 7.5 appends ".xml" even when the requested force-constant name ends in it.
            extra = [item for item in ("si.fc.xml", "si.fc.xml.xml") if (source / item).is_file()]
            need(len(extra) == 1, "select one unambiguous q2r XML product")
            groups["input"].update(flfrc=extra[0], flfrq="si.freq", flvec="si.modes", asr="crystal")
            card["path"] = deepcopy(PATH)
    return prepare.bind(card, source, extra, trees)


def checked(root, name):
    path = root / name
    need(path.resolve() == path, "linked run folder")
    meta, _, actual = records.frozen_inputs(path)
    expected = (scf(LEVELS[SWEEP.index(name)]) if name in SWEEP
                else step_card(name, root / PARENT[name]))
    need(meta["scheduler"] == "local" and meta["asset_bytes_checked"] and
         meta["ranks"] == meta["threads"] == 1 and actual == expected,
         f"{name}: changed input or upstream assets")
    need(real_file(path, "run.status").read_text(encoding="ascii").strip() == "0",
         name + ": check shell exit")
    log = real_file(path, "run.log")
    info = diagnostics.inspect(stage_name(name), log)
    need(info["ok"], f"{name}: review log and convergence {info['issues']}")
    return path


def create(name, p, assets=None):
    root = p["run_root"]
    if name == "cutoff":
        need(assets is not None, "supply --assets with pseudo/Si.upf")
        assets = assets.resolve(strict=True)
        card = prepare.bind(scf(LEVELS[0]), assets)
        prepare.sweep(card, p, name, "ecutwfc", LEVELS, assets)
        return [root / sub for sub in SWEEP]
    source = checked(root, PARENT[name])
    prepare.prepare(step_card(name, source), p, name, source)
    return [root / name]


def projection_total(text):
    """Keep the same-run total DOS column. Never substitute the sum of projections."""
    lines = text.splitlines()
    need(lines and " ".join(lines[0].split()) == "# E (eV) dos(E) pdos(E)",
         "expected non-spin, non-k-resolved QE pdos_tot in eV")
    rows = ["# E (eV) dos(E)"]
    for line in lines[1:]:
        if not line.strip():
            continue
        row = line.split()
        need(len(row) == 3 and all(math.isfinite(float(x)) for x in row), "invalid pdos_tot")
        rows.append(" ".join(row[:2]))
    need(len(rows) >= 3, "truncated pdos_tot")
    return "\n".join(rows) + "\n"


def analysis(root, folder):
    folder.mkdir()
    collect = results.collect(root / "cutoff", folder / "convergence.csv")
    need(collect["ok"] and collect["rows"] == 3, "review sweep status and units")
    for stage, files in {
        "bands-pp": ["si.bands.gnu"], "dos": ["si.dos"], "projwfc": ["si.pdos_tot", *PDOS],
        "phonons": [f"si.dyn{i}.xml" for i in (1, 2, 3)], "matdyn": ["si.freq", "si.modes"]
    }.items():
        for name in files:
            shutil.copyfile(real_file(root / stage, name), folder / name)
    text = projection_total((folder / "si.pdos_tot").read_text(encoding="utf-8"))
    (folder / "projwfc.dos").write_text(text, encoding="utf-8", newline="\n")
    ref = dict(reference="absolute", zero_eV=0)
    config.write_json(folder / "plots.json", {"plots": [
        dict(kind="bands", file="si.bands.gnu", title="Si · bands.x", ticks=TICKS, **ref),
        dict(kind="dos", file="si.dos", title="Si · dos.x", **ref),
        dict(kind="dos", file="projwfc.dos", title="Si · projwfc.x (DOS + s, p)",
             pdos=PDOS, **ref),
        dict(kind="matdyn", file="si.freq", coordinates="2pi/alat", unit="cm-1",
             title="Si · matdyn.x", ticks=TICKS),
        dict(kind="flvec", file="si.modes", structure="si.dyn1.xml",
             same_structure_confirmed=True, ticks=TICKS)
    ]})


def compare_modes(data):
    need(not data["issues"], f"review import warnings: {data['issues'][:2]}")
    charts, modes = data["charts"], data["modes"]
    need([c["kind"] for c in charts] == ["bands", "dos", "dos", "phonon"]
         and [len(c["series"]) for c in charts] == [12, 1, 3, 6]
         and len(charts[0]["x"]) == len(charts[-1]["x"]) == 61, "review bands or DOS")
    need(len(modes) == 2 and [len(m["points"]) for m in modes] == [3, 61],
         "expected three DFPT matrices and 61 interpolated points")
    curve = charts[-1]
    points = modes[-1]["points"]
    dq = max(math.dist(row["cart"], q) for row, q in zip(points, curve["coords"]))
    df = max(abs(mode["f"] - curve["series"][b]["y"][i])
             for i, row in enumerate(points) for b, mode in enumerate(row["modes"]))
    # Printed coordinates have six decimals. Frequencies have four decimals in cm^-1.
    need(dq < 1e-6 and df < 5e-6, "flfrq and flvec differ beyond print precision")
    return {"q_points": len(points), "branches": len(curve["series"]),
            "max_delta_q_2pi_alat": dq, "max_delta_THz": df,
            "gamma_cm1": [v["f"] / .0299792458 for v in points[0]["modes"]],
            "dos_rows": len(charts[1]["x"]), "projwfc_rows": len(charts[2]["x"])}


def destination(root, dest):
    path = dest.resolve()
    need(not path.exists() and not path.is_relative_to(ROOT) and not path.is_relative_to(root)
         and not root.is_relative_to(path), "use a fresh report directory outside the checkout and runs")
    return path


def report(root, dest):
    paths = [checked(root, name) for name in [*SWEEP, *PARENT]]
    versions = {}
    for folder in paths:
        text = (folder / "run.log").read_text(encoding="utf-8", errors="replace")
        version = re.search(r"Program\s+(\S+)\s+v\.\s*(\S+)", text)
        need(version, f"{folder.name}: missing program version")
        versions[folder.name] = " ".join(version.groups())
    jobs = monitor.snapshot(config.load(scheduler="local", tail_lines=10, jobs=[
        {"id": f.name, "workdir": str(f)} for f in paths]))
    for job, path in zip(jobs["jobs"], paths):
        need(job["state"] == "completed" and job["log"]["end_marker"], "verify " + job["id"])
        job["workdir"] = path.relative_to(root).as_posix()
    dest.mkdir(parents=True, mode=0o700)
    config.write_json(dest / "local.jobs.json", jobs)
    archive = records.record(paths, dest / "archive", "Si", "QE", "local")
    analysis(root, dest / "analysis")
    data = site.build(dest / "archive", dest / "analysis")
    data["jobSnapshot"] = jobs
    comparisons = compare_modes(data)
    with (dest / "analysis/convergence.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    need([float(r["level"]) for r in rows] == LEVELS and all(r["unit"] == "Ry" for r in rows),
         "unexpected SCF series or units")
    energy = [float(r["value"]) for r in rows]
    site.write_html(dest / "workbench.html", data)
    evidence = dict(example="Si / PBE / fixed cell / local QE", scientific_release=False,
                    scheduler_used=False, programs=versions, upf_sha256=UPF,
                    runs=archive["runs"], ecutwfc_Ry=LEVELS, energy_Ry_per_cell=energy,
                    # One Si primitive cell contains two atoms.
                    last_step_meV_per_atom=abs(energy[-1] - energy[-2]) * 13.605693123 * 1000 / 2,
                    comparisons=comparisons, path="Gamma-X-Gamma-L",
                    projwfc_total="Columns 1 and 2 of si.pdos_tot without resampling",
                    sha256={p.relative_to(dest).as_posix(): core.file_hash(p)
                            for p in sorted(dest.rglob("*")) if p.is_file()})
    config.write_json(dest / "evidence.json", evidence)
    return {"runs": len(paths), "report": str(dest / "workbench.html"),
            "comparisons": comparisons, "scientific_release": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("step", choices=["cutoff", *PARENT, "report", "all"])
    parser.add_argument("--config", type=Path, required=True, help="local, one rank, one thread")
    parser.add_argument("--assets", type=Path, help="parent of pseudo/Si.upf for cutoff or all")
    parser.add_argument("--dest", type=Path, help="new report directory for report or all")
    parser.add_argument("--execute-local", action="store_true",
                        help="required for all, explicitly run 11 calculations with local Bash")
    args = parser.parse_args(argv)
    if args.execute_local != (args.step == "all"):
        parser.error("use all and --execute-local together, or request one preparation step")
    if bool(args.assets) != (args.step in ("cutoff", "all")):
        parser.error("--assets is required for cutoff and all only")
    if bool(args.dest) != (args.step in ("report", "all")):
        parser.error("--dest is required for report and all only")
    try:
        p = profile(args.config)
        root = p["run_root"]
        if args.dest:
            dest = destination(root, args.dest)
        if args.step == "all":
            need(not root.exists(), "all requires a new run_root. Resume by preparing a named step")
            bash = shutil.which("bash")
            need(bash, "install Bash with sha256sum or use individual preparation steps")
            for step in ("cutoff", *PARENT):
                for path in create(step, p, args.assets):
                    print("Local run", path.name, flush=True)
                    subprocess.run([bash, "--noprofile", "--norc", "run.sh"], cwd=path,
                                   stdin=subprocess.DEVNULL, check=True)
                    checked(root, path.relative_to(root).as_posix())
        if args.step in ("all", "report"):
            print(json.dumps(report(root, dest), allow_nan=False))
        else:
            for path in create(args.step, p, args.assets):
                print("Prepared for review:", path / "run.sh")
    except (ValueError, OSError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
