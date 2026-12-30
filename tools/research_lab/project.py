"""Read the existing task, run and dashboard snapshots without opening the PBS ledger."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
import re

from .parameters import extract
from .sources import manifest, safe_text, stamp, LINK_EXT

JOB = re.compile(r"\b[1-9]\d{0,11}\.[a-zA-Z][a-zA-Z0-9_-]*\b")
ISSUE = re.compile(r"\b(?:BUG|MECH|ENV|FLOW|FB)-\d+\b")
STATES = (
    "reserved",
    "submitting",
    "unknown",
    "queued",
    "running",
    "ended",
    "technical",
    "scientific",
    "accepted",
    "failed",
    "abandoned",
    "rejected",
    "invalidated",
)
ERRORS = [
    (
        "运行环境",
        r"error while loading shared libraries|command not found|No such file or directory|"
        r"symbol lookup error|没有 /usr/bin|缺少.*(?:库|解释器)|module not found|ModuleNotFoundError",
    ),
    (
        "内存异常",
        r"memory corruption|double free|invalid pointer|SIGSEGV|segmentation fault|AddressSanitizer:",
    ),
    (
        "资源与时限",
        r"walltime .*exceed|out of memory|oom.kill|disk quota exceeded|No space left|超时终止",
    ),
    ("并行异常", r"MPI_ABORT|MPI_ERR|BAD TERMINATION"),
    ("输入或程序", r"Error in routine|Traceback \(most recent|input error|SyntaxError|格式错误|参数错误"),
    (
        "数值未收敛",
        r"convergence NOT achieved|eigenvalues not converged|iteration reached the maximum|未达.*收敛|未收敛",
    ),
    ("提交或取消", r"已取消|取消作业|提交失败|qsub.*(?:error|failed|失败)|撤销"),
]


def seconds(text):
    if re.fullmatch(r"\d{1,12}", text):
        return int(text)
    m = re.fullmatch(r"(\d{1,8}):([0-5]\d):([0-5]\d)", text)
    if not m:
        raise ValueError("资源用时格式错误")
    h, minute, second = map(int, m.groups())
    return h * 3600 + minute * 60 + second


def resources(text, cores=None):
    """One accounting record per attempt. Conflicting readings remain unaggregated."""
    if not text.strip():
        return None
    data = defaultdict(list)
    for m in re.finditer(
        r"(?im)^\s*(?:resources_used\.)?(cput|walltime|mem|Exit_status)\s*=\s*(\S+)", text
    ):
        data[m[1].lower()].append(m[2].lower())
    if not data:
        return {"problem": "未识别资源回执"}
    if any(len(set(values)) > 1 for values in data.values()):
        return {"problem": "同一作业的资源读数冲突"}
    row = {"repeated": max(map(len, data.values())) - 1}
    try:
        if data.get("exit_status"):
            row["exit"] = int(data["exit_status"][0])
        if data.get("walltime"):
            row["wall_s"] = seconds(data["walltime"][0])
            if isinstance(cores, int) and cores > 0:
                row["cores"] = cores
                row["allocated_h"] = row["wall_s"] * cores / 3600
        if data.get("cput"):
            row["cpu_h"] = seconds(data["cput"][0]) / 3600
        if data.get("mem"):
            m = re.fullmatch(r"(\d{1,19})(kb|mb|gb|b)", data["mem"][0])
            if not m:
                raise ValueError("未知内存单位")
            row["mem_mib"] = int(m[1]) * {"b": 2**-20, "kb": 2**-10, "mb": 1, "gb": 1024}[m[2]]
        return row
    except ValueError:
        return {"problem": "资源格式或单位不明"}


def task_roots(cat):
    return [
        f.parent
        for f in cat.glob(cat.root, "*/*/*/TASK.md")
        if f.parent.parts[-3] not in {"_templates", "_checks", "_管理"}
    ]


def snapshot_time(text):
    m = re.search(r"台账快照\s*·\s*(\d{4}-\d\d-\d\dT[0-9:+.Z-]+)", text)
    if m:
        try:
            dt = datetime.fromisoformat(m[1].replace("Z", "+00:00"))
            return dt.astimezone().isoformat(timespec="seconds")
        except (ValueError, OverflowError, OSError):
            pass
    return ""


def ledger_rows(cat, task, alerts):
    result, times = [], set()
    for file in cat.glob(task, "03_计算/*/README.md"):
        content = cat.optional(file)
        timestamp = snapshot_time(content)
        if timestamp:
            times.add(timestamp)
        elif content:
            cat.warn(file, "分类页缺可信快照时间，无法判断是否过期")
        for line in content.splitlines():
            if not line.startswith("| ["):
                continue
            m = re.match(
                r"\|\s*\[([^\]]+)\]\(([^)]+)\)\s*\|\s*(\w+)\s*\|\s*[\x60]?([^\x60|]+)[\x60]?\s*\|\s*(.*?)\s*\|",
                line,
            )
            if not m or m[3] not in STATES:
                cat.warn(file, "分类行格式不明，未纳入计数")
                continue
            job = m[1] if JOB.fullmatch(m[1]) else ""
            run = ""
            # Older dashboards use STATUS.md even when a corresponding run exists.
            if "/03_runs/" in m[4]:
                run = "steps/" + m[4].split("/03_runs/", 1)[-1].strip("/")
            elif m[2].startswith("../../") and m[2].endswith("/RUN.md"):
                run = m[2][6:-7]
            if run and not re.fullmatch(r"(?:steps|runs|results)/[\w./-]+", run):
                run = ""
            note = safe_text(m[5])
            if note:
                alerts.append({"text": note, "source": cat.ref(file)})
            result.append(
                {
                    "job": job,
                    "state": m[3],
                    "run": run,
                    "note": note,
                    "group": file.parent.name.split("_", 1)[-1],
                    "snapshot": timestamp,
                    "source": cat.ref(file),
                }
            )
    if len(times) > 1:
        alerts.append(
            {"text": "分类页生成时间不一致，逐条核对快照。", "source": cat.ref(task / "STATUS.md")}
        )
    return result, sorted(times)


def run_files(cat, task):
    result = {}
    for pattern in (
        "steps/*/try-*/RUN.md",
        "runs/*/RUN.md",
        "runs/individual/*/RUN.md",
        "results/*/try-*/RUN.md",
        "results/*/try-*/README.md",
    ):
        for file in cat.glob(task, pattern):
            key = file.parent.relative_to(task).as_posix()
            result.setdefault(key, file)
    return result


def upstream(key, text, known):
    links = set()
    for target in re.findall(r"\]\(([^#)]+)(?:#[^)]*)?\)", text):
        if ":" in target or "\\" in target:
            continue
        parts = key.split("/")
        for field in target.split("/"):
            if field == ".." and parts:
                parts.pop()
            elif field not in ("", "."):
                parts.append(field)
        path = "/".join(parts)
        for k in known:
            if k != key and (path == k or path.startswith(k + "/")):
                links.add(k)
    return sorted(links)


def error_hint(text):
    for i, line in enumerate(text.splitlines(), 1):
        for group, pattern in ERRORS:
            m = re.search(pattern, line, re.I)
            if m:
                return {"type": group, "line": i, "marker": safe_text(m[0], 55)}
    return None


def first_error(cat, folder, body):
    for mask in ("output/work/*.err", "output/scheduler.err", "output/work/*.log", "output/work/*.out"):
        for path in cat.glob(folder, mask):
            if path.stat().st_size > 4 * 1024**2:
                continue
            hit = error_hint(cat.optional(path))
            if hit:
                return {**hit, "source": cat.ref(path)}
    hit = error_hint(body)
    if hit:
        return {**hit, "source": cat.ref(folder / "RUN.md"), "record_only": True}
    return {"type": "待定位", "source": cat.ref(folder / "RUN.md")}


def footprint(cat, folder):
    """Logical size of regular local files only. No reading of file contents."""
    return {"bytes": sum(cat.size(p) for p in cat.walk(folder))}


def detail(cat, task, key, file, known, entries, status_text):
    folder = file.parent
    body = cat.optional(file)
    notes = []
    parms = extract(cat, folder)
    if parms["mismatch"]:
        notes.append("参数卡、实际输入或回显有差异 · " + "、".join(parms["mismatch"][:6]))
    terminal = cat.optional(folder / "terminal.json", True)
    queued = cat.optional(folder / "queued.json", True)
    submit = cat.optional(folder / "qsub.txt")
    ids = {
        v
        for v in [terminal.get("job"), queued.get("job"), *(e["job"] for e in entries)]
        if isinstance(v, str) and JOB.fullmatch(v)
    }
    ids.update(JOB.findall(submit))
    job = next(iter(ids)) if len(ids) == 1 else ""
    if len(ids) > 1:
        notes.append("多个作业号，暂停归并用量与状态")
    reported = terminal.get("reported_exit")
    code = reported if type(reported) is int else None
    inp = parms["input"]
    cores = None
    if type(inp.get("节点")) is int and type(inp.get("每节点核数")) is int:
        cores = inp["节点"] * inp["每节点核数"]
    usage = resources(cat.optional(folder / "resources.txt"), cores)
    if usage:
        usage["source"] = cat.ref(folder / "resources.txt")
        if usage.get("problem"):
            notes.append(usage["problem"])
        if len(ids) > 1 or not job:
            usage["problem"] = "作业归属待核"
        if "exit" in usage and code is not None and code != usage["exit"]:
            notes.append("回执退出码冲突")
            usage["problem"] = "退出码冲突"
            code = None
        elif code is None and job:
            code = usage.get("exit")
    if len(ids) > 1:
        code = None
    states = set(e["state"] for e in entries)
    state = next(iter(states)) if len(states) == 1 else ""
    if len(states) > 1:
        notes.append("分类页状态不一致")
    if state in ("queued", "running", "submitting"):
        ended_in_status = job and re.search(
            re.escape(job) + r".{0,100}(?:Exit_status\s*=|已退出|已结束|退出码)", status_text, re.I
        )
        if code is not None or ended_in_status:
            notes.append("已有终态线索，分类快照仍为 " + state + "，请对账")
    if code not in (None, 0) and state in ("technical", "scientific", "accepted"):
        notes.append("非零退出码与验收记录冲突")
    refs = [cat.ref(file)]
    for pattern in (
        "inputs.tsv",
        "outputs.tsv",
        "card.md",
        "card.json",
        "freeze.json",
        "terminal.json",
        "queued.json",
        "resources.txt",
        "input/params.json",
        "output/parsed.json",
        "input/plan.json",
        "output/checks.json",
        "input/*.in",
        "input/*.pbs",
        "output/*.json",
        "output/*.tsv",
        "output/work/*.out",
        "output/work/*.err",
        "output/work/*.log",
        "reviews/*.md",
        "scripts/*.py",
        "*.py",
        "figures/*",
        "output/*.png",
        "output/*.pdf",
        "outputs/*",
        "remote_transfer/server_inputs/*.in",
        "server_output/*.freq",
        "server_output/*.gp",
        "server_output/logs/*.out",
        "server_output/logs/*.stdout.txt",
        "server_output/logs/*.stderr.txt",
        "raw_mesh/*.csv",
        "raw_mesh/*.json",
    ):
        for p in cat.glob(folder, pattern):
            if cat.isfile(p) and (p.suffix.lower() in LINK_EXT | {".pbs", ".py"}):
                refs.append(cat.ref(p))
    for i in set(refs) - {None}:
        if (
            cat.files[i]["path"].endswith((".py", ".pbs", ".png", ".pdf"))
            and cat.files[i]["size"] < 16 * 1024**2
        ):
            from .sources import stable_bytes

            path = cat.root / cat.files[i]["path"]
            cat.ref(path, stable_bytes(path))
    checks = []
    for name in (
        "inputs.tsv",
        "outputs.tsv",
        "input/source.tsv",
        "input/sources.tsv",
        "upstream.tsv",
        "outputs/SHA256SUMS.txt",
    ):
        path = folder / name
        if cat.valid(path):
            refs.append(cat.ref(path))
            checks.extend(manifest(cat, path, task, folder))
    if any(c["check"] in ("长度变化", "摘要变化") for c in checks):
        notes.append("清单与实物不一致，暂停引用并复核下游")
    links = set(upstream(key, body, known))
    for c in checks:
        path = c["path"].removeprefix(cat.name(task) + "/")
        links.update(k for k in known if k != key and path.startswith(k + "/"))
    error = (
        first_error(cat, folder, body)
        if (state in ("failed", "rejected") or code not in (None, 0))
        else None
    )
    if not state and not entries and queued.get("state") == "queued":
        notes.append("有提交回执，分类快照未匹配")
    lines = [safe_text(s, 115) for s in body.splitlines() if s and not s.startswith(("#", "[", "|", ">"))]
    return {
        "key": key,
        "source": cat.ref(file),
        "updated": stamp(file.stat().st_mtime),
        "title": safe_text(body.splitlines()[0] if body else key, 120),
        "summary": next((s for s in lines if len(s) > 6), ""),
        "step": key.split("/")[-2],
        "attempt": folder.name,
        "params": parms,
        "refs": list(dict.fromkeys(i for i in refs if i is not None)),
        "links": sorted(links),
        "checks": checks,
        "job": job,
        "notes": notes,
        "state": state,
        "exit": code,
        "ambiguous_status": len(ids) > 1 or len(states) > 1,
        "usage": usage,
        "error": error,
        "issue_ids": sorted(set(ISSUE.findall(body))),
        "storage": footprint(cat, folder),
    }


def analysis_block(run):
    """A CSV row cannot overrule the linked attempt. Keep raw observations for diagnosis."""
    if run["stale"]:
        return "关联来源已变化"
    if run["ambiguous_status"]:
        return "作业或分类状态不唯一"
    if run["exit"] not in (0, None):
        return "作业非零退出"
    if run["state"] in ("failed", "rejected", "abandoned"):
        return "关联作业失败、退回或放弃"
    if run["state"] not in ("technical", "scientific", "accepted"):
        return "关联记录未结束或未完成技术核对"
    if run["job"] and run["exit"] is None:
        return "退出码缺失或回执冲突"
    if run["params"]["program_end"] is False or run["params"]["mismatch"]:
        return "程序收尾或参数回显待核"
    problem = (run["usage"] or {}).get("problem", "")
    if any(k in problem for k in ("重复", "冲突", "多个尝试", "归属")):
        return problem
    return ""


def read_task(cat, task, overview=""):
    status = task / "STATUS.md"
    body = cat.optional(status)
    alerts = []
    rows, times = ledger_rows(cat, task, alerts)
    known = run_files(cat, task)
    runs = []
    for key, file in known.items():
        related = [e for e in rows if e["run"] == key]
        try:
            run = detail(cat, task, key, file, known, related, body)
        except (ValueError, TypeError, AttributeError, KeyError, OSError, IndexError, OverflowError):
            cat.warn(file, "尝试格式不完整，请打开 RUN 原件核对")
            continue
        runs.append(run)
        for note in run["notes"]:
            alerts.append({"text": key + " · " + note, "source": run["source"], "run": key})
    byjob = defaultdict(list)
    for run in runs:
        if run["job"] and run["usage"]:
            byjob[run["job"]].append(run)
    for job, items in byjob.items():
        if len(items) > 1:
            for run in items:
                run["usage"]["problem"] = "作业在多个尝试中出现"
            alerts.append({"text": job + " · 多处资源回执，未重复累计", "source": items[0]["source"]})
    for e in rows:
        if e["run"] and e["run"] not in known:
            alerts.append({"text": (e["job"] or e["run"]) + " · 未定位 RUN 记录", "source": e["source"]})
    seen = set()
    for row in rows:
        if row["job"] and row["job"] in seen:
            alerts.append(
                {"text": row["job"] + " · 同一作业重复登记，核对原始尝试", "source": row["source"]}
            )
        seen.add(row["job"])
    files = [
        task / f
        for f in ("TASK.md", "STATUS.md", "PARAMETERS.md", "HISTORY.md", "FEEDBACK.md", "00_任务总览.md")
    ]
    refs = [i for f in files if (i := cat.ref(f)) is not None]
    latest = max([cat.files[i]["modified"] for i in refs] + [r["updated"] for r in runs], default="")
    if latest and times and latest > min(times):
        alerts.append(
            {
                "text": "本地记录比部分快照新，需核实是否同步。文件修改时间仅供提示。",
                "source": cat.ref(status),
            }
        )
    if times and overview and times[0] != overview:
        alerts.append(
            {
                "text": "总览与任务快照生成时间不同，核对分类计数。",
                "source": cat.ref(task / "00_任务总览.md"),
            }
        )
    return {
        "key": cat.name(task),
        "name": task.name,
        "material": task.parent.parent.name,
        "method": task.parent.name,
        "refs": refs,
        "snapshot": times,
        "latest": latest,
        "status": next(
            (safe_text(s, 220) for s in body.splitlines() if s.strip() and not s.startswith(("#", "["))),
            "暂无进度摘要",
        ),
        "jobs": rows,
        "runs": runs,
        "alerts": alerts,
        "storage": footprint(cat, task),
    }


def problems(cat):
    result = {}
    for path in cat.glob(cat.root, "01_问题中心/*/README.md"):
        for line in cat.optional(path).splitlines():
            m = re.match(r"- \[((?:BUG|FLOW|ENV|MECH)-\d+)\]\(([^)]+)\)\s*·\s*(.+?)\s*·\s*(.+)", line)
            if not m:
                continue
            file = path.parent / (m[1] + ".md")
            result.setdefault(
                m[1],
                {
                    "id": m[1],
                    "name": safe_text(m[3]),
                    "status": safe_text(m[4]),
                    "source": cat.ref(file if cat.valid(file) else path),
                    "group": path.parent.name.split("_", 1)[-1],
                },
            )
    return sorted(result.values(), key=lambda row: row["id"])
