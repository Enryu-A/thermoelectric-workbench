"""Collect explicit scan points. Trend assessment is performed on the displayed sequence."""

from __future__ import annotations

from collections import defaultdict

from .charts import finite
from .parameters import UNPARSED, signature, planned, parse_input, parse_output

SCF_METRICS = {
    "energy": ["总能量 / 原子", "meV/atom"],
    "gap": ["采样带隙", "meV"],
    "force": ["原子力分量", "Ry/bohr"],
    "stress": ["应力分量", "kbar"],
    "edge": ["Γ 带边相对 VBM", "meV"],
}
AXES = {"ecutwfc": "波函数截断能 (Ry)", "ecutrho": "电荷密度截断能 (Ry)", "mesh": "k 网格 (n³)"}


def point(cat, task, run, source, metrics, card_file, ident, echo_path=None):
    card = cat.optional(card_file, True)
    if not card or not metrics:
        raise ValueError("缺少 SCF 参数或读数")
    nat = len(card["positions"])
    p = planned(card)
    mesh = card["mesh"]
    if not nat or len(mesh) != 3 or len(set(mesh)) != 1 or type(mesh[0]) is not int or mesh[0] < 1:
        raise ValueError("自动一维扫参只支持等边网格")
    fixed = {k: card.get(k) for k in ("positions", "cell", "species", "assets", "offset")}
    actual = card_file.parent / "scf.in"
    file_params = parse_input(cat.text(actual), scf=True) if cat.isfile(actual) else {}
    why = []
    if UNPARSED in file_params:
        why.append("存在未展开或重复的输入卡片，固定条件待核")
    # Compare the actual input even for fields absent from every parameter card.
    missing = (p.keys() | AXES.keys()) - file_params.keys()
    if missing:
        why.append("实际输入缺项 " + "、".join(sorted(missing)))
    mismatches = {k for k in p.keys() & file_params.keys() if p[k] != file_params[k]}
    if file_params.get("nat", nat) != nat:
        mismatches.add("nat")
    if str(file_params.get("calculation", "scf")).lower() != "scf":
        mismatches.add("calculation")
    if mismatches:
        why.append("卡片与输入不符 " + "、".join(sorted(mismatches)))
    if any(type(p.get(k)) not in (int, float) or p[k] <= 0 for k in ("ecutwfc", "ecutrho")):
        why.append("缺少有效的截断能参数")
    refs = [source, card_file, actual]
    echo_path = echo_path or source.with_name("parsed.json")
    if cat.isfile(echo_path):
        refs.append(echo_path)
        echo = cat.optional(echo_path, True)
        try:
            shown = parse_output(echo)
        except (TypeError, AttributeError, ValueError):
            shown = {}
        if not shown or echo.get("end_marker") is False:
            why.append("回显无效或缺程序收尾")
        for k in sorted(file_params.keys() & shown.keys()):
            if file_params[k] != shown[k]:
                why.append("回显与实际输入不符 " + k)
    p.update({k: v for k, v in file_params.items() if k not in p})
    p["结构与赝势"] = signature(fixed)
    p["mesh"] = mesh[0]
    values = {
        "energy": finite(metrics["energy_Ry"]) * 13605.693123 / nat,
        "gap": finite(metrics["gap_eV"]) * 1000,
        "force": [finite(x) for x in metrics["forces_Ry_bohr"]],
        "stress": [finite(x) for x in metrics["stress_kbar"]],
        "edge": [finite(x) * 1000 for x in metrics["Gamma_rel_VBM_eV"]],
    }
    if len(values["force"]) != 3 * nat or len(values["stress"]) != 9 or not values["edge"]:
        raise ValueError("力、应力或带边维数不符")
    if run["exit"] != 0 or run["state"] not in ("technical", "scientific", "accepted"):
        why.append("作业退出未核实或未通过")
    if any(x["check"] in ("长度变化", "摘要变化") for x in run["checks"]):
        why.append("来源发生变化")
    return {
        "id": ident,
        "run": run["key"],
        "params": p,
        "values": values,
        "why": "、".join(why),
        "refs": [cat.ref(f) for f in refs if cat.isfile(f)],
    }


def scf_scans(cat, task, runs):
    sets, cache = defaultdict(list), {}
    for run in sorted(runs, key=lambda r: r["key"]):
        key = run["key"]
        folder = task / key
        source = folder / "output/scf.json"
        plan_path = folder / "input/plan.json"
        if cat.valid(source):
            try:
                row = point(
                    cat, task, run, source, cat.optional(source, True), folder / "input/params.json", key
                )
                cache[key] = row
                sets[(key.rsplit("/", 1)[0], "")].append(row)
            except (KeyError, IndexError, TypeError, ValueError, OSError):
                cat.warn(source, "SCF 指标或卡片不全")
        if not cat.valid(plan_path):
            continue
        plan = cat.optional(plan_path, True)
        points = plan.get("points")
        if (
            not isinstance(points, list)
            or not points
            or not all(isinstance(it, dict) and {"w", "r", "k", "input"} <= it.keys() for it in points)
        ):
            continue
        varying = [k for k in ("k", "w", "r") if len({str(it[k]) for it in points}) > 1]
        if not varying:
            continue
        axis = {"k": "mesh", "w": "ecutwfc", "r": "ecutrho"}[varying[0]]
        rows = sets[(key, axis)]
        metrics_path = folder / "output/metrics.json"
        values = cat.optional(metrics_path, True).get("values", {})
        for i, item in enumerate(points, 1):
            name = "pt" + str(i)
            key_pt = key + "/" + name
            try:
                if item["input"] != name + "/scf.in":
                    raise ValueError("计划点序不符")
                path = folder / "results" / name / "output/scf.json"
                data = cat.optional(path, True)
                if not data:
                    path = metrics_path
                    data = values[str(i)]
                echo_path = folder / "results" / name / "output/parsed.json"
                row = point(
                    cat, task, run, path, data, folder / "input" / name / "params.json", key_pt, echo_path
                )
                row["refs"].append(cat.ref(plan_path))
                for key_hash, filename in (("card", "params.json"), ("sha256", "scf.in")):
                    ref = cat.ref(folder / "input" / name / filename)
                    if key_hash in item and (
                        ref is None or item[key_hash] != cat.files[ref].get("sha256")
                    ):
                        row["why"] = "计划摘要与输入或参数卡不符"
                if any(
                    row["params"][k] != item[v]
                    for k, v in (("mesh", "k"), ("ecutwfc", "w"), ("ecutrho", "r"))
                ):
                    row["why"] = "档位与计划不一致"
                cache[key_pt] = row
            except (KeyError, ValueError, IndexError, TypeError, OSError):
                row = {
                    "id": key_pt,
                    "run": key,
                    "params": {"mesh": item["k"], "ecutwfc": item["w"], "ecutrho": item["r"]},
                    "values": {},
                    "why": "缺少或无法匹配该档实测",
                    "refs": [cat.ref(plan_path)],
                }
            rows.append(row)
        ref = str(plan.get("reference", "")) + (
            "/" + str(plan["reference_point"]) if plan.get("reference_point") else ""
        )
        if ref in cache:
            rows.append({**cache[ref], "reuse": True})
        elif ref:
            for row in rows:
                row["why"] = row["why"] or "未定位计划引用的对照档"
        # A joint harder reference is a useful contrast. It is never a point in a single-factor fit.
        if rows:
            baseline = rows[0]["params"]
            for row in rows:
                row["joint"] = any(baseline.get(k) != row["params"].get(k) for k in AXES if k != axis)
    for (name, axis), rows in sets.items():
        if len(rows) < 2:
            continue
        unplanned = not axis
        if unplanned:
            varied = [k for k in AXES if len({str(r["params"].get(k)) for r in rows}) > 1]
            if len(varied) != 1:
                continue
            axis = varied[0]
        if not all(axis in r["params"] for r in rows):
            continue
        scheduled = [finite(r["params"][axis]) for r in rows if not r.get("joint") and not r.get("reuse")]
        unsorted = not unplanned and any(b <= a for a, b in zip(scheduled, scheduled[1:]))
        ordered = sorted(
            ({**r, "x": finite(r["params"][axis])} for r in rows),
            key=lambda r: (r.get("joint", False), r["x"]),
        )
        yield {
            "task": cat.name(task),
            "name": name + " · " + AXES[axis],
            "axis": axis,
            "xlabel": AXES[axis],
            "points": ordered,
            "metrics": SCF_METRICS,
            "partial": unplanned or unsorted,
            "scope": (
                "缺少明确扫描计划，仅展示趋势。"
                if unplanned
                else "计划档位重复或倒序，仅展示趋势。"
                if unsorted
                else ""
            )
            + "按参数值排序。单列联合对照。多分量取最大对应分量差，阈值由研究者设定。",
        }


def vibrations(cat, task, run):
    folder = task / run["key"]
    file = folder / "output/extracted_values.json"
    raw = cat.optional(file, True)
    if not raw.get("k") or "epsilon_inf" not in raw:
        return None
    metrics = {"epsilon": ["高频介电响应", "无量纲"], "born": ["Born 对角和的平均值", "e"]}
    variants = raw.get("freq_thz", {})
    for v in variants:
        metrics[v] = ["Γ 全部频率 · " + v, "THz"]
        metrics[v + "_signed2"] = ["最低支有符号频率平方 · " + v, "THz²"]
    rows = []
    for i, k in enumerate(raw["k"]):
        values = {
            "epsilon": finite(raw["epsilon_inf"][i]),
            "born": finite(raw["born_raw_sum_mean_diag"][i]),
        }
        for v, frequencies in variants.items():
            modes = [finite(y) for y in frequencies[i]]
            values[v] = modes
            values[v + "_signed2"] = min(modes) * abs(min(modes))
        rows.append(
            {
                "id": f"k{k}",
                "run": run["key"],
                "x": finite(k),
                "params": {"mesh": k},
                "values": values,
                "why": "",
                "refs": [cat.ref(file)],
            }
        )
    return {
        "task": cat.name(task),
        "name": "Γ 声子与极性响应",
        "axis": "mesh",
        "xlabel": AXES["mesh"],
        "points": rows,
        "metrics": metrics,
        "scope": "已有诊断表，固定参数需回查上游。按支序比较，跨简并或交叉不代表同一振型。",
        "partial": True,
    }


def collect(cat, task, runs):
    data = []
    try:
        data.extend(scf_scans(cat, task, runs))
    except (ValueError, TypeError, KeyError, IndexError):
        cat.warn(task, "扫描计划不完整")
    for run in runs:
        try:
            series = vibrations(cat, task, run)
            if series:
                data.append(series)
        except (ValueError, TypeError, KeyError, IndexError):
            cat.warn(task / run["key"], "声子收敛表维数或数值无效")
    return data
