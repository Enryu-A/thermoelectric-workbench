"""Read-only queue snapshots. The browser cannot choose a command, host, path or job ID."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import re
import shlex
import subprocess
import time

from .._inputs import need, STAGES
from .config import JOB_ID, read_json
from .diagnostics import hints

SLURM = {
    "PENDING": "queued", "CONFIGURING": "queued", "REQUEUED": "queued",
    "RUNNING": "running", "COMPLETING": "running", "RESIZING": "running",
    "COMPLETED": "completed", "CANCELLED": "cancelled", "REVOKED": "cancelled",
    "FAILED": "failed", "TIMEOUT": "failed", "OUT_OF_MEMORY": "failed",
    "PREEMPTED": "failed", "NODE_FAIL": "failed", "BOOT_FAIL": "failed", "DEADLINE": "failed",
}
PBS = {"Q": "queued", "H": "queued", "W": "queued", "T": "queued", "R": "running",
       "E": "running", "B": "running"}
LIMIT = 65536
MAX_ACTIVE = 300


class QueryError(RuntimeError):
    pass


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def query(p, argv):
    """Invoke a fixed read-only program with argv. SSH's remote shell gets one POSIX-quoted string."""
    key = argv[0]
    need(key in ("id", "tail", "qselect", "qstat", "squeue", "sacct"), "unsupported read command")
    cmd = [p["commands"].get(key, key), *argv[1:]]
    if p["ssh_host"]:
        cmd = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
               "-o", "ClearAllForwardings=yes", "-o", "ForwardAgent=no", "-o", "ConnectTimeout=8",
               p["ssh_host"], shlex.join(cmd)]
    try:
        proc = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              timeout=p["timeout"], check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise QueryError(key + " unavailable or timed out") from None
    if proc.returncode:
        raise QueryError(f"{key} failed (exit {proc.returncode})")
    if len(proc.stdout) > 16 * 1024 * 1024:
        raise QueryError(key + " output too large")
    return proc.stdout.decode("utf-8", errors="replace")


def job(ident, name="", state="unknown", raw="", elapsed="", submitted="", workdir="", resources="", exit_code=""):
    return dict(id=ident, name=name, state=state, raw=raw, elapsed=elapsed, submitted=submitted,
                workdir=workdir, resources=resources, exit_code=exit_code, stage="", log=None)


def parse_pbs(text, user):
    """Torque/PBS long format. Keep only the explicitly selected user's safe fields."""
    records = {}
    for block in re.split(r"(?im)^\s*Job Id:\s*", text)[1:]:
        ident, *lines = block.splitlines()
        ident = ident.strip()
        fields = {}
        key = ""
        conflict = False
        for line in lines:
            m = re.match(r"^\s+([\w.]+)\s+=\s?(.*)$", line)
            if m:
                key, value = m.groups()
                if key in fields and fields[key] != value.strip():
                    conflict = True
                fields[key] = value.strip()
            elif key and line.startswith((" ", "\t")):
                fields[key] += line.strip()
        get = lambda k: fields.get(k, "")
        if conflict or len({fields[k] for k in fields if k.lower() == "exit_status"}) > 1:
            raise QueryError("conflicting PBS fields")
        if get("Job_Owner").partition("@")[0] != user or not re.fullmatch(JOB_ID, ident):
            continue
        raw = get("job_state")
        code = get("Exit_status") or get("exit_status")
        state = PBS.get(raw, "unknown")
        if raw in ("C", "F", "X"):
            if re.search(r"cancelled|canceled|deleted by", get("comment"), re.I):
                state = "cancelled"
            elif re.fullmatch(r"-?\d+", code) and raw != "X":
                state = "completed" if int(code) == 0 else "failed"
        work = re.search(r"(?:^|,)PBS_O_WORKDIR=([^,]+)", get("Variable_List"))
        resources = ", ".join(f"{k[15:]}={v}" for k, v in fields.items()
                              if k in {"resources_used.mem", "resources_used.vmem", "resources_used.cput",
                                       "resources_used.ncpus", "resources_used.cpupercent"})
        records[ident] = job(ident, get("Job_Name"), state, raw, get("resources_used.walltime"),
                             get("qtime") or get("ctime"), get("init_work_dir") or (work[1] if work else ""),
                             resources, code)
    return records


def parse_slurm(text, accounting=False):
    """Parse explicit squeue format or sacct -P. Attach batch peak memory to the allocation."""
    result, rss = {}, {}
    for line in text.splitlines():
        if not line.strip():
            continue
        fields = [v.strip() for v in line.split("|")]
        if len(fields) != (9 if accounting else 7):
            raise QueryError("unrecognized Slurm columns")
        ident, name, raw, elapsed, submit, directory, cpus = fields[:7]
        memory, code = fields[7:] if accounting else ("", "")
        if "." in ident:
            if ident.endswith(".batch") and memory:
                rss[ident.split(".")[0]] = memory
            continue
        if not re.fullmatch(JOB_ID, ident):
            continue
        key = raw.partition(" ")[0].rstrip("+")
        state = SLURM.get(key, "unknown")
        if state == "completed" and code and code != "0:0":
            state = "failed" if re.fullmatch(r"\d+:\d+", code) else "unknown"
        result[ident] = job(ident, name, state, raw, elapsed, submit, directory, "CPUs=" + cpus, code)
        if memory:
            rss[ident] = memory
    for ident in result.keys() & rss.keys():
        result[ident]["resources"] += ", MaxRSS=" + rss[ident]
    return result


def queue(p, ask, notes):
    user = ask(["id", "-un"]).strip()
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", user):
        raise QueryError("cannot establish current account")
    ids = [j["id"] for j in p["jobs"]]
    rows = {}
    if p["scheduler"] == "pbs":
        # qstat -u omits full attributes on Torque. Select own jobs, then request details by ID.
        if p["pbs_discovery"] == "qstat":
            lines = ask(["qstat", "-u", user]).splitlines()
            active = [s.split()[0] for s in lines if re.match(r"^\s*\d", s)]
        else:
            active = ask(["qselect", "-u", user]).split()
        if any(not re.fullmatch(JOB_ID, x) or not x[0].isdigit() for x in active):
            raise QueryError("invalid qselect response")
        if len(active) > MAX_ACTIVE:
            notes.append("Only the first 300 active jobs are shown.")
        if active:
            selected = set(active[:MAX_ACTIVE])
            owned = parse_pbs(ask(["qstat", "-f", *active[:MAX_ACTIVE]]), user)
            rows.update({k: v for k, v in owned.items() if k in selected or k.partition(".")[0] in selected})
            if not rows:
                raise QueryError("no owned PBS records in qstat response")
        if p["history"] and p["pbs_style"] == "select":
            missing = [x for x in ids if x not in rows]
            if missing:
                try:
                    rows.update(parse_pbs(ask(["qstat", "-xf", *missing]), user))
                except QueryError as exc:
                    notes.append(str(exc))
    else:
        live = ask(["squeue", "--noheader", "--array", "--user", user, "--format=%i|%j|%T|%M|%V|%Z|%C"])
        if p["history"]:
            try:
                argv = ["sacct", "-n", "-P", "--user", user,
                        "--format=JobID,JobName,State,Elapsed,Submit,WorkDir,AllocCPUS,MaxRSS,ExitCode"]
                if ids:
                    argv.extend(["--jobs", ",".join(ids)])
                rows.update(parse_slurm(ask(argv), True))
            except QueryError as exc:
                notes.append(str(exc))
        rows.update(parse_slurm(live))
    return rows


def same_process(record):
    """Match Linux process id and start tick. Never probe a process by signalling it."""
    if not record.is_file() or record.is_symlink():
        return False
    prior = record.read_text(encoding="ascii").strip()
    pid = prior.partition(" ")[0]
    if not pid.isdecimal():
        return False
    current = Path("/proc", pid, "stat").read_text(encoding="ascii").strip()
    old, new = (s.rpartition(") ")[2].split() for s in (prior, current))
    return len(old) > 19 and len(new) > 19 and old[19] == new[19] and new[0] not in ("Z", "X")


def local_rows(p):
    rows = {}
    for cfg in p["jobs"]:
        ident = cfg["id"]
        row = job(ident, cfg.get("name", ident))
        rows[ident] = row
        if not cfg.get("workdir"):
            continue
        folder = Path(cfg["workdir"])
        row["workdir"] = str(folder)
        try:
            record = read_json(folder / "run.json")
            if record.get("format") != "teflow/run-1" or record["scheduler"] != "local":
                continue
            row["stage"] = record["stage"] if record["stage"] in STAGES else ""
            row["resources"] = f"ranks={record['ranks']}, threads={record['threads']}"
            start = (folder / "run.started/utc").read_text(encoding="ascii").strip()
            row["submitted"] = start
            row["raw"] = "started, no exit record"
            status = folder / "run.status"
            if not status.exists() and same_process(folder / "run.started/process"):
                row.update(state="running", raw="local process",
                           elapsed=f"{max(0, round(time.time() - datetime.fromisoformat(start.replace('Z', '+00:00')).timestamp()))} s")
                continue
            code = status.read_text(encoding="ascii").strip()
            if re.fullmatch(r"\d+", code):
                seconds = status.stat().st_mtime - datetime.fromisoformat(start.replace("Z", "+00:00")).timestamp()
                row.update(exit_code=code, raw="shell exit", state="completed" if code == "0" else "failed",
                           elapsed=f"{max(0, round(seconds))} s")
        except (OSError, UnicodeError, KeyError, ValueError, TypeError, AttributeError):
            continue
    return rows


def snapshot(p, ask=None):
    notes = []
    ask = ask or (lambda argv: query(p, argv))
    scheduler = p["scheduler"]
    rows = local_rows(p) if scheduler == "local" else queue(p, ask, notes)
    budget = time.monotonic() + max(p["timeout"], 20)
    for cfg in p["jobs"]:
        ident = cfg["id"]
        # A short numeric PBS id may correspond to one full server-qualified id.
        matches = [x for x in rows if x.partition(".")[0] == ident] if scheduler == "pbs" else []
        key = matches[0] if len(matches) == 1 else ident
        row = rows.setdefault(key, job(ident))
        row["stage"] = cfg.get("stage", row["stage"])
        for field in ("name", "workdir"):
            if not row[field]:
                row[field] = cfg.get(field, "")
        path = cfg.get("log")
        if scheduler == "local" and not path and cfg.get("workdir"):
            path = str(Path(cfg["workdir"]) / "run.log")
        if not path:
            continue
        try:
            if p["ssh_host"]:
                if time.monotonic() > budget:
                    raise QueryError("tail time budget")
                text = ask(["tail", "-c", str(LIMIT), "--", path])
            else:
                f = Path(path)
                if not f.is_file() or f.is_symlink():
                    raise QueryError("not a log file")
                with f.open("rb") as stream:
                    stream.seek(max(0, f.stat().st_size - LIMIT))
                    text = stream.read(LIMIT).decode("utf-8", errors="replace")
            row["log"] = hints(text, row["stage"], p["tail_lines"])
        except (OSError, QueryError):
            notes.append(ident + " · log unavailable")
    return {"format": "teflow/jobs-1", "created": now(), "scheduler": scheduler, "jobs": list(rows.values()),
            "notes": notes, "scientific_release": False}
