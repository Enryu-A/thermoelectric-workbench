"""Read-only QE inputs -> one new directory of EPW assets. Never start EPW.

This independent implementation follows the naming convention documented by QE 7.5
EPW/bin/pp.py. It supports XML, one phonon pool, nonmagnetic US/NC potentials and
unshifted 3D meshes. See docs/epw.md for the scope and upstream reference.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import tempfile
from xml.etree import ElementTree as ET

from .. import _inputs as core, jobkit
from . import config, diagnostics, records

need = core.need


def _file(base, name):
    p = base / name
    need(p.resolve() == p and p.is_file() and p.stat().st_size > 0, f"missing, linked or empty: {name}")
    return p


def _xml(path):
    need(path.stat().st_size <= 128 * 1024**2, "XML too large for this adapter")
    try:
        return ET.parse(path).getroot()
    except ET.ParseError as exc:
        raise ValueError(f"malformed XML: {path.name}") from exc


def _finished(folder, stage):
    meta, _, card = records.frozen_inputs(folder)
    need(meta["stage"] == stage and meta["asset_bytes_checked"], "expected sealed " + stage)
    need(_file(folder, "run.status").read_text(encoding="ascii").strip() == "0", "nonzero exit: " + stage)
    log = _file(folder, "run.log")
    info = diagnostics.inspect(stage, log)
    need(info["ok"] and info["run_count"] == 1, "check final " + stage + " log and convergence")
    return card, info, folder / meta["input"]


def _proof(scf, ph, nscf, cards, outputs):
    """Keep original byte hashes, even if QE re-saved an equivalent UPF with CRLF."""
    prefix = cards[0]["prefix"]
    tree = f"out/{prefix}.save/"
    for downstream in cards[1:]:
        for item in ("data-file-schema.xml", "charge-density.dat"):
            name = tree + item
            need(core.file_hash(_file(scf, name)) == downstream["assets"].get(name),
                 "upstream SCF mismatch: " + item)
    # PH consumes the SCF wavefunctions. NSCF writes a different full-grid set.
    waves = {tree + p.name for p in (scf / tree).iterdir() if p.name.startswith("wfc")}
    expected_nk = outputs[0].get("values", {}).get("nk", len(waves))
    need(waves and len(waves) == expected_nk and
         waves == {tree + f"wfc{i}.dat" for i in range(1, len(waves) + 1)},
         "incomplete or unsupported SCF wavefunction set")
    for stage, card in zip(("ph", "epw-nscf"), cards[1:]):
        declared = {k for k in card["assets"] if k.startswith(tree + "wfc")}
        if stage == "ph" or declared:
            need(declared == waves, stage + " wavefunction list differs from SCF")
    for key in sorted(waves):
        digest = core.file_hash(_file(scf, key))
        need(cards[1]["assets"][key] == digest == core.file_hash(_file(ph, key)),
             "different PH wavefunction: " + key)
        need(cards[2]["assets"].get(key, digest) == digest, "different SCF source for NSCF: " + key)
    evidence = []
    for _, _, name in cards[0]["species"]:
        core.filename(name)
        source = "pseudo/" + name
        upf = _file(scf, source).read_bytes()
        header = re.search(rb"<PP_HEADER\b[^>]*>", upf[:65536])
        need(header and re.search(rb'\bpseudo_type\s*=\s*["\x27](?:US|USPP|NC|NCPP)["\x27]', header[0], re.I)
             and not re.search(rb'\bis_paw\s*=\s*["\x27]\.?t', header[0], re.I),
             "use a separate adapter for PAW or unknown UPF types")
        digest = core.sha(upf)
        saved = _file(scf, tree + name).read_bytes()
        need(upf.replace(b"\r\n", b"\n") == saved.replace(b"\r\n", b"\n"),
             "UPF content differs from QE saved copy: " + name)
        hashes = [hashlib.md5(b, usedforsecurity=False).hexdigest() for b in (upf, saved)]
        matched = []
        for folder, card, log in zip((scf, ph, nscf), cards, outputs):
            need(card["assets"].get(source) == digest == core.file_hash(_file(folder, source)),
                 "different input potential: " + name)
            need(core.file_hash(_file(folder, tree + name)) == core.sha(saved),
                 "different saved potential: " + name)
            values = log.get("values", {})
            names = values.get("pseudo_files", [])
            loghashes = values.get("pseudo_hashes", [])
            if name in names and len(names) == len(loghashes):
                actual = loghashes[names.index(name)].lower()
                need(actual in hashes, "unrecognized potential checksum: " + name)
                matched.append("original" if actual == hashes[0] else "saved")
            else:
                matched.append("not reported")
        evidence.append(dict(name=name, original_sha256=digest, saved_sha256=core.sha(saved),
                             equal_bytes=upf == saved, equal_after_crlf=True,
                             scf_ph_nscf_log_matches=matched))
    return evidence


def _q_files(ph, prefix, settings, grid):
    stem = core.filename(settings["fildyn"])
    need(stem.endswith(".xml") and len(stem) > 4, "expected fildyn ending in .xml")
    stem = stem[:-4]
    label = core.filename(settings["fildvscf"])
    index = _file(ph, stem + "0")
    lines = index.read_text(encoding="utf-8-sig").splitlines()
    need(len(lines) >= 3 and list(map(int, lines[0].split())) == grid, "incorrect dynamical matrix grid")
    n = int(lines[1])
    need(0 < n <= math.prod(grid) and len(lines) == 2 + n, "incomplete dynamical matrix index")
    root = ph / "out/_ph0"
    data = root / (prefix + ".phsave")
    control = _xml(_file(data, "control_ph.xml"))
    points = control.find("Q_POINTS")
    need(points is not None and int(points.findtext("NUMBER_OF_Q_POINTS", "0")) == n
         and list(map(int, points.findtext("MESH_DIMENSIONS", "").split())) == grid,
         "phsave grid differs from index")
    coords = [float(v) for v in points.findtext("Q-POINT_COORDINATES", "").split()]
    need(len(coords) == 3 * n, "incomplete phsave q points")
    units = points.find("UNITS_FOR_Q-POINT")
    need(units is not None and units.get("UNITS", "").replace(" ", "").lower() == "2pi/a",
         "unknown phsave q coordinate units")
    files = {prefix + ".dyn0.xml": index}
    partials = {}
    for item in data.iterdir():
        tagged = re.fullmatch(r"(patterns|dynmat)\.(\d+)(?:\.(\d+))?\.xml", item.name)
        if tagged:
            kind, iq, irr = tagged.groups()
            need(1 <= int(iq) <= n and str(int(iq)) == iq, "unexpected phsave q index: " + item.name)
            need((kind == "dynmat") == bool(irr), "invalid phsave file: " + item.name)
            if irr:
                need(str(int(irr)) == irr, "invalid representation: " + item.name)
                partials.setdefault(int(iq), []).append(int(irr))
        if tagged or item.name in {"control_ph.xml", "status_run.xml", "tensors.xml"}:
            files[f"save/{prefix}.phsave/{item.name}"] = _file(data, item.name)
    seen, basis = set(), None
    for k in range(1, n + 1):
        pattern = _xml(_file(data, f"patterns.{k}.xml"))
        need(int(pattern.findtext("IRREPS_INFO/QPOINT_NUMBER", "0")) == k, "pattern index mismatch")
        if k in partials:
            count = int(pattern.findtext("IRREPS_INFO/NUMBER_IRR_REP", "0"))
            need(count > 0 and max(partials[k]) <= count, f"unexpected representation at q {k}")
        dyn = _file(ph, f"{stem}{k}.xml")
        q = [float(v) for v in lines[k + 1].split()]
        matrix = _xml(dyn)
        pos = [float(v) for v in matrix.findtext("DYNAMICAL_MAT_.1/Q_POINT", "").split()]
        need(len(q) == len(pos) == 3 and all(math.isfinite(x) for x in q + pos) and math.dist(q, pos) < 1e-8
             and math.dist(q, coords[3*k-3:3*k]) < 1e-8, f"mismatched q at index {k}")
        # QE XML AT contains direct lattice vectors in alat. Convert Cartesian q (2pi/alat)
        # to reduced coordinates before comparing grid indices modulo reciprocal translations.
        at = [float(x) for x in matrix.findtext("GEOMETRY_INFO/AT", "").split()]
        need(len(at) == 9 and all(math.isfinite(x) for x in at), "missing or invalid QE XML lattice")
        if basis is None:
            basis = at
        need(math.dist(at, basis) < 1e-8, f"inconsistent lattice at q {k}")
        scaled = [sum(a*b for a, b in zip(q, basis[3*i:3*i+3])) * m for i, m in enumerate(grid)]
        need(all(math.isfinite(x) and abs(x-round(x)) < 1e-6 for x in scaled), f"off-grid q at index {k}")
        key = tuple(round(x) % m for x, m in zip(scaled, grid))
        need(key not in seen, f"duplicate q at index {k}")
        seen.add(key)
        folder = root if k == 1 else root / f"{prefix}.q_{k}"
        names = [p.name for p in folder.iterdir() if p.name.startswith(prefix + "." + label)]
        need(len(names) == 1 and names[0] in (prefix + "." + label, prefix + "." + label + "1"),
             f"missing or ambiguous dvscf at q {k}")
        files[f"save/{prefix}.dyn_q{k}.xml"] = dyn
        files[f"save/{prefix}.dvscf_q{k}"] = _file(folder, names[0])
    return n, files


def stage(scf, ph, nscf, card_path, dest):
    roots = [p.resolve(strict=True) for p in (scf, ph, nscf)]
    scf, ph, nscf = roots
    dest = dest.resolve()
    need(len(set(roots)) == 3 and not dest.exists() and not dest.is_relative_to(core.ROOT)
         and all(not dest.is_relative_to(src) and not src.is_relative_to(dest) for src in roots),
         "choose a fresh destination outside the checkout and the three runs")
    need(not (ph / "out/_ph1").exists(), "multi-image PH trees require a separate handoff")
    card = config.read_json(card_path)
    need(card["stage"] == "epw-coarse" and card["assets"] == {}, "use an unbound epw-coarse card with empty assets")
    prefix = core.filename(card["prefix"])
    ep = card["groups"]["inputepw"]
    need(ep["dvscf_dir"] in ("./save", "./save/", "save", "save/"), "expected dvscf_dir='./save/'")
    cards, outputs, inputs = zip(*(_finished(path, key) for path, key in zip(roots, ("scf", "ph", "epw-nscf"))))
    need(all(c["prefix"] == prefix for c in cards), "inconsistent prefix")
    need(all(cards[0][k] == cards[2][k] for k in ("cell", "positions", "species")),
         "SCF and NSCF atom order, cell or species differ")
    for c in (cards[0], cards[2]):
        system = c["groups"]["system"]
        need(system.get("nspin", 1) == 1 and not system.get("noncolin") and not system.get("lspinorb"),
             "this adapter requires scalar, nonmagnetic calculations")
    upf = _proof(scf, ph, nscf, cards, outputs)
    qgrid = [ep["nq" + str(i)] for i in (1, 2, 3)]
    need(all(core.positive(v) for v in qgrid) and outputs[1].get("q_grid") == qgrid, "check q grid")
    n, files = _q_files(ph, prefix, cards[1]["groups"]["inputph"], qgrid)
    mesh = [ep["nk" + str(i)] for i in (1, 2, 3)]
    need(mesh == cards[2]["mesh"] and all(a % b == 0 for a, b in zip(mesh, qgrid)), "check k+q closure")
    tree = f"out/{prefix}.save/"
    for item in ["data-file-schema.xml", "charge-density.dat", *(row[2] for row in cards[0]["species"])]:
        files[tree + item] = _file(nscf, tree + item)
    need(outputs[2]["values"].get("nk") == math.prod(mesh), "unexpected NSCF k count")
    for k in range(1, math.prod(mesh) + 1):
        name = tree + f"wfc{k}.dat"
        files[name] = _file(nscf, name)
    card["assets"] = {name: core.file_hash(p) for name, p in sorted(files.items())}
    rendered, _ = jobkit.plan(json.dumps(card, allow_nan=False))
    with tempfile.TemporaryDirectory(prefix="te-epw-") as tmp:
        ep_input = Path(tmp) / "epw-coarse.in"
        ep_input.write_bytes(rendered[ep_input.name])
        check = core.epw_tools()["check"]
        params = dict(scf=inputs[0], ph=inputs[1], nscf=inputs[2], epw=ep_input, upf_dir=scf / "pseudo")
        static = check(**params)
        need(static["ok"], "incompatible inputs: " + " / ".join(static["issues"]))
        review = check(**params, scf_out=scf / "run.log", ph_out=ph / "run.log", nscf_out=nscf / "run.log")
        for key, result in zip(("scf", "ph", "nscf"), outputs):
            need(review["outputs"][key]["source"] == result["source"], "log changed: " + key)
    # Preserve every raw log warning. An explained CRLF difference is still visible for review.
    dest.mkdir(mode=0o700, parents=True)
    for name, src in files.items():
        target = dest / "assets" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with src.open("rb") as old, target.open("xb") as new:
            shutil.copyfileobj(old, new, 1024 * 1024)
        need(core.file_hash(target) == card["assets"][name], "changed during transfer: " + name)
    summary = dict(ok=review["ok"], stage="epw-coarse", k_mesh=mesh, q_mesh=qgrid, irreducible_q=n,
                   assets=len(files), potential_checks=upf, issues=review["issues"], warnings=review["warnings"],
                   submitted=False, scientific_release=False)
    config.write_json(dest / "review.json", dict(summary, preflight=review))
    config.write_json(dest / ("bound.json" if review["ok"] else "needs-review.json"), card)
    return summary
