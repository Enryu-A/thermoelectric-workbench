"""Candidate preparation. No execution, remote copies or queue mutations."""
from __future__ import annotations

from copy import deepcopy
import json
import math
import re
import shlex
import shutil

from .. import _inputs as core, jobkit
from .config import LABEL, write_json

need = core.need
RESERVED = {"run.sh", "run.log", "run.json", "run.sha256", "run.status", "run.started",
            "scheduler.out", "scheduler.err", "outcar", "contcar", "oszicar", "vasprun.xml"}


def bind(card, assets, extra=(), trees=()):
    """Fill blank fingerprints for an explicit list. Never bless changed content."""
    card = deepcopy(card)
    names = card["assets"]
    need(isinstance(names, dict), "assets must be a mapping")
    for name in extra:
        names.setdefault(name, None)
    for folder in trees:
        for part in folder.split("/"):
            core.filename(part)
        top = assets / folder
        need(top.is_dir() and top.resolve() == assets.resolve() / folder, "invalid asset directory")
        count = 0
        for path in sorted(top.rglob("*")):
            need(not path.is_symlink() and path.resolve() == assets.resolve() / path.relative_to(assets),
                 "links are not supported in asset trees")
            if not path.is_dir():
                need(path.is_file(), "only regular asset files are allowed")
                names.setdefault(path.relative_to(assets).as_posix(), None)
                count += 1
        need(count, "asset tree is empty")
    for name, expected in names.items():
        for part in name.split("/"):
            core.filename(part)
        path = assets / name
        need(path.resolve() == assets.resolve() / name and path.is_file() and path.stat().st_size > 0,
             f"missing, empty or linked asset: {name}")
        actual = core.file_hash(path)
        need(expected in (None, "0" * 64, actual), f"changed asset: {name}. Review before making a new card")
        names[name] = actual
    jobkit.plan(json.dumps(card, allow_nan=False))
    return card


def directives(p, name):
    ranks, nodes, threads = p["ranks"], p["nodes"], p["threads"]
    per_node = ranks // nodes
    queue, mem, wall = p["queue"], p["memory_mb"], p["walltime"]
    if p["scheduler"] == "slurm":
        lines = [f"--job-name={name}", f"--nodes={nodes}", f"--ntasks={ranks}",
                 f"--ntasks-per-node={per_node}", f"--cpus-per-task={threads}", f"--time={wall}",
                 "--output=scheduler.out", "--error=scheduler.err"]
        if queue:
            lines.append("--partition=" + queue)
        if mem:
            lines.append(f"--mem={mem}M")
        return ["#SBATCH " + v for v in lines]
    if p["scheduler"] == "pbs":
        ncpus = per_node * threads
        if p["pbs_style"] == "select":
            resource = f"select={nodes}:ncpus={ncpus}:mpiprocs={per_node}:ompthreads={threads}"
            if mem:
                resource += f":mem={mem}mb"
        else:
            resource = f"nodes={nodes}:ppn={ncpus}"
            if mem:
                resource += f",mem={mem * nodes}mb"
        lines = ["-N " + name, "-l " + resource, "-l walltime=" + wall,
                 "-o scheduler.out", "-e scheduler.err"]
        if queue:
            lines.append("-q " + queue)
        return ["#PBS " + v for v in lines]
    return []


def script(stage, profile, name):
    """A single-use script to review, then run from its own clean run directory."""
    spec = core.STAGES[stage]
    core.filename(name)
    need(re.fullmatch(LABEL, name), "run name must start with a letter, followed by letters/digits/_/-")
    p = profile
    need(p["ranks"] == 1 or any("{ranks}" in s for s in p["launcher"]),
         "parallel jobs require {ranks} in launcher")
    exe = spec["exe"]
    argv = [s.replace("{ranks}", str(p["ranks"])) for s in p["launcher"]]
    argv.append(p["executables"].get(exe, exe))
    # All QE family stages use -in. VASP and ShengBTE read conventional file names.
    if exe not in ("vasp_std", "ShengBTE"):
        argv.extend(["-in", spec["input"]])
    lines = ["#!/usr/bin/env bash", *directives(p, name), "set -euo pipefail", "umask 077"]
    if p["scheduler"] == "pbs":
        lines.append('cd -- "${PBS_O_WORKDIR:?submit from the prepared directory}"')
    elif p["scheduler"] == "slurm":
        lines.append('cd -- "${SLURM_SUBMIT_DIR:?submit from the prepared directory}"')
    else:
        lines.append('cd -- "$(dirname -- "$0")"')
    lines += [
        'sha256sum -c run.sha256',
        'sha256sum -c manifest.sha256',
        'sha256sum -c payload.sha256',
        'if [[ -e run.log || -e run.status || -L run.log || -L run.status ]]; then',
        '  echo "Existing run: use a fresh directory" >&2; exit 3',
        'fi',
        'for old in OUTCAR CONTCAR OSZICAR vasprun.xml BTE.KappaTensorVsT_CONV; do',
        '  if [[ -e "$old" || -L "$old" ]]; then echo "Unexpected existing output: $old" >&2; exit 3; fi',
        'done',
        'mkdir run.started',  # atomic guard, including after a crash
        'date -u +%FT%TZ > run.started/utc',
        'if [[ -r /proc/$$/stat ]]; then cat /proc/$$/stat > run.started/process; fi',
        'trap \'rc=$?; printf "%s\\n" "$rc" > run.status; exit "$rc"\' EXIT',
        'set -C',
        f'export OMP_NUM_THREADS={p["threads"]}',
    ]
    if exe.endswith(".x"):
        lines.append("mkdir -p out")
    lines.extend("export " + k + "=" + shlex.quote(v) for k, v in sorted(p["environment"].items()))
    lines.append(shlex.join(argv) + " >run.log 2>&1")
    return "\n".join(lines) + "\n"


def prepare(card, p, name, assets=None):
    files, card = jobkit.plan(json.dumps(card, ensure_ascii=False, allow_nan=False))
    stage = card["stage"]
    data = script(stage, p, name)
    for path in card["assets"]:
        need(path.split("/")[0].lower() not in RESERVED, "asset collides with run file: " + path)
    root = p["run_root"]
    dest = root / name
    if assets is not None:
        need(not dest.is_relative_to(assets.resolve()) and not assets.resolve().is_relative_to(dest),
             "keep the asset source and the run directory separate")
        need(all(value != "0" * 64 for value in card["assets"].values()), "bind real assets first")
    root.mkdir(parents=True, exist_ok=True)
    dest.mkdir(mode=0o700)
    for key, body in files.items():
        with (dest / key).open("xb") as out:
            out.write(body)
    result = core.verify(dest, files, card, assets)
    if assets is not None:
        for key, expected in card["assets"].items():
            target = dest / key
            target.parent.mkdir(parents=True, exist_ok=True)
            with (assets / key).open("rb") as src, target.open("xb") as out:
                shutil.copyfileobj(src, out, 1024 * 1024)
            need(core.file_hash(target) == expected, "asset changed while copying: " + key)
    record = {**result, "format": "teflow/run-1", "name": name, "scheduler": p["scheduler"],
              "ranks": p["ranks"], "nodes": p["nodes"], "threads": p["threads"],
              "input": core.STAGES[stage]["input"], "submitted": False, "scientific_release": False}
    write_json(dest / "run.json", record)
    with (dest / "run.sh").open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(data)
    with (dest / "run.sha256").open("x", encoding="utf-8", newline="\n") as handle:
        for item in ("run.sh", "run.json", "manifest.sha256"):
            handle.write(f"{core.file_hash(dest / item)}  {item}\n")
    return {**record, "directory": str(dest)}


def variants(card, axis, levels):
    """Single-factor sweeps. Mesh levels are explicitly cubic, never assumed for other inputs."""
    stage = card["stage"]
    exe = core.STAGES[stage]["exe"]
    need(len(levels) >= 2 and all(math.isfinite(v) and v > 0 for v in levels)
         and all(a < b for a, b in zip(levels, levels[1:])), "supply at least two increasing positive levels")
    for value in levels:
        row = deepcopy(card)
        if axis in ("k", "q", "nkf", "nqf", "ngrid"):
            need(int(value) == value, "mesh levels must be integers")
            n = int(value)
            if axis == "k" and exe == "pw.x" and "mesh" in row:
                row["mesh"] = [n] * 3
            elif axis == "q" and stage == "ph":
                row["groups"]["inputph"].update({f"nq{i}": n for i in (1, 2, 3)})
            elif axis in ("nkf", "nqf") and stage in ("epw-serta", "epw-ibte"):
                row["groups"]["inputepw"].update({axis + str(i): n for i in (1, 2, 3)})
            elif axis == "ngrid" and stage == "shengbte":
                row["groups"]["allocations"]["ngrid(:)"] = [n] * 3
            else:
                raise ValueError("mesh axis incompatible with stage")
        elif axis in ("ecutwfc", "ecutrho") and exe == "pw.x":
            row["groups"]["system"][axis] = value
        elif axis == "ENCUT" and exe == "vasp_std":
            row["tags"]["ENCUT"] = value
        elif axis == "scalebroad" and stage == "shengbte":
            row["groups"]["parameters"][axis] = value
        elif axis == "degaussw" and stage in ("epw-serta", "epw-ibte"):
            row["groups"]["inputepw"][axis] = value
        else:
            raise ValueError("scan axis incompatible with stage")
        jobkit.plan(json.dumps(row))
        yield row


def sweep(card, p, name, axis, levels, assets=None):
    rows = list(variants(card, axis, levels))
    core.filename(name)
    need(re.fullmatch(LABEL, name), "invalid scan name")
    dest = p["run_root"] / name
    if assets is not None:
        need(not dest.is_relative_to(assets.resolve()) and not assets.resolve().is_relative_to(dest),
             "keep the asset source and the scan directory separate")
        need(all(value != "0" * 64 for value in card["assets"].values()), "bind real assets first")
    dest.mkdir(parents=True, exist_ok=False, mode=0o700)
    runs = []
    for i, (level, row) in enumerate(zip(levels, rows), start=1):
        run = prepare(row, p | {"run_root": dest}, f"point-{i:03d}", assets)
        runs.append({"level": level, "name": run["name"], "card_sha256": run["sha256"]["params.json"]})
    scan = {"name": name, "axis": axis, "stage": card["stage"], "runs": runs, "submitted": False}
    write_json(dest / "scan.json", scan)
    return scan
