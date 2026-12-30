"""只读提取最后一次 QE 运行。ok 表示指定阶段的日志检查，不授予科学放行。"""
import argparse
from pathlib import Path
import re

from qe_common import NUMBER, integer, number, read, run

PROGRAM = re.compile(r"^\s*Program\s+(PWSCF|PHONON|EPW)\s+v\.?([^\s]+)", re.I | re.M)
STAGES = ("scf", "nscf", "bands", "relax", "vc-relax", "ph", "epw")
FAILURES = {
    "程序错误": r"Error in routine|MPI_ABORT|segmentation fault|error while loading shared libraries|"
              r"^\s*(?:killed|fatal error|forrtl: severe)|out of memory|DUE TO TIME LIMIT",
    "未收敛": r"convergence\s+(?:has\s+)?NOT\s+(?:been\s+)?achieved|did not converge|"
             r"not converged|convergence NOT reached|maximum number of steps has been reached|"
             r"convergence has not been reached|failed to converge|convergence NOT attained",
    "数值溢出": r"(?:=|\s)(?:[+-]?(?:NaN|Inf(?:inity)?)\b|\*{4,}(?:\s+Ry|\s+eV))",
    "提前停止": r"maximum cpu time exceeded|stopping on request|stopped by user",
}
WARNINGS = {
    "warning": r"\bwarning\b",
    "负电荷": r"negative rho",
    "力的 SCF 修正较大": r"SCF correction compared to forces is large",
    "忽略的卡片": r"card .+ ignored",
}
FIELDS = {
    "nat": r"number of atoms/cell\s*=\s*(\d+)",
    "ntyp": r"number of atomic types\s*=\s*(\d+)",
    "nbnd": r"number of Kohn-Sham states\s*=\s*(\d+)",
    "nk": r"number of k points\s*=\s*(\d+)",
    "electrons": rf"number of electrons\s*=\s*({NUMBER})",
    "volume_bohr3": rf"unit-cell volume\s*=\s*({NUMBER})\s*\(a\.u\.\)\^3",
    "ecutwfc_Ry": rf"kinetic-energy cutoff\s*=\s*({NUMBER})\s*Ry",
    "ecutrho_Ry": rf"charge density cutoff\s*=\s*({NUMBER})\s*Ry",
    "energy_Ry": rf"^\s*!\s*total energy\s*=\s*({NUMBER})\s*Ry\b",
    "fermi_eV": rf"the Fermi energy is\s*({NUMBER})\s*ev\b",
    "homo_eV": rf"highest occupied(?:,\s*lowest unoccupied)? level\s*\(ev\):\s*({NUMBER})",
    "lumo_eV": rf"highest occupied,\s*lowest unoccupied level\s*\(ev\):\s*{NUMBER}\s+({NUMBER})",
    "pressure_kbar": rf"total\s+stress[^\n]*\(kbar\)\s*P=\s*({NUMBER})",
    "total_force_Ry_bohr": rf"Total force\s*=\s*({NUMBER})",
    "scf_correction_Ry_bohr": rf"Total SCF correction\s*=\s*({NUMBER})",
    "scf_accuracy_Ry": rf"estimated scf accuracy\s*[<=]+\s*({NUMBER})\s*Ry",
    "scf_iterations": r"convergence has been achieved in\s+(\d+)\s+iterations?",
}
FLAGS = re.I | re.M


def events(text, patterns, offset):
    result = {}
    for name, pattern in patterns.items():
        matches = list(re.finditer(pattern, text, FLAGS))
        if matches:
            result[name] = {"count": len(matches),
                            "last_line": offset + text.count("\n", 0, matches[-1].start()) + 1}
    return result


def scf_failure_text(text, warnings, offset):
    """只在失败判定时略去同轮已恢复的 c_bands 行，原文仍用于取数及定位。"""
    if "c_bands:" not in text.lower():
        return text
    rows = text.splitlines(keepends=True)
    pending, recovered = [], []
    iteration, ended = 0, False
    for i, row in enumerate(rows):
        line = row.strip().lower()
        step = re.match(r"iteration #\s*(\d+)\b", line)
        if line.startswith(("self-consistent calculation", "job done.")):
            pending.clear()
            iteration, ended = 0, False
        elif step:
            current = int(step[1])
            if ended or current <= iteration:
                pending.clear()
            iteration, ended = current, False
        elif line.startswith("end of self-consistent calculation"):
            ended = True
        elif re.fullmatch(r"c_bands:\s*\d+\s+eigenvalues? not converged", line):
            if iteration and not ended:
                pending.append((i, iteration))
        elif match := re.fullmatch(FIELDS["scf_iterations"], line):
            if ended and iteration <= int(match[1]):
                recovered.extend(j for j, n in pending if n < iteration)
            pending.clear()
            iteration, ended = 0, False
    if not recovered:
        return text
    warnings["中间迭代本征值未收敛"] = {"count": len(recovered),
                                    "last_line": offset + recovered[-1] + 1}
    for i in recovered:
        rows[i] = "\n"
    return "".join(rows)


def atomic_forces(text, offset, last_cycle, values, lines):
    """仅接受末轮唯一总力表。分项也从原子 1 开始，不能借它补齐缺行。"""
    headers = list(re.finditer(r"^[ \t]*Forces acting on atoms[^\n]*Ry/au[^\n]*$",
                               text[last_cycle:], FLAGS))
    if len(headers) != 1:
        return "未找到总力表" if not headers else "重复的总力表"
    header = headers[0]
    rows = []
    for line in text[last_cycle + header.end():].splitlines():
        line = line.strip()
        if not line:
            continue
        if re.match(r"Total force\s*=|The .+?\s+to forces\b", line, re.I):
            break
        hit = re.fullmatch(rf"atom\s+(\d+)\s+type\s+(\d+)\s+force\s*=\s*"
                           rf"({NUMBER})\s+({NUMBER})\s+({NUMBER})", line, re.I)
        if not hit or int(hit[1]) != len(rows) + 1:
            return "总力行格式、原子编号或顺序异常"
        if not int(hit[2]) or ("ntyp" in values and int(hit[2]) > values["ntyp"]):
            return "总力表原子类型编号越界"
        rows.append([number(x) for x in hit.groups()[2:]])
    if not rows or len(rows) != values.get("nat"):
        return "总力表行数与 nat 不符"
    origin = offset + text.count("\n", 0, last_cycle + header.start()) + 1
    values["max_abs_force_component_Ry_bohr"] = max(abs(x) for row in rows for x in row)
    lines["max_abs_force_component_Ry_bohr"] = origin
    geometry = values.get("final_geometry") or {}
    atoms = geometry.get("atomic_positions", {}).get("rows", [])
    free = [abs(x) for atom, force in zip(atoms, rows) for j, x in enumerate(force)
            if len(atom) == 4 or atom[4+j] == "1"]
    if free:
        values["max_abs_free_force_component_Ry_bohr"] = max(free)
        lines["max_abs_free_force_component_Ry_bohr"] = origin
    return None


def quantities(text, offset, last_cycle):
    # 标量和张量只能取末轮。晶体组成、截断和赝势通常仅在启动时打印。
    fixed = {"nat", "ntyp", "nbnd", "nk", "electrons", "volume_bohr3", "ecutwfc_Ry", "ecutrho_Ry"}
    values, lines = {}, {}
    for key, pattern in FIELDS.items():
        hits = list(re.finditer(pattern, text, FLAGS))
        if hits and (key in fixed or hits[-1].start(1) >= last_cycle):
            hit = hits[-1]
            values[key] = (integer(hit[1], 0) if key in ("nat", "ntyp", "nbnd", "nk", "scf_iterations")
                           else number(hit[1]))
            lines[key] = offset + text.count("\n", 0, hit.start(1)) + 1
    if "lumo_eV" in values and lines["lumo_eV"] != lines.get("homo_eV"):
        del values["lumo_eV"], lines["lumo_eV"]
    if "lumo_eV" in values:
        values["sampled_gap_eV"] = values["lumo_eV"] - values["homo_eV"]
    if "energy_Ry" in values and values.get("nat"):
        values["energy_Ry_atom"] = values["energy_Ry"] / values["nat"]
    stresses = list(re.finditer(r"total\s+stress[^\n]*\(kbar\)[^\n]*\n", text, FLAGS))
    if stresses and stresses[-1].start() >= last_cycle:
        rows = [row.split() for row in text[stresses[-1].end():].splitlines()[:3]]
        if len(rows) == 3 and all(len(row) == 6 for row in rows):
            values["stress_kbar"] = [[number(v) for v in row[3:]] for row in rows]
            lines["stress_kbar"] = offset + text.count("\n", 0, stresses[-1].start()) + 1
    xc = re.search(r"^[ \t]*Exchange-correlation\s*=\s*([^\n(]+)", text, FLAGS)
    if xc:
        values["xc"] = xc[1].strip()
    files = re.findall(r"PseudoPot\.\s*#\s*\d+\s+for\s+\S+\s+read from file:"
                       r"[ \t]*\n[ \t]*([^\n]+)", text, FLAGS)
    if files:
        values["pseudo_files"] = [re.split(r"[/\\]", name.strip())[-1] for name in files]
    hashes = re.findall(r"MD5 check sum:\s*([a-f0-9]{32})\b", text, FLAGS)
    if hashes:
        values["pseudo_hashes"] = hashes
    return values, lines


def final_geometry(text, nat, stage, issues):
    """只在同一个完整的最终块内提取带单位的晶胞、坐标和原子约束。"""
    begin = list(re.finditer(r"^[ \t]*Begin final coordinates[ \t]*$", text, FLAGS))
    end = list(re.finditer(r"^[ \t]*End final coordinates[ \t]*$", text, FLAGS))
    if len(begin) != 1 or len(end) != 1 or begin[0].end() >= end[0].start():
        issues.append("缺少唯一且完整的最终坐标块")
        return None
    block = text[begin[0].end():end[0].start()]
    result = {}
    for key, count in (("ATOMIC_POSITIONS", nat), ("CELL_PARAMETERS", 3)):
        if key == "CELL_PARAMETERS" and stage == "relax":
            if re.search(r"^\s*CELL_PARAMETERS\b", block, FLAGS):
                issues.append("存在变胞输出，请核对阶段")
            continue
        headers = list(re.finditer(rf"^[ \t]*{key}\b[ \t]*([^\n]*)", block, FLAGS))
        if len(headers) != 1 or not count:
            issues.append(f"缺少或重复最终 {key}")
            continue
        header = headers[0]
        unit = header[1].strip().strip("(){}").strip().lower()
        allowed = {"angstrom", "bohr", "alat"}
        if key == "ATOMIC_POSITIONS":
            allowed.add("crystal")
        if unit not in allowed and not re.fullmatch(rf"alat\s*=\s*{NUMBER}", unit):
            issues.append(f"无法识别最终 {key} 的单位")
            continue
        rows = []
        for line in block[header.end():].splitlines():
            if re.match(r"\s*(?:ATOMIC_POSITIONS|CELL_PARAMETERS)\b", line, re.I):
                break
            if line.strip():
                rows.append(line.split())
        if len(rows) != count:
            issues.append(f"最终 {key} 行数不符")
            continue
        if key == "ATOMIC_POSITIONS":
            if any(len(row) not in (4, 7) or not re.fullmatch(r"[A-Za-z][\w+-]*", row[0])
                   or any(x not in ("0", "1") for x in row[4:]) for row in rows):
                issues.append("末轮坐标或约束列不完整")
                continue
            for row in rows:
                row[1:4] = [number(x) for x in row[1:4]]
        else:
            if any(len(row) != 3 for row in rows):
                issues.append("末轮晶格不是三行三列")
                continue
            rows = [[number(x) for x in line] for line in rows]
            a, b, c = rows
            if abs(sum(a[i]*(b[i-2]*c[i-1] - b[i-1]*c[i-2]) for i in range(3))) < 1e-12:
                issues.append("末轮晶格矢量线性相关")
                continue
        result[key.lower()] = {"unit": unit, "rows": rows}
    return result


def epw_values(text):
    """提取回显，区分 Wannier 粗网格和运行时插值网格。"""
    result = {}
    for key, pattern in (
        ("nk", r"Wannierization on\s+(\d+)\s*x\s*(\d+)\s*x\s*(\d+)\s+electronic grid"),
        ("nkf", r"Using uniform (?:MP )?k-mesh:\s+(\d+)\s+(\d+)\s+(\d+)"),
        ("nqf", r"Using uniform (?:MP )?q-mesh:\s+(\d+)\s+(\d+)\s+(\d+)"),
    ):
        hits = re.findall(pattern, text, FLAGS)
        if hits:
            if len(set(hits)) != 1:
                raise ValueError(f"同一日志中 {key} 存在多种回显，请分阶段核对")
            result[key] = [integer(s) for s in hits[0]]
    for key, pattern in (
        ("nbndsub", r"Number of wannier functions is\s*\(\s*(\d+)\s*\)"),
        ("fsthick_eV", rf"Fermi Surface thickness\s*=\s*({NUMBER})\s*eV"),
        ("coarse_fermi_eV", rf"Fermi energy coarse grid\s*=\s*({NUMBER})\s*eV"),
        ("fine_fermi_eV", rf"fine k-mesh:\s*Ef\s*=\s*({NUMBER})\s*eV"),
    ):
        hits = re.findall(pattern, text, FLAGS)
        if hits:
            result[key] = integer(hits[-1]) if key == "nbndsub" else number(hits[-1])
    temps = re.findall(rf"^[ \t]*Temperature[ \t]+({NUMBER})[ \t]+K[ \t]*$", text, FLAGS)
    if temps:
        result["temperatures_K"] = list(dict.fromkeys(number(s) for s in temps))
    carriers = []
    for density_kind, mobility_kind in re.findall(
            r"\b(Hole|Elec(?:tron)?)[ \t]+density[ \t]+(?:\[cm\^-[23]\]|Population[ \t]+SR)[ \t]+"
            r"(Hole|Elec(?:tron)?)[ \t]+mobility\b", text, FLAGS):
        left = "hole" if density_kind.lower() == "hole" else "electron"
        right = "hole" if mobility_kind.lower() == "hole" else "electron"
        if left == right:
            carriers.append(left)
        else:
            result["mobility_header_conflict"] = True
    if carriers:
        result["mobility_headers"] = sorted(set(carriers))
    return result


def parse(path, stage):
    raw, source = read(path)
    starts = list(PROGRAM.finditer(raw))
    if not starts:
        raise ValueError("未识别 QE 版本横幅，不能用截取的日志判断完成")
    last = starts[-1]
    start = last.start(1)
    offset = raw.count("\n", 0, start)
    text = raw[start:]
    engine = last[1].upper()
    expected = {"ph": "PHONON", "epw": "EPW"}.get(stage, "PWSCF")
    if engine != expected:
        raise ValueError(f"最后一个程序是 {engine}，与指定阶段 {stage} 不符")
    warnings = events(text, WARNINGS, offset)
    failure_text = (scf_failure_text(text, warnings, offset)
                    if stage in ("scf", "relax", "vc-relax") else text)
    issues = list(events(failure_text, FAILURES, offset))
    if len(starts) > 1:
        warnings["仅解析最后一次程序启动"] = {"count": len(starts), "last_line": offset+1}
    done = (r"^[ \t]*Total program execution[ \t]*\n\s*EPW\s*:[^\n]*CPU[^\n]*WALL"
            if stage == "epw" else r"^[ \t]*JOB DONE\.[ \t]*$")
    ends = list(re.finditer(done, text, FLAGS))
    if len(ends) != 1:
        issues.append("缺少或重复收尾标记")
    elif re.search(r"^\s*(?:Program\s|iteration #|Self-consistent Calculation|"
                   r"Band Structure Calculation|!\s*total energy|Reading input|"
                   r"Solving.*BTE|iteration\s+(?:number\s*:|\d+\b)|Max error\b|"
                   r"[+\-0-9.EeDd]+\s+Max error\b|convergence has been achieved|"
                   r"Begin final coordinates|Calculation of q\s*=)", text[ends[0].end():], FLAGS):
        issues.append("收尾后出现新计算内容，日志可能拼接")
    result = {"source": source, "stage": stage, "program": engine, "version": last[2],
              "run_count": len(starts), "start_line": offset + 1, "end_marker": len(ends) == 1,
              "issues": issues, "warnings": warnings, "scientific_release": False}
    if stage == "epw":
        result["values"] = epw_values(text)
        result["scope"] = "仅核对程序收尾、参数回显及显式失败，未判定 IBTE、插值和输运收敛"
    elif stage == "ph":
        qgrids = re.findall(r"Dynamical matrices for\s*\(\s*(\d+)\s*,?\s*(\d+)\s*,?\s*(\d+)\s*\)"
                            r"\s*uniform grid of q-points", text, FLAGS)
        if qgrids:
            result["q_grid"] = [integer(v) for v in qgrids[-1]]
            if len(set(qgrids)) > 1:
                issues.append("同一声子输出出现不同网格")
        result["representation_convergences"] = len(re.findall(
            r"convergence has been achieved", text, FLAGS))
        if not result["representation_convergences"]:
            issues.append("未找到声子微扰收敛记录")
        result["scope"] = "须逐 q 逐表示核查收敛、频率及 dvscf/dyn 文件"
    else:
        cycles = list(re.finditer(r"^[ \t]*(?:Self-consistent Calculation|iteration #\s*1\b)",
                                  text, FLAGS))
        last_cycle = cycles[-1].start() if cycles else 0
        data, lines = quantities(text, offset, last_cycle)
        if stage in ("relax", "vc-relax"):
            data["final_geometry"] = final_geometry(text, data.get("nat"), stage, issues)
        force_error = atomic_forces(text, offset, last_cycle, data, lines)
        result.update(values=data, lines=lines, scope="PW 日志检查，未判定材料或参数收敛")
        if not data.get("nat") or not data.get("nk"):
            issues.append("缺少有效的 nat 或 k 点数")
        bands = re.search(r"End of band structure calculation", text, FLAGS)
        relax = re.search(r"BFGS Geometry Optimization|Begin final coordinates|"
                          r"bfgs converged|End of BFGS", text, FLAGS)
        if stage in ("bands", "nscf"):
            if not bands or relax or "energy_Ry" in data:
                issues.append("缺少能带计算收尾或混入其他阶段")
            result["scope"] = "bands 和 nscf 共享输出标志，结合输入与 k 点用途确认"
        else:
            if bands or (stage == "scf" and relax):
                issues.append("与目标 SCF 或优化阶段不符")
            if "energy_Ry" not in data or "scf_iterations" not in data:
                issues.append("缺少最终总能量或 SCF 收敛证据")
            if not re.search(r"End of self-consistent calculation", text[last_cycle:], FLAGS):
                issues.append("缺少末轮 SCF 结束记录")
            if stage in ("relax", "vc-relax"):
                if not re.search(r"bfgs converged", text, FLAGS):
                    issues.append("未确认 BFGS 收敛")
                if force_error:
                    issues.append("缺少末轮完整原子力")
                    result["force_diagnostic"] = force_error
                if stage == "vc-relax" and "stress_kbar" not in data:
                    issues.append("缺少末轮完整应力张量")
                result["scope"] = "仅检查 BFGS 和输出完整性，须另核对力、约束、应力及最终 SCF"
    result["ok"] = not issues
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--stage", required=True, choices=STAGES)
    args = parser.parse_args()
    return parse(args.output, args.stage)


if __name__ == "__main__":
    raise SystemExit(run(main))
