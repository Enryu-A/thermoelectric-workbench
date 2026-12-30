"""Project snapshots from explicitly selected teflow runs, without copying raw payloads."""
from __future__ import annotations

import json
from pathlib import Path
import re

from .. import _inputs as core, jobkit
from .config import read_json
from .diagnostics import inspect


def _json(value):
    return (json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + "\n").encode()


def _file(folder, name):
    path = folder / name
    core.need(path.is_file() and not path.is_symlink() and path.resolve() == folder / name,
              f"missing or linked {name}")
    return path


def frozen_inputs(folder):
    """Re-render and compare the frozen inputs. Keep the solver's own output digest."""
    folder = folder.resolve(strict=True)
    meta = read_json(_file(folder, "run.json"))
    files, card = jobkit.plan(_file(folder, "params.json").read_text(encoding="utf-8"))
    stage = card["stage"]
    name = core.STAGES[stage]["input"]
    core.filename(meta["name"])
    core.need(meta.get("format") == "teflow/run-1" and meta["stage"] == stage and meta["input"] == name,
              "run metadata does not match stage")
    for path, expected in files.items():
        core.need(_file(folder, path).read_bytes() == expected and meta["sha256"][path] == core.sha(expected),
                  "prepared file changed: " + path)
    run_hashes = "".join(f"{core.file_hash(_file(folder, path))}  {path}\n"
                         for path in ("run.sh", "run.json", "manifest.sha256"))
    core.need(_file(folder, "run.sha256").read_bytes() == run_hashes.encode(), "changed run manifest")
    return meta, files, card


def _attempt(folder):
    folder = folder.resolve(strict=True)
    meta, files, card = frozen_inputs(folder)
    stage = card["stage"]
    exe, name = core.STAGES[stage]["exe"], meta["input"]
    source = {"vasp_std": "OUTCAR", "ShengBTE": "BTE.KappaTensorVsT_CONV"}.get(exe, "run.log")
    limit = card.get("groups", {}).get("parameters", {}).get("maxiter")
    report = inspect(stage, _file(folder, source), limit)
    report["scientific_release"] = False
    items = {"input/params.json": files["params.json"],
             "input/" + (name if name.endswith(".in") else name + ".in"): files[name],
             "output/parsed.json": _json(report)}
    status = None
    if (folder / "run.status").exists() or (folder / "run.status").is_symlink():
        raw = _file(folder, "run.status").read_text(encoding="ascii").strip()
        core.need(re.fullmatch(r"\d{1,3}", raw) and int(raw) < 256, "invalid run.status")
        status = int(raw)
        items["terminal.json"] = _json({"reported_exit": status})
    info = {"stage": stage, "name": meta["name"], "scheduler": meta["scheduler"],
            "program_input": name, "input_sha256": core.sha(files[name]), "output_file": source,
            "output_sha256": report["source"]["sha256"], "exit": status,
            "asset_bytes_checked_at_creation": meta["asset_bytes_checked"],
            "parser_ok": report.get("ok"), "scientific_release": False}
    items["output/origin.json"] = _json(info)
    items["RUN.md"] = (f"# {stage} · {meta['name']}\n\n"
                       f"Source file `{source}` · SHA-256 `{info['output_sha256']}`\n\n"
                       "Diagnostic snapshot only. Check original outputs, exit status and convergence.\n").encode()
    for section in ("input", "output"):
        rows = (f"{k}\t{len(v)}\t{core.sha(v)}\n" for k, v in items.items() if k.startswith(section + "/"))
        items[section + "s.tsv"] = "".join(rows).encode()
    return items, info


def record(folders, archive, material, method, task):
    """Create one new task. No write to any run directory or existing record."""
    archive = Path(archive).resolve()
    dest = archive / core.filename(material) / core.filename(method) / core.filename(task)
    core.need(dest.resolve() == dest and not dest.exists(), "choose a new task in an unlinked archive")
    paths = [Path(f).resolve(strict=True) for f in folders]
    core.need(paths and len(paths) == len(set(paths)), "select distinct run directories")
    core.need(not any(dest.is_relative_to(p) or p.is_relative_to(dest) for p in paths), "separate archive and runs")
    attempts = [_attempt(path) for path in paths]
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    counts = {}
    for items, info in attempts:
        stage = info["stage"]
        counts[stage] = counts.get(stage, 0) + 1
        target = dest / "steps" / stage / f"try-{counts[stage]:03d}"
        for key, value in items.items():
            file = target / key
            file.parent.mkdir(parents=True, exist_ok=True)
            with file.open("xb") as stream:
                stream.write(value)
    with (dest / "TASK.md").open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(f"# {material} · {method} · {task}\n\nPrivate snapshot. No scientific acceptance implied.\n")
    return {"archive": str(dest), "runs": [info for _, info in attempts], "scientific_release": False}
