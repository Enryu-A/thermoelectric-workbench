"""Named exports imported as data only. Never execute a file in a research directory."""

from __future__ import annotations

import re
from .charts import curve, finite, bands_gnu, dos, group_pdos, matdyn_frequencies
from .phonon import parse_flvec, parse_xml, xml_groups
from .sources import is_allowed, safe_text

TABLES = {
    "transport.csv",
    "plot.csv",
    "convergence.csv",
    "observations.csv",
    "ke_a.csv",
    "zt_peak.csv",
    "tau.csv",
    "strain.csv",
    "mass.csv",
    "scattering.csv",
    "kappa.csv",
    "valleys.csv",
    "mechanisms.csv",
}
SHENG = re.compile(r"BTE\.KappaTensorVsT_(CONV|RTA)$", re.I)


def sheng_chart(text, kind):
    rows = [
        [finite(v) for v in line.split()]
        for line in text.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    if not rows or any(len(r) not in (10, 11) or r[0] <= 0 for r in rows):
        raise ValueError("ShengBTE 温度张量表列数或温度无效")
    if kind == "CONV" and any(len(r) != 11 or r[-1] < 1 or r[-1] % 1 for r in rows):
        raise ValueError("CONV 缺迭代列或迭代次数无效")
    x = [r[0] for r in rows]
    if len(set(x)) != len(x):
        raise ValueError("重复温度")
    return curve(
        "晶格热导率 · " + kind,
        "kappa",
        x,
        [(key, [r[i] for r in rows]) for i, key in ((1, "xx"), (5, "yy"), (9, "zz"))],
        "温度 (K)",
        "κL (W m⁻¹ K⁻¹)",
        note="按原表保留。未核对 CONTROL、迭代上限和网格收敛，只作诊断。",
    )


def accumulation(text):
    lines = [x for x in text.splitlines() if x.strip()]
    if not lines:
        raise ValueError("累积表为空")
    head = lines.pop(0).split()
    rows = [[finite(x) for x in line.split()] for line in lines]
    if not rows or any(len(r) != len(head) for r in rows):
        raise ValueError("累积表列数或数据不完整")
    if len(head) == 3 and head[0] == "mfp_nm":
        axis = re.fullmatch(r"tc([xyz])_W/mK", head[1])
        if not axis or head[2] != "tc" + axis[1] + "%":
            raise ValueError("平均自由程与热导率方向不一致")
        return curve(
            "按平均自由程累积 · " + axis[1] + " · RTA",
            "kappa",
            [r[0] for r in rows],
            [(axis[1] * 2, [r[1] for r in rows])],
            "平均自由程 (nm)",
            "累积 κL (W m⁻¹ K⁻¹)",
            note="方向独立的平均自由程网格。第 3 列为百分比，不重复累加。",
        )
    if (
        len(head) < 5
        or head[0].lower() not in {"freq_thz", "mfp_nm", "mfp_um", "mfp_m"}
        or [v.lower() for v in head[1:5]]
        not in (
            ["tcx_w/mk", "tcy_w/mk", "tcz_w/mk", "tcv_w/mk"],
            ["xx_w/mk", "yy_w/mk", "zz_w/mk", "avg_w/mk"],
        )
    ):
        raise ValueError("累积表头单位或分量不明")
    return curve(
        "累积晶格热导率 · RTA",
        "kappa",
        [r[0] for r in rows],
        [(name, [r[i] for r in rows]) for i, name in enumerate(("xx", "yy", "zz", "平均"), 1)],
        head[0],
        "累积 κL (W m⁻¹ K⁻¹)",
        note="按 RTA 提取表读取，单独展示，与 CONV 分开。",
    )


def mode_scatter(text, lifetime):
    # Require explicit scattering columns. Missing mechanisms there may be zero-filled.
    lines = [line.split() for line in text.splitlines() if line.strip()]
    keys = (
        ["lifetime_ps"] if lifetime else ["rate_total", "rate_anharm", "rate_isotopic", "rate_boundary"]
    )
    if not lines or lines[0] != ["freq_THz", *keys] or any(len(r) != len(keys) + 1 for r in lines[1:]):
        raise ValueError("模态数据表头或分量不符")
    rows = [[finite(x) for x in r] for r in lines[1:]]
    if any(x < 0 for r in rows for x in r[1:]):
        raise ValueError("负寿命或负散射率")
    names = ["寿命"] if lifetime else ["总散射", "非谐", "同位素", "边界"]
    return curve(
        "声子寿命" if lifetime else "声子散射机制",
        "scatter",
        [r[0] for r in rows],
        [(name, [r[k] for r in rows]) for k, name in enumerate(names, 1)],
        "频率 (THz)",
        "寿命 (ps)" if lifetime else "散射率 (ps⁻¹)",
        note="按本项目 ShengBTE 提取脚本的输出口径绘制。未去除重复模式，缺失机制可能被原脚本填成零。",
    )


def tables(cat, folder, task_key, run):
    result, charts = [], []
    # Do not traverse arbitrary result folders. Limit extra discovery to the known per-temperature exports.
    paths = list(cat.children(folder))
    for sub in [*paths, *cat.children(folder / "result")]:
        if re.fullmatch(r"T\d+(?:\.\d+)?K(?:_results)?", sub.name):
            paths.extend(cat.children(sub))
    for path in paths:
        if not cat.isfile(path):
            continue
        name = path.name.lower()
        try:
            match = SHENG.fullmatch(path.name)
            scatter = name in {"lifetime_freq.dat", "scattering_rates_freq.dat"}
            if (
                match
                or scatter
                or (name.startswith("thermal_conductivity_accumulated_") and name.endswith(".dat"))
            ):
                text = cat.text(path)
                if scatter:
                    item = mode_scatter(text, name == "lifetime_freq.dat")
                elif match:
                    item = sheng_chart(text, match[1].upper())
                else:
                    item = accumulation(text)
                if path.parent != folder:
                    item["title"] += " · " + path.parent.name
                item.update(task=task_key, run=run, refs=[cat.ref(path)])
                charts.append(item)
            elif path.parent == folder and (name in TABLES or name.endswith("_mu_tau.csv")):
                # Ignore comments with absolute paths. Metadata must be supplied by the table itself.
                text = cat.text(path, 8 * 1024**2)
                payload = "\n".join(s for s in text.splitlines() if not s.lstrip().startswith("#"))
                if payload.strip():
                    result.append(
                        {
                            "task": task_key,
                            "run": run,
                            "name": path.name,
                            "source": cat.ref(path),
                            "body": payload,
                        }
                    )
        except (KeyError, ValueError, OSError, TypeError, IndexError):
            cat.warn(path, "输运文件不完整或列定义不受支持")
    return result, charts


def import_folder(cat, folder):
    """Optional flat user-selected inputs with explicit plotting metadata."""
    tables_in, charts = tables(cat, folder, "", "")
    modes = xml_groups(cat, [folder])
    config = folder / "plots.json"
    manifest = cat.optional(config, True)
    items = manifest.get("plots", [])
    if not isinstance(items, list):
        cat.warn(config, "plots 需要数组")
        return tables_in, charts, modes
    for item in items:
        try:
            refs = [cat.ref(config)]

            def read(name):
                if not isinstance(name, str) or not is_allowed(name):
                    raise ValueError("只接受同目录文件名")
                file = folder / name
                text = cat.text(file)
                if not text.strip():
                    raise ValueError("缺输入或输入为空")
                refs.append(cat.ref(file))
                return text

            name, kind = item["file"], item["kind"]
            if kind == "flvec":
                if (
                    not name.lower().endswith(".modes")
                    or not item.get("same_structure_confirmed") is True
                ):
                    raise ValueError("flvec 需确认同一结构并使用 .modes")
                s, _ = parse_xml(read(item["structure"]))
                pts = parse_flvec(read(name), s)
                for i, p in enumerate(pts, 1):
                    p.update(index=i, source=refs[-1])
                modes.append(
                    {
                        "task": "",
                        "run": "",
                        "name": name,
                        "kind": "插值 flvec",
                        "structure": s,
                        "points": pts,
                        "refs": refs,
                        "breaks": cuts(item, len(pts)),
                        "ticks": labels(item, len(pts)),
                    }
                )
                continue
            if kind == "matdyn":
                if not name.lower().endswith(".freq") or item.get("coordinates") != "2pi/alat":
                    raise ValueError("matdyn 需要 .freq 文件并确认 2pi/alat 坐标")
                br = cuts(item, 100000)
                chart = matdyn_frequencies(read(name), item.get("unit"), br)
                chart.update(
                    task="",
                    run="",
                    refs=refs,
                    title=safe_text(item.get("title") or name),
                    ticks=labels(item, len(chart["x"])),
                )
                charts.append(chart)
                continue
            zero = finite(item["zero_eV"])
            reference = item["reference"]
            if reference not in {"VBM", "Fermi", "absolute", "custom"}:
                raise ValueError("须明确能量基准")
            if kind == "bands":
                chart = bands_gnu(read(name), zero, reference=reference)
                chart["breaks"], chart["ticks"] = (
                    cuts(item, len(chart["x"])),
                    labels(item, len(chart["x"])),
                )
            elif kind == "dos":
                pdos = item.get("pdos", [])
                if not isinstance(pdos, list) or len(set(pdos)) != len(pdos) or name in pdos:
                    raise ValueError("投影文件列表存在重复项或与总 DOS 混用")
                chart = dos(read(name), [(group_pdos(p), read(p)) for p in pdos], zero, reference)
            else:
                raise ValueError("未知图类型")
            chart.update(task="", run="", refs=refs, title=safe_text(item.get("title") or name))
            charts.append(chart)
        except (KeyError, ValueError, OSError, TypeError, IndexError, AttributeError) as e:
            cat.warn(config, "跳过未核实图 · " + safe_text(e))
    return tables_in, charts, modes


def cuts(item, n):
    result = [i - 1 for i in item.get("break_before", []) if type(i) is int]
    if (
        len(result) != len(item.get("break_before", []))
        or sorted(set(result)) != result
        or any(i < 1 or i >= n for i in result)
    ):
        raise ValueError("路径断点必须是升序、不重复且在范围内")
    return result


def labels(item, n):
    result = item.get("ticks", [])
    if any(
        type(i) is not int or not 1 <= i <= n or not isinstance(s, str) or not s.strip()
        for i, s in result
    ) or [i for i, s in result] != sorted({i for i, s in result}):
        raise ValueError("路径标签无效")
    return [[i - 1, s] for i, s in result]
