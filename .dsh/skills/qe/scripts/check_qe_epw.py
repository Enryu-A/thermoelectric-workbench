"""QE 7.0 / EPW 5.4.1 常规 Γ 中心全网格的前置核对。只读，不判定输运收敛。"""
import argparse
import math
from pathlib import Path
import posixpath
import re

from check_qe_input import compare_pw_output, inspect
from parse_qe import parse
from qe_common import NUMBER, flag, group_from, integer, number, positive, read, run


def grid(params, name):
    return [integer(params.get(name + str(i), "0")) for i in range(1, 4)]


def check_domain(point, j, issues, source="NSCF"):
    if any(not 0 <= x < 1 for x in point):
        issues.append(f"BUG-007 · {source} 第 {j} 点 {point} 超出 EPW 5.4.1 要求的 [0,1)")
        return False
    return True


def crystal_points(rows, nk, issues):
    total = math.prod(nk)
    if len(rows) != total:
        issues.append(f"粗 k 网格要求 {total} 点，输入有 {len(rows)} 点")
        return
    seen = set()
    for j, row in enumerate(rows, 1):
        point = [number(s) for s in row[:3]]
        if not check_domain(point, j, issues):
            return
        xyz = [x*n for x, n in zip(point, nk)]
        if any(abs(x-round(x)) > 1e-5 for x in xyz):
            issues.append(f"第 {j} 点偏离 Γ 中心电子粗网格")
            return
        key = tuple(round(x) % n for x, n in zip(xyz, nk))
        if key in seen:
            issues.append(f"第 {j} 点与其他点周期等价，网格缺点")
            return
        seen.add(key)
        if not math.isclose(number(row[3]), 1 / total, abs_tol=5.1e-9, rel_tol=1e-6):
            issues.append(f"第 {j} 点未按项目约定使用 1/N 等权")
            return


def output_points(text, rows, issues, warnings):
    # QE 常同时打印笛卡尔和晶体坐标。只取独立标题后的晶体坐标。
    parts = re.split(r"^[ \t]*cryst\.\s*coord\.[ \t]*$", text, flags=re.I | re.M)
    if len(parts) < 2:
        warnings.append("输出未列晶体坐标，只核实点数，需核对 XML 内坐标与顺序")
        return
    pattern = (rf"^\s*k\(\s*(\d+)\)\s*=\s*\(\s*({NUMBER})\s+({NUMBER})\s+({NUMBER})"
               rf"\s*\),\s*wk\s*=\s*({NUMBER})")
    found = re.findall(pattern, parts[-1], flags=re.M | re.I)
    if len(found) != len(rows):
        issues.append("NSCF 输出晶体坐标数量与输入不符")
        return
    for i, (row, actual) in enumerate(zip(rows, found), 1):
        point = [number(s) for s in actual[1:4]]
        if not check_domain(point, i, issues, "NSCF 输出"):
            return
        if int(actual[0]) != i or any(abs(number(a)-b) > 1e-6 for a, b in zip(row[:3], point)):
            issues.append(f"NSCF 输出第 {i} 点顺序或坐标不符")
            return


def check_windows(params, nbnd, issues, warnings):
    dim = integer(params.get("nbndsub", "0"))
    skipped = params.get("bands_skipped", "").strip()
    exclude = set()
    if skipped:
        match = re.fullmatch(r"exclude_bands\s*=\s*([\d, \-]+)", skipped, re.I)
        if not match:
            raise ValueError("无法核对 bands_skipped，请提供 exclude_bands 列表")
        for token in match[1].split(","):
            limits = token.strip().split("-")
            a, b = integer(limits[0].strip()), integer(limits[-1].strip())
            if len(limits) > 2 or a > b or b > nbnd:
                raise ValueError("exclude_bands 越界")
            exclude.update(range(a, b+1))
    if dim > 200:
        issues.append("nbndsub 超过 QE 7.0 标准源码中 200 的上限，请核实版本")
    if dim > nbnd - len(exclude):
        issues.append("排除能带后剩余带数少于 nbndsub")
    if "dis_win_min" in params and number(params["dis_win_min"]) > -9999:
        issues.append("该版 EPW 忽略 dis_win_min，请核对 bands_skipped")
    keys = ("dis_froz_min", "dis_froz_max", "dis_win_max")
    bounds = {key: number(params[key]) for key in keys if key in params}
    if "dis_froz_min" in bounds and "dis_froz_max" in bounds:
        if bounds["dis_froz_min"] >= bounds["dis_froz_max"]:
            issues.append("冻结窗上下界无效")
    if "dis_win_max" in bounds and any(bounds[key] > bounds["dis_win_max"]
                                        for key in keys[:2] if key in bounds):
        issues.append("冻结窗超出外窗")
    if any(k.startswith("wdata(") and re.search("dis_(?:froz|win)|exclude_bands", v, re.I)
           for k, v in params.items()):
        issues.append("wdata 含窗口或排除带设置，需人工核对生成的 .win")
    if flag(params.get("epwread", ".false.")):
        warnings.append("读取已有矩阵，必须另验文件来源、参数、重启及网格历史")
    return {"nbndsub": dim, "excluded": len(exclude), "bounds_eV": bounds}


def temperatures(params, issues, warnings):
    count = integer(params.get("nstemp", 0), 0)
    fields = [k for k in params if k.startswith("temps(")]
    if fields:
        if "temps" in params or set(fields) != {f"temps({i+1})" for i in range(len(fields))}:
            issues.append("temps 下标不连续或与整列混用")
            return []
        values = [positive(params[f"temps({i+1})"]) for i in range(len(fields))]
    else:
        values = [positive(s) for s in params.get("temps", "").replace(",", " ").split()]
    if count > 50 or len(values) > 50:
        issues.append("温度点数超过此版本的 50 点上限")
    elif not count and not values:
        warnings.append("未提供温度，核对本版本默认 300 K 是否符合本次目标")
        return [300.0]
    elif not count or len(values) == count:
        return values
    elif count > 2 and len(values) == 2 and values[0] < values[1]:
        return [values[0] + i*(values[1]-values[0])/(count-1) for i in range(count)]
    else:
        issues.append("nstemp 与温度列表不符，须核对实际温区")
    return []


def epw_options(params, issues, warnings):
    def enabled(key, default=".false."):
        return flag(params.get(key, default))

    reading = enabled("epwread")
    if not reading and not enabled("epwwrite", ".true."):
        issues.append("epwread 与 epwwrite 不能同时关闭")
    if enabled("epbread") and (enabled("epbwrite") or reading):
        issues.append("epbread 不能同时与 epbwrite 或 epwread 启用")
    if reading and enabled("wannierize"):
        issues.append("复用电声矩阵时不能重新 Wannier 化")
    if not enabled("ep_coupling", ".true.") and (enabled("elph") or enabled("wannierize")):
        issues.append("elph 或 wannierize 与 ep_coupling 关闭冲突")
    if not enabled("elph"):
        warnings.append("未开启 elph，核实是否确实只做独立后处理")
    if enabled("auto_projections") != enabled("scdm_proj"):
        issues.append("该版 auto_projections 和 scdm_proj 需同时启用或关闭")
    if enabled("auto_projections") and any(k.startswith("proj(") and v.strip()
                                           for k, v in params.items()):
        issues.append("自动投影与显式 proj 冲突")
    memory = integer(params.get("etf_mem", "1"), 0)
    if memory > 3 or (memory == 2 and enabled("lscreen")):
        issues.append("本版 etf_mem 应为 0–3，模式 2 不支持 lscreen")
    if memory == 3:
        if (not all(enabled(v) for v in ("mp_mesh_k", "efermi_read", "carrier"))
                or any(enabled(v) for v in ("int_mob", "phonselfen", "rand_k", "rand_q"))
                or params.get("filkf") or params.get("filqf")):
            issues.append("etf_mem=3 的细网格、载流子或费米能设置与本版本限制冲突")
        warnings.append("核查 etf_mem=3 对目标晶体对称性的适用性")
    if enabled("restart"):
        warnings.append("重启前须核实同网格、同输入和同一轮次的恢复文件")
    if enabled("band_plot"):
        if not (params.get("filkf") or params.get("filqf")):
            issues.append("band_plot 在该版本需要 filkf 或 filqf 的路径文件")
        for name in ("k", "q"):
            if params.get(f"fil{name}f") and any(
                    integer(params.get(f"n{name}f{i}", "0"), 0) for i in (1, 2, 3)):
                issues.append(f"band_plot 的 fil{name}f 与 n{name}f 网格冲突")
    width = positive(params.get("degaussw", "0.025"))
    thick = positive(params.get("fsthick", "1d10"))
    if 4*width >= thick:
        issues.append("未达到项目保守条件 4×degaussw < fsthick（eV）")
    ibte = enabled("iterative_bte")
    fine = {}
    for name in ("nkf", "nqf"):
        if any(name + str(i) in params for i in (1, 2, 3)):
            fine[name] = grid(params, name)
    if ibte:
        if not fine.get("nkf") or fine.get("nkf") != fine.get("nqf") or any(
                params.get(k) for k in ("filkf", "filqf")) or enabled("rand_k") or enabled("rand_q"):
            issues.append("本版 IBTE 需要同维均匀细网格，逐轴 nkf = nqf")
        if not enabled("scattering"):
            issues.append("本输运分支 iterative_bte 需要 scattering")
        integer(params.get("mob_maxiter", "50"))
    if enabled("ephwrite") and (len(fine) != 2 or enabled("rand_k") or enabled("rand_q") or
            any(k % q for k, q in zip(fine["nkf"], fine["nqf"]))):
        issues.append("ephwrite 的细网格须逐轴整除")
    if params.get("filkf") and not enabled("efermi_read"):
        warnings.append("路径点不能重算 BZ 费米能，请另核 efermi_read 和 fermi_energy")
    if enabled("efermi_read") and "fermi_energy" not in params:
        issues.append("指定 efermi_read 却未给 fermi_energy（eV）")
    nc = number(params.get("ncarrier", "0"))
    if (enabled("carrier") and abs(nc) < 1e5) or (not enabled("carrier") and abs(nc) > 1e5):
        issues.append("carrier 与 ncarrier（cm⁻³）的设置冲突")
    if abs(nc) == 1e5:
        issues.append("ncarrier 位于通道选择边界，无法按本版严格不等式确认输出通道")
    if enabled("int_mob") and enabled("carrier"):
        warnings.append("同时有 int_mob 和 carrier，按输出核实本征与指定浓度的物理口径")
    result = {"epwread": reading, "iterative_bte": ibte, "fine_grid": fine,
              "degaussw_eV": width, "fsthick_eV": thick, "restart": enabled("restart")}
    result.update(int_mob=enabled("int_mob"), carrier=enabled("carrier"),
                  scattering_serta=enabled("scattering_serta"), scattering=enabled("scattering"))
    if enabled("carrier"):
        result.update(ncarrier_cm3=nc, channel="electron" if nc > 0 else "hole")
    if enabled("int_mob"):
        result["channel"] = "both"
    if ibte or enabled("scattering") or any(k.startswith(("temps", "nstemp")) for k in params):
        result["temperatures_K"] = temperatures(params, issues, warnings)
    if enabled("efermi_read") and "fermi_energy" in params:
        result["fermi_energy_eV"] = number(params["fermi_energy"])
    return result


def pair_inputs(first, second, issues, warnings):
    if (flag(first.get("epwread", ".false.")) or not flag(first.get("epwwrite", ".true."))
            or not flag(second.get("epwread", ".false."))):
        issues.append("双阶段模式需要第一步生成矩阵，第二步 epwread 复用")
    for name in ("prefix", "outdir", "nbndsub", "nk1", "nk2", "nk3", "nq1", "nq2", "nq3"):
        a, b = first.get(name), second.get(name)
        if name == "outdir" and a and b:
            a, b = posixpath.normpath(a), posixpath.normpath(b)
        if not a or a != b:
            issues.append(f"EPW 两步 {name} 不一致或缺失")
    for key in ("lpolar", "system_2d", "lifc"):
        if flag(first.get(key, ".false.")) != flag(second.get(key, ".false.")):
            issues.append(f"EPW 两步 {key} 不一致")
    if first.get("dvscf_dir") != second.get("dvscf_dir"):
        warnings.append("两步 dvscf_dir 不同，核实实际矩阵来源")
    if not flag(second.get("scattering", ".false.")):
        warnings.append("第二步未启用 scattering，不能据此确认输运计算")


def compare_inputs(scf, nscf, ph, epw, issues, warnings):
    a, p, ac = scf
    b, q, bc = nscf
    for label, data, task in (("SCF", a, "scf"), ("NSCF", b, "nscf")):
        issues.extend(f"{label} {s}" for s in data["issues"])
        warnings.extend(f"{label} {s}" for s in data["warnings"])
        if data.get("card", {}).get("calculation") != task:
            issues.append(f"{label} 输入阶段不符")
    if issues:
        return
    parts = [p, q, epw] + ([ph] if ph is not None else [])
    for field in ("prefix", "outdir"):
        values = [m.get(field, "").strip() for m in parts]
        if field == "outdir":
            values = [posixpath.normpath(x) if x else "" for x in values]
        if not all(values) or len(set(values)) != 1:
            issues.append(f"{field} 缺失或不同，请验证实际任务路径及传输记录")
    for name in ("atomic_species", "atomic_positions", "cell_parameters", "hubbard"):
        if ac.get(name) != bc.get(name):
            issues.append(f"两步 {name} 不同，需核实同一结构、顺序和哈密顿量")
    fields = {"ibrav", "a", "b", "c", "cosab", "cosac", "cosbc", "input_dft", "tot_charge",
              "nspin", "noncolin", "lspinorb", "lda_plus_u", "lda_plus_u_kind",
              "tot_magnetization", "assume_isolated", "vdw_corr", "u_projection_type"}
    for key in sorted(set(p) | set(q)):
        if key in fields or key.startswith(("celldm(", "hubbard_", "starting_magnetization(")):
            if p.get(key) != q.get(key):
                issues.append(f"两步 {key} 不一致")
    for key in ("ecutwfc_Ry", "ecutrho_Ry"):
        if a["card"][key] != b["card"][key]:
            issues.append(f"两步 {key} 不一致")
    if p.get("pseudo_dir") != q.get("pseudo_dir"):
        warnings.append("赝势目录不同，复核两套实际 UPF 摘要")
    if a["card"]["occupations"] != b["card"]["occupations"]:
        warnings.append("两步占据方式不同，复核材料和费米面处理")
    if q.get("nspin", "1") == "2":
        issues.append("当前全网格核对未覆盖共线分自旋 EPW 工作流")
    if b["card"]["noncolin"]:
        warnings.append("非共线或 SOC 须另核目标 EPW 版本、旋量和投影维数")
    if ph is not None:
        if not flag(ph.get("ldisp", ".false.")) or not ph.get("fildvscf") or not ph.get("fildyn"):
            issues.append("缺少声子色散 ldisp、fildvscf 或 fildyn")
        if number(ph.get("tr2_ph", "1d-12")) <= 0:
            issues.append("tr2_ph 必须为正")
        if "start_q" in ph or "last_q" in ph:
            total = math.prod(grid(ph, "nq"))
            begin = integer(ph.get("start_q", "1"))
            end = integer(ph.get("last_q", total))
            if begin > end or end > total:
                issues.append("声子 start_q / last_q 顺序不符或超过全网格上限")
            warnings.append("指定 q 点区间，另核不可约 q 列表及各段覆盖，不据此确认完整性")
        if any(k in ph for k in ("start_irr", "last_irr", "only_init", "qplot")):
            warnings.append("声子初始化或拆分范围另核，须逐 q、逐表示确认完整")
        epsil = flag(ph.get("epsil", ".false."))
        if epsil and a["card"]["occupations"] != "fixed":
            issues.append("本绝缘体 epsil 流程要求固定占据，须核实材料是否有隙")
        if flag(epw.get("lpolar", ".false.")) and not epsil:
            warnings.append("极性分支需另证介电张量和 Born 电荷输出")
        if not ph.get("fildyn", "").lower().endswith(".xml"):
            warnings.append("核实实际 pp.py 所需的动力学矩阵格式")


def check(scf, nscf, epw, ph=None, scf_out=None, nscf_out=None, ph_out=None, upf_dir=None,
          epw2=None, epw_out=None, epw2_out=None):
    first, second = inspect(scf, upf_dir), inspect(nscf, upf_dir)
    ep, ep_src = group_from(epw, "inputepw")
    params, ph_src = group_from(ph, "inputph") if ph else (None, None)
    if ph_out and not ph:
        raise ValueError("--ph-out 需要对应的 --ph")
    issues, warnings = [], []
    result = {"sources": {"scf": first[0]["source"], "nscf": second[0]["source"],
                          "epw": ep_src, "ph": ph_src},
              "issues": issues, "warnings": warnings, "ok": False,
              "scope": "输入与所给日志的必要条件，未验矩阵、目录实物、每个 q 点或输运收敛",
              "scientific_release": False}
    compare_inputs(first, second, params, ep, issues, warnings)
    if not first[0]["ok"] or not second[0]["ok"]:
        return result
    nk, nq = grid(ep, "nk"), grid(ep, "nq")
    result.update(scf_sampling=first[0]["card"]["k_points"], nk=nk, nq=nq)
    if any(k % q for k, q in zip(nk, nq)):
        issues.append("同基 Γ 中心满网格 k+q 不闭合，逐轴 nk 应为 nq 的整数倍")
    if params is None:
        warnings.append("未给 ph.in，未验证声子粗网格、介电响应和文件名")
    elif grid(params, "nq") != nq:
        issues.append("ph 与 EPW 的 nq 不匹配")
    kind, rows = second[2].get("k_points", ("", []))
    if kind != "crystal":
        issues.append("本流程要求 NSCF 显式 K_POINTS crystal 全网格")
    else:
        crystal_points(rows[1:], nk, issues)
    nbnd = integer(second[1].get("nbnd", "0"))
    result["window"] = check_windows(ep, nbnd, issues, warnings)
    result["epw"] = epw_options(ep, issues, warnings)
    if epw2:
        second_ep, result["sources"]["epw2"] = group_from(epw2, "inputepw")
        pair_inputs(ep, second_ep, issues, warnings)
        result["epw2"] = epw_options(second_ep, issues, warnings)
    if epw2_out and not epw2:
        raise ValueError("--epw2-out 需要对应的 --epw2")
    outputs = {}
    for key, path in (("epw", epw_out), ("epw2", epw2_out)):
        if not path:
            continue
        report = parse(path, "epw")
        echoed = report["values"]
        expected = {"nk": nk, "nbndsub": result["window"]["nbndsub"],
                    "fsthick_eV": result[key]["fsthick_eV"], **result[key]["fine_grid"]}
        for field, actual in echoed.items():
            if field not in expected:
                continue
            same = (math.isclose(actual, expected[field], abs_tol=5.1e-7, rel_tol=0)
                    if field == "fsthick_eV" else actual == expected[field])
            if not same:
                issues.append(f"{key} 的 {field} 回显与输入不符")
        inputs = result[key]
        if "temperatures_K" in inputs:
            temps = echoed.get("temperatures_K")
            if not temps:
                warnings.append(f"{key} 未识别温度回显，另核实际温度表")
            elif len(temps) != len(inputs["temperatures_K"]) or any(
                    not math.isclose(a, b, abs_tol=0.00051, rel_tol=0)
                    for a, b in zip(temps, inputs["temperatures_K"])):
                issues.append(f"{key} 的温区回显与输入不符，检查重复值或缺点")
        if inputs["scattering"] and inputs.get("channel"):
            headers = echoed.get("mobility_headers")
            channels = ["electron", "hole"] if inputs["int_mob"] else [inputs["channel"]]
            if echoed.get("mobility_header_conflict"):
                issues.append(f"{key} 密度与迁移率的载流子表头矛盾")
            elif not headers:
                warnings.append(f"{key} 未识别迁移率通道表头，需核原始表格")
            elif headers != channels:
                issues.append(f"{key} 迁移率表头与预期载流子通道不符")
        if not (set(echoed) & set(expected)):
            warnings.append(f"{key} 没有可比的网格、维数或散射窗回显")
        report["compared_fields"] = sorted(set(echoed) & set(expected))
        outputs[key] = report
        if report["version"] != "5.4.1":
            warnings.append(f"{key} 版本与 5.4.1 基线不同")
        if report["run_count"] != 1:
            issues.append(f"{key} 多次启动，须核对当前轮次")
        issues.extend(f"{key} {s}" for s in report["issues"])
        if report["warnings"]:
            warnings.append(f"{key} 有日志告警，详见 outputs")
    if epw_out and epw2_out and outputs["epw"]["source"]["sha256"] == outputs["epw2"]["source"]["sha256"]:
        issues.append("EPW 两步输出相同，请核对来源")
    for key, path, inp in (("scf", scf_out, first), ("nscf", nscf_out, second), ("ph", ph_out, None)):
        if not path:
            warnings.append(f"未提供 {key} 输出")
            continue
        report = parse(path, key)
        outputs[key] = report
        if not report["version"].startswith(("7.0.",)) and report["version"] != "7.0":
            warnings.append(f"{key} 版本与 7.0 基线不同")
        if report["run_count"] != 1:
            issues.append(f"{key} 日志拼接，核实最后一次运行的对应输入")
        issues.extend(f"{key} {s}" for s in report["issues"])
        if report["warnings"]:
            warnings.append(f"{key} 有日志告警，详见 outputs")
        if inp:
            values = report["values"]
            conflicts, pending = [], []
            compare_pw_output(inp[0]["card"], values, conflicts, pending)
            issues.extend(f"{key} {s}" for s in conflicts)
            warnings.extend(f"{key} {s}" for s in pending)
            if key == "nscf":
                if values.get("nk") != math.prod(nk) or values.get("nbnd") != nbnd:
                    issues.append("NSCF 输出的 k 点数或带数不符")
                if kind == "crystal":
                    text, source = read(path)
                    if source != report["source"]:
                        issues.append("NSCF 输出读取期间发生变化")
                    output_points(text, rows[1:], issues, warnings)
    if ph_out:
        actual = outputs["ph"].get("q_grid")
        if actual is None:
            warnings.append("未识别声子网格回显，需另核 q 点列表")
        elif actual != grid(params, "nq"):
            issues.append("声子网格回显与 ph 输入不符")
    if upf_dir:
        def digests(card):
            return {k: v["header"]["sha256"] for k, v in card["species"].items()}
        result["upf_sha256"] = digests(first[0]["card"])
        if result["upf_sha256"] != digests(second[0]["card"]):
            issues.append("两步核对的 UPF 内容不一致")
    if scf_out and nscf_out:
        for field in ("xc", "pseudo_hashes", "pseudo_files", "volume_bohr3"):
            left, right = (outputs[k]["values"].get(field) for k in ("scf", "nscf"))
            if left is None or right is None:
                warnings.append(f"两步输出的 {field} 缺失，未比对该项")
            elif left != right:
                issues.append(f"两步输出的 {field} 不一致")
        a, b = (outputs[k]["values"].get("electrons") for k in ("scf", "nscf"))
        if a is None or a != b:
            issues.append("两步输出电子数不一致或缺失")
    result["coverage"] = {"ph_input": bool(ph), "upf_headers": bool(upf_dir),
                          "epw_pair": bool(epw2), "log_stages": list(outputs)}
    result.update(outputs=outputs, ok=not issues)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("scf", "nscf", "epw", "ph", "scf-out", "nscf-out", "ph-out", "upf-dir",
                 "epw2", "epw-out", "epw2-out"):
        p.add_argument("--" + name, required=name in ("scf", "nscf", "epw"), type=Path)
    return check(**vars(p.parse_args()))


if __name__ == "__main__":
    raise SystemExit(run(main))
