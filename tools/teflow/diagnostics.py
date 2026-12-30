"""Separate bounded tail hints from full-file, stage-aware evidence."""
from __future__ import annotations

from pathlib import Path
import re

from .. import _inputs as core
from ..research_lab.transport import sheng_chart
from ..research_lab.charts import finite

FAIL = re.compile(
    r"error in routine|forrtl: severe|fatal error|MPI_ABORT|segmentation fault|"
    r"out of memory|oom.kill|DUE TO TIME LIMIT|maximum cpu time exceeded|"
    r"error while loading shared libraries|BRMIX: very serious|ZBRENT: fatal|"
    r"not converged|convergence (?:has )?not (?:been )?(?:achieved|reached)|"
    r"did not converge|failed to converge|maximum number of steps has been reached|"
    r"^\s*(?:killed|ERROR[: ])", re.I)
START = re.compile(r"^[ \t]*(?:Program\s+([a-z0-9_]+)\s+v|vasp\.\d|ShengBTE\s+v)", re.I | re.M)
DONE = re.compile(r"^[ \t]*JOB DONE\.[ \t]*$", re.M)
EPW_DONE = re.compile(r"^\s*Total program execution[ \t]*\n\s*EPW\s*:[^\n]*CPU[^\n]*WALL", re.M)
VASP_DONE = re.compile(r"General timing and accounting information(?:s)? for this job", re.I)
NUM = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[DEde][+-]?\d+)?"


def redact(line):
    if re.search(r"password|passwd|authorization|bearer |token|credential|(?:ssh|private|api)[ _-]?key|"
                 r"secret|variable_list|^.{0,12}(?:export |env )", line, re.I):
        return "[redacted]"
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", line)[:500]


def hints(text, stage="", lines=40):
    """Hints only. No completion or convergence inference from an exit code or partial file."""
    text = text.replace("\r", "")
    starts = list(START.finditer(text))
    if starts:
        text = text[starts[-1].start():]
    engine = core.STAGES.get(stage, {}).get("exe", "")
    program = ((starts[-1][1] or starts[-1][0]).lower().strip() if starts else "")
    if not engine:
        if program.startswith("vasp."):
            engine = "vasp_std"
        elif program.startswith("shengbte"):
            engine = "ShengBTE"
        else:
            engine = {"pwscf": "pw.x", "phonon": "ph.x", "epw": "epw.x"}.get(program, "")
    records = text.splitlines()
    faults = [redact(s.strip()) for s in records if FAIL.search(s)][-6:]
    if engine == "epw.x":
        ended = bool(EPW_DONE.search(text))
    elif engine == "vasp_std":
        ended = bool(VASP_DONE.search(text))
    elif engine.endswith(".x"):
        ended = bool(DONE.search(text))
    else:
        ended = False
    convergence = "unknown"
    if faults:
        convergence = "check-error"
    elif engine == "pw.x" and stage in ("scf", "relax", "vc-relax"):
        cycle = re.split(r"Self-consistent Calculation|iteration #\s*1\b", text, flags=re.I)[-1]
        if re.search(r"convergence has been achieved", cycle, re.I):
            convergence = "scf-marker"
    elif engine == "vasp_std" and "reached required accuracy" in text:
        convergence = "ionic-marker"
    elif engine == "epw.x" and re.search(r"^\s*IBTE is converged with value for", text, re.M):
        convergence = "ibte-marker"
    # Only explicit completed counts support a fraction. Iteration limits are not goals.
    steps = re.findall(r"^\s*(?:completed|finished)\s+(?:steps?\s+)?(\d+)\s*(?:of|/)\s*(\d+)\s*(?:steps?)?\s*$",
                       text, re.I | re.M)
    progress = None
    if steps:
        done, total = map(int, steps[-1])
        if 0 <= done <= total and total:
            progress = {"completed": done, "total": total}
    events = re.findall(r"^\s*((?:iteration\s*#?\s*\d+|DAV:\s*\d+|RMM:\s*\d+|"
                        r"Calculation of q\s*=|Solving.*BTE|BFGS Geometry Optimization|"
                        r"End of self-consistent calculation|writing output data file)[^\n]*)", text, re.M | re.I)
    return dict(engine=engine, stage=stage, end_marker=ended, convergence=convergence,
                progress=progress, last_step=redact(events[-1]) if events else "",
                errors=faults, tail=[redact(x) for x in records[-lines:]], scientific_release=False)


def inspect(stage, source, maxiter=None):
    path = Path(source)
    exe = core.STAGES[stage]["exe"]
    if exe in ("pw.x", "ph.x", "epw.x"):
        key = {"epw.x": "epw", "ph.x": "ph"}.get(exe, "nscf" if stage == "epw-nscf" else stage)
        result = core.epw_tools()["parse"](path, key)
        return result | {"requested_stage": stage}
    before = path.stat()
    raw = path.read_bytes()
    after = path.stat()
    core.need(before.st_size == after.st_size == len(raw) and before.st_mtime_ns == after.st_mtime_ns
              and before.st_ino == after.st_ino and raw.strip() and b"\0" not in raw, "empty, binary or changing output")
    text = raw.decode("utf-8-sig").replace("\r", "")
    issues, values = [], {}
    report = {"stage": stage, "source": {"file": path.name, "sha256": core.sha(raw)},
              "scientific_release": False, "issues": issues, "values": values}
    if stage == "shengbte":
        core.need(path.name == "BTE.KappaTensorVsT_CONV", "provide BTE.KappaTensorVsT_CONV, not sg/RTA")
        chart = sheng_chart(text, "CONV")
        steps = [int(finite(s.split()[-1])) for s in text.splitlines() if s.strip() and not s.lstrip().startswith("#")]
        values.update(T_K=chart["x"], iterations=steps, **{s["name"] + "_WmK": s["y"] for s in chart["series"]})
        if not core.positive(maxiter) or max(steps) >= maxiter:
            issues.append("check CONTROL maxiter: missing or iteration cap reached")
        if any(v < 0 for s in chart["series"] for v in s["y"]):
            issues.append("negative diagonal conductivity")
        report.update(end_marker=None, scope="CONV table only. Check temperature coverage, run end and convergence.")
    else:
        starts = list(START.finditer(text))
        if starts:
            text = text[starts[-1].start():]
        info = hints(text, stage)
        issues.extend(info["errors"])
        end = VASP_DONE if exe == "vasp_std" else DONE
        endings = list(end.finditer(text))
        if len(endings) != 1:
            issues.append("missing or repeated termination marker")
        elif re.search(r"^\s*(?:Iteration\s+\d+|free\s+energy\s+TOTEN|Reading input|iteration #|Program )",
                       text[endings[0].end():], re.I | re.M):
            issues.append("new calculation after end marker")
        report.update(end_marker=info["end_marker"], scope="Log markers only. Verify output files and convergence.")
        if exe == "vasp_std":
            energies = re.findall(r"free\s+energy\s+TOTEN\s*=\s*(" + NUM + r")\s+eV\b", text, re.I)
            if not starts or not starts[-1][0].strip().lower().startswith("vasp."):
                issues.append("missing VASP banner")
            if energies:
                values["free_energy_eV"] = finite(energies[-1])
            else:
                issues.append("missing final TOTEN")
            values["ionic_stop"] = "reached required accuracy" in text
            if stage == "vasp-relax" and not values["ionic_stop"]:
                issues.append("missing ionic stop")
            last_ionic = re.split(r"Iteration\s+\d+\(\s*1\s*\)", text, flags=re.I)[-1]
            values["electronic_stop"] = bool(re.search(r"aborting loop because EDIFF is reached", last_ionic, re.I))
            cutoffs = re.findall(r"\bENCUT\s*=\s*(" + NUM + r")\s+eV", text, re.I)
            if cutoffs:
                values["ENCUT_eV"] = finite(cutoffs[-1])
            if stage in {"vasp-relax", "vasp-scf", "vasp-strain", "vasp-ifc2", "vasp-ifc3"} and not values["electronic_stop"]:
                issues.append("electronic EDIFF evidence not found")
        else:
            expected = {"bands-pp": "bands", "dos": "dos", "projwfc": "projwfc",
                        "q2r": "q2r", "matdyn": "matdyn"}[stage]
            if not starts or (starts[-1][1] or "").lower() != expected:
                issues.append("check final program banner")
    return report | {"ok": not issues}
