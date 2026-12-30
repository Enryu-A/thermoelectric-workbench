"""Replay a fully synthetic small case. No solver, queue or network access."""
from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path
import shutil
import sys
import webbrowser

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "tools"
from ._inputs import ROOT, need, file_hash
from .research_lab.site import build, write_html
from .teflow import config, monitor, prepare, records, results
from .teflow.examples import model


def replay(dest):
    source = ROOT / "examples"
    mini = source / "mini"
    dest = dest.resolve()
    need(not dest.is_relative_to(ROOT), "choose a NEW destination outside this checkout")
    dest.mkdir(mode=0o700)
    output = dest / "analysis"
    output.mkdir()
    card = model("scf")
    card["species"] = [["Si", 28, "Si.upf"], ["O", 16, "O.upf"]]
    card["assets"] = {"pseudo/" + s[2]: "0" * 64 for s in card["species"]}
    card = results.attach_structure(card, mini / "cell.vasp")
    config.write_json(dest / "synthetic.json", card)
    p = config.load(run_root=str(dest))
    scan = prepare.sweep(card, p, "cutoff", "ecutwfc", [35, 40, 45])
    template = (mini / "scf.txt").read_text(encoding="utf-8")
    for point, value in zip(scan["runs"], ["-10.00", "-10.0050", "-10.0052"]):
        path = dest / "cutoff" / point["name"] / "run.log"
        path.write_text(template.format(cutoff=point["level"], energy=value), encoding="utf-8", newline="\n")
    report = results.collect(dest / "cutoff", output / "convergence.csv")
    need(report["ok"], str(report["warnings"]))
    conv = mini / "BTE.KappaTensorVsT_CONV"
    shutil.copyfile(conv, output / conv.name)
    shutil.copyfile(source / "demo.dyn1.xml", output / "demo.dyn1.xml")
    volume = math.prod(card["cell"][i][i] for i in range(3))  # This fixture is orthogonal.
    results.combine(argparse.Namespace(source=source / "trace.txt", tau=mini / "tau.csv",
                    output=output / "transport.csv", material="Synthetic", model="TestOnly",
                    conv=conv, maxiter=50, positive_means="p", carrier="n", volume_a3=volume))
    with (output / "transport.csv").open(encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    mid = rows[1]
    expected = {"S_uVK": -200, "sigma_Sm": 1e5, "PF_mWmK2": 4, "ke_open_WmK": .8, "kL_WmK": 1.2, "ZT": 1}
    need(len(rows) == 3 and all(math.isclose(float(mid[k]), v, rel_tol=1e-12) for k, v in expected.items()),
         "synthetic reference mismatch")
    # Simulate a scheduler response using the production adapter. No command execution.
    log = dest / "cutoff/point-003/run.log"
    scheduled = config.validate({"scheduler": "slurm", "jobs": [{"id": "103", "stage": "scf", "log": str(log)}]})
    answers = {"id": "synthetic", "squeue": "104|grid|PENDING|00:00|fixture|grid|2\n"
               "105|response|RUNNING|00:42|fixture|response|4\n"
               "103|cutoff|COMPLETED|00:07|fixture|cutoff/point-003|1\n"
               "106|io-check|FAILED|00:01|fixture|io-check|1"}
    snap = monitor.snapshot(scheduled, lambda argv: answers[argv[0]])
    snap.update(synthetic=True, created="示例时刻")
    config.write_json(dest / "synthetic.jobs.json", snap)
    records.record([dest / "cutoff" / point["name"] for point in scan["runs"]],
                   dest / "archive", "Synthetic", "PW", "cutoff")
    lab = build(root=dest / "archive", data=output)
    need(len(lab["tasks"]) == 1 and len(lab["tasks"][0]["runs"]) == 3, "missing comparison records")
    need(not lab["issues"], str(lab["issues"]))
    lab.update(jobSnapshot=snap, syntheticReplay=True)
    write_html(dest / "workbench.html", lab)
    hashes = {p.relative_to(dest).as_posix(): file_hash(p) for p in sorted(dest.rglob("*")) if p.is_file()}
    config.write_json(dest / "evidence.json", {"synthetic": True, "solver_executed": False, "submitted": False,
                      "scientific_release": False, "check_500K": expected, "cell_volume_A3": volume,
                      "sources": {p.relative_to(source).as_posix(): file_hash(p) for p in
                                  (mini / "cell.vasp", mini / "scf.txt", mini / "tau.csv", conv,
                                   source / "trace.txt", source / "demo.dyn1.xml")}, "sha256": hashes})
    return dest / "workbench.html"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path, help="new directory outside this checkout")
    parser.add_argument("--open", action="store_true")
    a = parser.parse_args()
    try:
        page = replay(a.dest)
    except (ValueError, OSError, ImportError) as exc:
        parser.error(str(exc))
    print("Synthetic only / 仅合成示例 · 500 K · PF 4 mW/(m K²) · ZT 1")
    print(page)
    if a.open:
        webbrowser.open(page.as_uri() + "#transport")
