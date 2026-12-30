"""Strict, explicit settings. Paths to local run trees resolve against the profile."""
from __future__ import annotations

import json
from pathlib import Path
import re

from .._inputs import STAGES, need, positive, unique

EXECUTABLES = {info["exe"] for info in STAGES.values()}
COMMANDS = {"squeue", "sacct", "qstat", "qselect"}
JOB_ID = r"[A-Za-z0-9][A-Za-z0-9_.+\[\]-]{0,119}"
LABEL = r"[A-Za-z][A-Za-z0-9_-]{0,62}"
DEFAULTS = dict(
    scheduler="local", run_root="runs", queue="", nodes=1, ranks=1, threads=1,
    memory_mb=0, walltime="01:00:00", launcher=[], executables={}, environment={},
    pbs_style="torque", pbs_discovery="qselect", ssh_host="", commands={}, jobs=[], history=False,
    refresh_seconds=0, timeout=15, tail_lines=40,
)


def reject_nonfinite(token):
    raise ValueError("non-finite JSON number: " + token)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=unique,
                      parse_constant=reject_nonfinite)


def write_json(path, data):
    with Path(path).open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(data, stream, allow_nan=False, ensure_ascii=False, indent=2)
        stream.write("\n")


def plain(value):
    return isinstance(value, str) and value.strip() and not re.search(r"[\x00-\x1f\x7f]", value)


def validate(raw):
    need(isinstance(raw, dict), "profile must be a JSON object")
    need(not raw.keys() - DEFAULTS.keys(), f"unsupported settings: {sorted(raw.keys() - DEFAULTS.keys())}")
    p = DEFAULTS | raw
    need(p["scheduler"] in ("local", "pbs", "slurm"), "scheduler: local / pbs / slurm")
    need(p["pbs_style"] in ("torque", "select"), "pbs_style: torque / select")
    need(p["pbs_discovery"] in ("qselect", "qstat"), "pbs_discovery: qselect / qstat")
    need(plain(p["run_root"]), "invalid run_root")
    need(p["queue"] == "" or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", p["queue"]), "invalid queue")
    need(re.fullmatch(r"\d{1,5}:[0-5]\d:[0-5]\d", p["walltime"])
         and int(p["walltime"].replace(":", "")) > 0, "walltime must be positive HH:MM:SS")
    for k in ("ranks", "nodes", "threads", "timeout", "tail_lines"):
        need(positive(p[k]), k + " must be a positive integer")
    need(p["timeout"] <= 120 and p["tail_lines"] <= 200, "timeout <= 120 s, tail_lines <= 200")
    need(p["ranks"] % p["nodes"] == 0, "ranks must be divisible by nodes")
    need(p["scheduler"] != "local" or p["nodes"] == 1, "local uses one node")
    need(type(p["memory_mb"]) is int and p["memory_mb"] >= 0, "invalid memory_mb")
    need(type(p["refresh_seconds"]) is int and
         (p["refresh_seconds"] == 0 or 15 <= p["refresh_seconds"] <= 86400),
         "refresh_seconds: 0 (manual) or 15..86400")
    need(type(p["history"]) is bool, "history must be boolean")
    need(isinstance(p["launcher"], list) and all(plain(s) for s in p["launcher"]), "launcher requires an argv list")
    need(all("{" not in x.replace("{ranks}", "") and "}" not in x.replace("{ranks}", "")
             for x in p["launcher"]), "only {ranks} may appear in launcher")
    for field, keys in (("executables", EXECUTABLES), ("commands", COMMANDS)):
        values = p[field]
        need(isinstance(values, dict) and values.keys() <= keys and
             all(plain(x) and not x.startswith("-") for x in values.values()), f"invalid {field}")
    for key, value in p["commands"].items():
        need(value == key or (re.fullmatch(r"/[A-Za-z0-9_./+-]+", value)
                               and value.endswith("/" + key) and ".." not in value.split("/")),
             f"expected absolute path to {key}")
    env = p["environment"]
    need(isinstance(env, dict), "environment must be an object")
    for key, value in env.items():
        need(re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", key) and plain(value)
             and not re.search(r"PASS(WOR)?D|TOKEN|SECRET|PRIVATE|CREDENTIAL|KEY$|^BASH_ENV$|^ENV$", key, re.I),
             "invalid environment key, value or credential-like setting")
    need("OMP_NUM_THREADS" not in env, "set threads instead of OMP_NUM_THREADS")
    host = p["ssh_host"]
    need(host == "" or (re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", host)
                        and p["scheduler"] != "local"), "use an SSH config alias with pbs or slurm")
    need(isinstance(p["jobs"], list) and len(p["jobs"]) <= 100, "jobs requires a list of at most 100 entries")
    ids = set()
    for job in p["jobs"]:
        need(isinstance(job, dict) and job.keys() <= {"id", "stage", "name", "log", "workdir"},
             "job keys: id / stage / name / log / workdir")
        ident = job["id"]
        need(re.fullmatch(JOB_ID, ident) and ident not in ids, "invalid or repeated job id")
        ids.add(ident)
        if p["scheduler"] != "local":
            need(re.fullmatch(r"\d+(?:_\d+|\[\d*\])?(?:\.[\w.-]+)?", ident), "invalid scheduler job id")
        need("stage" not in job or job["stage"] in STAGES, "unknown stage")
        for key in ("log", "name", "workdir"):
            need(key not in job or plain(job[key]), "invalid job " + key)
        if host and "log" in job:
            need(job["log"].startswith("/") and ".." not in job["log"].split("/"),
                 "remote log must be an explicit absolute path")
    return p


def load(path=None, **overrides):
    base = Path.cwd()
    raw = {}
    if path:
        path = Path(path).resolve(strict=True)
        raw, base = read_json(path), path.parent
    p = validate(raw | {k: v for k, v in overrides.items() if v is not None})
    p["run_root"] = (base / p["run_root"]).resolve()
    if not p["ssh_host"]:
        p["jobs"] = [dict(job, **{k: str((base / job[k]).absolute()) for k in ("log", "workdir") if k in job})
                     for job in p["jobs"]]
    return p
