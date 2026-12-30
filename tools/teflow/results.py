"""Narrow, unit-labelled adapters between the established tools and the workbench."""
from __future__ import annotations

import csv
from io import StringIO
import json
from argparse import Namespace

from .. import _inputs as core, jobkit
from ..research_lab.charts import finite
from .config import read_json
from .diagnostics import inspect

need = core.need


def to_csv(dest, rows):
    need(dest.suffix.lower() == ".csv" and rows, "provide a new .csv destination and non-empty rows")
    with dest.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return {"file": dest.name, "rows": len(rows), "scientific_release": False}


def attach_structure(card, poscar):
    from ..materials import poscar as read_poscar, numbers
    lattice, tail = read_poscar(poscar)
    need(core.STAGES[card["stage"]]["exe"] == "pw.x", "a pw.x card is required")
    labels = tail[0].split()
    counts = [int(x) for x in tail[1].split()]
    need([s[0] for s in card["species"]] == labels, "match species and UPF assignments to POSCAR order")
    atoms = [name for name, count in zip(labels, counts) for _ in range(count)]
    card.update(cell=lattice.tolist(), positions=[[s, *numbers(line, 3).tolist()]
                                                  for s, line in zip(atoms, tail[3:])])
    jobkit.plan(json.dumps(card, allow_nan=False))
    return card


def mass(args):
    """Carry EIGENVAL selection and provenance to the existing interactive curvature fit."""
    from ..materials import band
    rows = list(csv.DictReader(StringIO(band(args))))
    x = [finite(r["k_invA"]) for r in rows]
    need(len(rows) >= 5 and min(x) < 0 < max(x) and 0.0 in x, "select zero and both sides, at least 5 k points")
    evidence = f"EIGENVAL-{core.file_hash(args.source)}-cell-{core.file_hash(args.cell)}"
    exported = [dict(material=args.material, model=args.model, series="curvature", direction=args.direction,
                     carrier=args.carrier, band=args.band, **r, status="ok",
                     evidence=evidence + f"-k{i}") for i, r in enumerate(rows, args.first)]
    return to_csv(args.output, exported)


def collect(folder, output):
    """Export all planned energy points, including failures and missing jobs."""
    scan = read_json(folder / "scan.json")
    stage = scan["stage"]
    need(stage in ("scf", "vasp-scf"), "energy collection requires a static SCF sweep")
    planned = "|".join(str(r["level"]) for r in scan["runs"])
    rows, warnings = [], []
    for run in scan["runs"]:
        name = core.filename(run["name"])
        base = folder / name
        src = base / ("run.log" if stage == "scf" else "OUTCAR")
        row = dict(scan=scan["name"], axis=scan["axis"], level=run["level"], planned=planned,
                   metric="total_energy" if stage == "scf" else "free_energy", unit="Ry" if stage == "scf" else "eV",
                   value="", method=stage, model=scan["name"], status="missing", evidence="")
        try:
            need(not base.is_symlink() and not src.is_symlink() and base.resolve() == folder.resolve() / name,
                 "linked scan directory")
            card = base / "params.json"
            need(core.file_hash(card) == run["card_sha256"], "changed parameters")
            settings = read_json(card)
            files, _ = jobkit.plan(card.read_text(encoding="utf-8"))
            item = core.STAGES[stage]["input"]
            need(settings["stage"] == stage and (base / item).read_bytes() == files[item], "changed input")
            key = scan["axis"]
            if stage == "scf":
                expected = settings["mesh"] if key == "k" else settings["groups"]["system"][key]
                need(expected == ([run["level"]] * 3 if key == "k" else run["level"]), "scan level changed")
            else:
                need(key == "ENCUT" and settings["tags"]["ENCUT"] == run["level"], "scan level changed")
            report = inspect(stage, src)
            row["evidence"] = "sha256-" + report["source"]["sha256"] + "-params-" + run["card_sha256"]
            need(report["ok"], " / ".join(report["issues"]))
            if stage == "scf":
                for cutoff in ("ecutwfc", "ecutrho"):
                    actual = report["values"].get(cutoff + "_Ry")
                    need(actual is not None and abs(actual - settings["groups"]["system"][cutoff]) <= 0.005,
                         "missing or mismatched " + cutoff)
                need(report["values"]["nat"] == len(settings["positions"]), "atom count mismatch")
            elif abs(report["values"].get("ENCUT_eV", -1) - run["level"]) > 0.005:
                raise ValueError("missing or mismatched ENCUT")
            if (base / "run.started").exists() or (base / "run.status").exists():
                need((base / "run.status").read_text().strip() == "0", "missing or nonzero exit status")
            row.update(status="ok", value=report["values"]["energy_Ry" if stage == "scf" else "free_energy_eV"])
        except (OSError, ValueError, KeyError) as exc:
            warnings.append(f"{name}: {exc}")
        rows.append(row)
    return to_csv(output, rows) | {"warnings": warnings, "ok": not warnings}


def combine(args):
    """Use only exact T matches. A scalar relaxation time must refer to this transport model."""
    from ..trace import convert_slices

    conditions, lines = {}, {}
    kl = inspect("shengbte", args.conv, args.maxiter)
    need(kl["ok"], ", ".join(kl["issues"]))
    data = kl["values"]
    temps = data["T_K"]
    tau_raw = args.tau.read_bytes()
    reader = csv.DictReader(StringIO(tau_raw.decode("utf-8-sig")))
    dp = reader.fieldnames == ["T_K", "mu_e_cm2Vs", "mu_h_cm2Vs", "tau_e_fs", "tau_h_fs"]
    need(dp or reader.fieldnames == ["T_K", "carrier", "tau_fs", "evidence"],
         "expected T_K,carrier,tau_fs,evidence or the native DP mu_tau_vs_T.csv")
    for item in reader:
        need(None not in item and all(item.values()), "incomplete tau row")
        if dp:
            channel = "e" if args.carrier == "n" else "h"
            item.update(carrier=args.carrier, tau_fs=item[f"tau_{channel}_fs"])
            need(finite(item[f"mu_{channel}_cm2Vs"]) > 0, "invalid DP mobility")
        temp, tau = finite(item["T_K"]), finite(item["tau_fs"])
        need(temp > 0 and tau > 0 and item["carrier"] in ("n", "p"), "invalid T, tau or carrier")
        if item["carrier"] != args.carrier:
            continue
        need(temp in temps and temp not in conditions, "missing exact lattice T or repeated tau(T)")
        idx = temps.index(temp)
        diagonals = [data[axis + "_WmK"][idx] for axis in ("xx", "yy", "zz")]
        need(min(diagonals) > 0, "check conductivity units and directions")
        # Explicitly requested scalar trace average. Never average ZT, never mix temperatures.
        k = sum(diagonals) / 3
        conditions[temp], lines[temp] = (tau, k), reader.line_num
    result = convert_slices(Namespace(**vars(args), input=args.source), conditions)
    tau_hash = core.sha(tau_raw)
    for row in result:
        if dp:
            row.update(tau_kind="DP", scattering="DP", series="DP tau(T)", method="BoltzTraP+DP")
        else:
            row.update(tau_kind="transport", scattering="scalar tau(T)", series="tau(T)")
        row["evidence"] += f"-conv-{kl['source']['sha256']}-tau-{tau_hash}-row-{lines[row['T_K']]}"
    return to_csv(args.output, result)


def vasp_dos(args):
    """Read only a static DOSCAR total block. Keep both spin channels in their original sign."""
    with args.source.open(encoding="utf-8-sig") as stream:
        header = [stream.readline() for _ in range(6)]
        high, low, n, fermi, _ = map(finite, header[-1].split())
        need(n.is_integer() and 2 <= n <= 1000000 and low < high, "invalid DOSCAR range or NEDOS")
        n = int(n)
        total = []
        for _ in range(n):
            point = [finite(v) for v in stream.readline().split()]
            need(len(point) in (3, 5) and (not total or
                 (len(point) == len(total[0]) and point[0] > total[-1][0])), "inconsistent DOSCAR total block")
            total.append(point)
    zero = fermi if args.reference == "fermi" else 0
    names = ("total",) if len(total[0]) == 3 else ("up", "down")
    digest = core.file_hash(args.source)
    rows = [dict(plot="VASP total DOS", x_label="E-EF" if args.reference == "fermi" else "E", x_unit="eV",
                 x=point[0]-zero, series=label, y_label="DOS", y_unit="states/eV", y=point[i],
                 break_before=0, tick="", evidence="sha256-" + digest)
            for i, label in enumerate(names, 1) for point in total]
    return to_csv(args.output, rows) | {"zero_eV": zero, "spin_columns": len(names),
                                       "scope": "static total DOS only, no atom projections or volume normalization"}


def vasp_bands(args):
    """Static EIGENVAL along a supplied path, without reordering crossings."""
    import numpy as np
    from ..materials import numbers, poscar

    cell, _ = poscar(args.cell)
    raw = args.source.read_bytes()
    lines = raw.decode("utf-8-sig").splitlines()
    spin = int(lines[0].split()[-1])
    need(spin in (1, 2), "expected one or two spin channels")
    _, nk, nb = map(int, lines[5].split())
    values = [s for s in lines[6:] if s.strip()]
    need(nk >= 2 and nb > 0 and len(values) == nk * (nb+1), "check EIGENVAL dimensions")
    need(1 <= args.first <= args.last <= nb and args.last - args.first < 500, "invalid band window")
    need(args.break_before == sorted(set(args.break_before)) and all(1 < i <= nk for i in args.break_before),
         "breaks must be distinct, ordered, 1-based and after the first point")
    reciprocal = 2 * np.pi * np.linalg.inv(cell).T
    coords = np.array([numbers(values[i*(nb+1)], 4)[:3] for i in range(nk)]) @ reciprocal
    dx = np.linalg.norm(np.diff(coords, axis=0), axis=1)
    for i in args.break_before:
        dx[i-2] = 0
    x = np.r_[0, np.cumsum(dx)]
    need(x[-1] > 0 and np.isfinite(x).all(), "degenerate k path")
    zero = finite(args.zero_ev)
    source = "sha256-" + core.sha(raw) + "-cell-" + core.file_hash(args.cell)
    rows = []
    for band in range(args.first, args.last+1):
        for i in range(nk):
            data = numbers(values[i*(nb+1)+band], 1+2*spin)
            need(data[0] == band, "band index mismatch")
            for channel in range(spin):
                label = f"band {band}" + ((" up", " down")[channel] if spin == 2 else "")
                rows.append(dict(plot="VASP bands", x_label="k path", x_unit="1/angstrom", x=x[i],
                                 series=label, y_label=f"E - ({zero:g} eV)", y_unit="eV", y=data[channel+1]-zero,
                                 break_before=int(i+1 in args.break_before), tick="", evidence=source))
    return to_csv(args.output, rows) | {"zero_eV": zero, "spin_columns": spin}
