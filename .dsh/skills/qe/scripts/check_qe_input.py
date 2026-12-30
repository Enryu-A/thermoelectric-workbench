"""检查常用 pw.x 输入，返回可追溯的参数卡。不会启动 QE 或读取未指定的赝势目录。"""
import argparse
import math
from pathlib import Path, PureWindowsPath
import re
import xml.etree.ElementTree as ET

from qe_common import flag, integer, namelists, number, positive, read, run, unquote

FIELDS = {
    "control": "calculation prefix outdir pseudo_dir restart_mode verbosity tprnfor tstress "
               "nstep etot_conv_thr forc_conv_thr wf_collect disk_io max_seconds title",
    "system": "ibrav nat ntyp ecutwfc ecutrho occupations smearing degauss nspin noncolin "
              "lspinorb starting_magnetization celldm a b c cosab cosbc cosac nbnd input_dft "
              "tot_charge tot_magnetization nosym noinv lda_plus_u lda_plus_u_kind "
              "hubbard_u hubbard_j hubbard_j0 u_projection_type assume_isolated "
              "vdw_corr london exx_fraction ecutfock nqx1 nqx2 nqx3",
    "electrons": "conv_thr electron_maxstep scf_must_converge mixing_beta mixing_mode "
                 "diagonalization startingpot startingwfc",
    "ions": "ion_dynamics ion_positions upscale trust_radius_max",
    "cell": "cell_dynamics press press_conv_thr cell_dofree cell_factor",
}
QUOTED = set("calculation prefix outdir pseudo_dir restart_mode verbosity occupations smearing "
             "input_dft ion_dynamics cell_dynamics cell_dofree mixing_mode diagonalization "
             "startingpot startingwfc u_projection_type".split())
CARDS = {"atomic_species", "atomic_positions", "cell_parameters", "k_points",
         "hubbard", "occupations", "constraints", "atomic_forces", "solvents",
         "additional_k_points", "atomic_velocities"}


def split_cards(lines, issues, warnings):
    result = {}
    active = None
    for lineno, line in lines:
        head = re.match(r"([A-Za-z_]+)\b(.*)", line)
        if head and head[1].lower() in CARDS:
            active = head[1].lower()
            if active in result:
                issues.append(f"第 {lineno} 行卡片 {active} 重复")
            option = head[2].strip().strip("(){}").strip().lower()
            result[active] = (option, [])
        elif line.lower() == "end final coordinates":
            warnings.append(f"第 {lineno} 行包含输出标记 End final coordinates，准备输入时去掉")
            active = None
        elif active:
            result[active][1].append(line.split())
        else:
            issues.append(f"第 {lineno} 行不属于支持的卡片")
    for key in result.keys() - {"atomic_species", "atomic_positions", "cell_parameters",
                                "k_points", "hubbard"}:
        warnings.append(f"未展开检查卡片 {key}")
    return result


def upf(directory, filename, species, issues, warnings):
    relative = PureWindowsPath(filename)
    if relative.anchor or ".." in relative.parts or ":" in filename:
        issues.append(f"{species} 赝势文件名必须是指定目录内的相对路径")
        return None
    path = (directory / filename).resolve()
    if not path.is_relative_to(directory) or not path.is_file():
        issues.append(f"{species} 赝势缺失或超出指定目录")
        return None
    if path.name != relative.name:
        warnings.append(f"{species} 文件名与实物大小写或链接目标不同，核查站点路径")
    text, info = read(path, qe_md5=True)
    # 仅解析 UPF v2 的 PP_HEADER，不执行文件中的外部引用。
    match = re.search(r"<PP_HEADER\b[^>]*>", text, re.S)
    if not match:
        issues.append(f"{species} 未找到 UPF v2 头，旧格式须人工复核")
        return info
    try:
        root = ET.fromstring(match[0].rstrip("/>") + "/>")
    except ET.ParseError as exc:
        raise ValueError(f"{species} UPF 头损坏") from exc
    for key in ("element", "functional", "pseudo_type", "z_valence", "has_so", "relativistic",
                "wfc_cutoff", "rho_cutoff"):
        info[key] = root.get(key, "").strip()
    if not info["element"] or not re.fullmatch(re.escape(info["element"]) + r"(?:[^A-Za-z].*)?",
                                                species, re.I):
        issues.append(f"{species} 与 UPF 元素 {info['element']} 不符，核查标签")
    if not info["functional"] or not info["pseudo_type"]:
        warnings.append(f"{species} 泛函或赝势类型缺失")
    if not info["z_valence"]:
        issues.append(f"{species} 缺少价电子数")
    else:
        info["z_valence"] = positive(info["z_valence"])
    if "</UPF>" not in text or "<PP_MESH" not in text:
        issues.append(f"{species} UPF 缺少网格或结束标签")
    return info


def geometry(cards, params, issues):
    ntyp, nat = integer(params.get("ntyp", "")), integer(params.get("nat", ""))
    species = {}
    for row in cards.get("atomic_species", ("", []))[1]:
        if len(row) != 3 or row[0] in species:
            raise ValueError("ATOMIC_SPECIES 应为唯一标签、质量、UPF 文件名")
        species[row[0]] = {"mass": positive(row[1]), "upf": row[2]}
    if cards.get("atomic_species", ("", []))[0]:
        issues.append("ATOMIC_SPECIES 卡片不接受单位")
    if len(species) != ntyp:
        issues.append("ATOMIC_SPECIES 行数与 ntyp 不符")
    unit, atoms = cards.get("atomic_positions", ("", []))
    if unit not in {"crystal", "angstrom", "bohr", "alat"}:
        issues.append("ATOMIC_POSITIONS 须显式指定支持的坐标单位")
    if len(atoms) != nat:
        issues.append("ATOMIC_POSITIONS 行数与 nat 不符")
    for row in atoms:
        if (len(row) not in (4, 7) or row[0] not in species or
                any(val not in {"0", "1"} for val in row[4:])):
            raise ValueError("原子标签、坐标列数或约束标记不合法")
        for value in row[1:4]:
            number(value)
    if set(species) != {row[0] for row in atoms}:
        issues.append("原子种类与使用的坐标标签不一致")
    lattice = integer(params.get("ibrav", ""), -99)
    if lattice not in {0, 1, 2, 3, -3, 4, 5, -5, 6, 7, 8, 9, -9, 91, 10, 11, 12, -12, 13, -13, 14}:
        issues.append("不支持的 ibrav")
    has_a = "a" in params
    has_celldm = "celldm(1)" in params
    if any(k.startswith("celldm(") for k in params) and any(
            k in params for k in ("a", "b", "c", "cosab", "cosac", "cosbc")):
        issues.append("celldm 与 A/B/C 或晶格角余弦不可混用")
    for key in ("a", "b", "c", "celldm(1)", "celldm(2)", "celldm(3)"):
        if key in params:
            positive(params[key])
    for key in params:
        if key.startswith("celldm") and not re.fullmatch(r"celldm\([1-6]\)", key):
            issues.append(f"无法核实晶格参数 {key}，请分项给出 celldm(1..6)")
    for key in ("cosab", "cosac", "cosbc", "celldm(4)", "celldm(5)", "celldm(6)"):
        if key in params and abs(number(params[key])) >= 1:
            issues.append(f"{key} 超出非退化晶胞的余弦范围")
    if abs(lattice) >= 8 and ("celldm(2)" if has_celldm else "b") not in params:
        issues.append("当前 ibrav 缺少 B 或 celldm(2)")
    if (lattice == 4 or abs(lattice) >= 6) and ("celldm(3)" if has_celldm else "c") not in params:
        issues.append("当前 ibrav 缺少 C 或 celldm(3)")
    if abs(lattice) == 5 and number(params.get("celldm(4)" if has_celldm else "cosab", 0)) <= -.5:
        issues.append("菱方晶格夹角余弦应大于 -1/2")
    if lattice == 14:
        keys = ("celldm(4)", "celldm(5)", "celldm(6)") if has_celldm else ("cosbc", "cosac", "cosab")
        x, y, z = (number(params.get(k, 0)) for k in keys)
        if 1 - x*x - y*y - z*z + 2*x*y*z <= 0:
            issues.append("三斜晶格夹角组合无法构成非退化晶胞")
    cell_unit, cell = cards.get("cell_parameters", ("", []))
    if not lattice:
        if cell_unit not in {"angstrom", "bohr", "alat"}:
            issues.append("ibrav=0 必须给 CELL_PARAMETERS 及明确单位")
        if len(cell) != 3 or any(len(row) != 3 for row in cell):
            issues.append("晶格矢量应为 3×3")
        else:
            a, b, c = [[number(x) for x in row] for row in cell]
            volume = sum(a[i] * (b[i-2] * c[i-1] - b[i-1] * c[i-2]) for i in range(3))
            if abs(volume) < 1e-12:
                issues.append("晶格矢量线性相关")
        if cell_unit in {"angstrom", "bohr"} and (has_a or has_celldm):
            issues.append("绝对单位的 CELL_PARAMETERS 不应另给 A 或 celldm(1)")
    elif "cell_parameters" in cards:
        issues.append("非零 ibrav 不可另给 CELL_PARAMETERS")
    if (lattice or cell_unit == "alat") and not (has_a or has_celldm):
        issues.append("缺少晶格尺度 A 或 celldm(1)")
    return species


def kpoints(cards, task, occupations, issues, warnings):
    kind, rows = cards.get("k_points", ("", []))
    result = {"kind": kind}
    if kind == "automatic":
        if len(rows) != 1 or len(rows[0]) != 6 or any(s not in ("0", "1") for s in rows[0][3:]):
            raise ValueError("K_POINTS automatic 需要三个正整数和三个 0/1 偏移")
        result["grid"] = [integer(s) for s in rows[0][:3]]
        result["shift"] = [int(s) for s in rows[0][3:]]
    elif kind == "gamma":
        if rows:
            issues.append("K_POINTS gamma 后无需列点")
    elif kind in ("crystal", "tpiba", "crystal_b", "tpiba_b"):
        if not rows or len(rows[0]) != 1 or integer(rows[0][0]) != len(rows)-1:
            raise ValueError("显式 k 点数量与声明不符")
        points = []
        for row in rows[1:]:
            if len(row) != 4:
                raise ValueError("每个 k 点应有三坐标与一个权重或线段点数")
            points.append([number(s) for s in row])
        result["count"] = len(points)
        if kind.endswith("_b"):
            if task != "bands":
                issues.append("本流程的路径插点请使用 calculation='bands'")
            if any(row[3] < 0 or not row[3].is_integer() for row in points):
                issues.append("路径插点数须为非负整数")
        elif task != "bands" and (any(row[3] < 0 for row in points)
                                  or not any(row[3] > 0 for row in points)):
            issues.append("积分网格权重异常，路径计算请使用 bands")
    else:
        issues.append("缺失或不支持的 K_POINTS 类型")
    if occupations.startswith("tetrahedra") and kind != "automatic":
        issues.append("四面体积分需要自动生成的均匀网格，不能用于路径列表")
    if task == "bands" and kind == "automatic":
        warnings.append("确认目标是否为能带路径，自动网格通常用于积分")
    return result


def inspect(path, upf_dir=None, version="7.0"):
    text, source = read(path)
    groups, lines = namelists(text)
    issues, warnings = [], []
    params = {}
    expected = {k: group for group, names in FIELDS.items() for k in names.split()}
    order = [key for key in groups if key in FIELDS]
    if order != [key for key in FIELDS if key in groups]:
        issues.append("检查 CONTROL、SYSTEM、ELECTRONS、IONS、CELL 段顺序")
    for group in ("control", "system", "electrons"):
        if group not in groups:
            issues.append(f"缺少 &{group}")
    for group, items in groups.items():
        if group not in FIELDS:
            warnings.append(f"未覆盖 &{group}")
        for key, value in items.items():
            base = key.split("(")[0]
            if base not in expected:
                warnings.append(f"未校验字段 {group}.{key}")
            elif expected[base] != group:
                issues.append(f"{key} 应属于 &{expected[base].upper()}")
            if key in params:
                issues.append(f"{key} 跨段重复")
            if base in QUOTED and value[0] not in "'\"":
                issues.append(f"{key} 应为带引号字符串")
            params[key] = unquote(value)
    if issues:
        return ({"source": source, "ok": False, "issues": issues, "warnings": warnings}, {}, {})
    task = params.get("calculation", "scf").lower()
    if task not in {"scf", "nscf", "bands", "relax", "vc-relax"}:
        issues.append("只检查 scf、nscf、bands、relax、vc-relax")
    if task in {"relax", "vc-relax"} and "ions" not in groups:
        issues.append("结构优化缺少 &IONS")
    if task == "vc-relax" and "cell" not in groups:
        issues.append("vc-relax 缺少 &CELL")
    if "cell" in groups and task != "vc-relax":
        issues.append("当前计算类型不应使用 &CELL")
    cards = split_cards(lines, issues, warnings)
    species = geometry(cards, params, issues)
    occupations = params.get("occupations", "fixed").lower()
    if occupations not in {"fixed", "smearing", "tetrahedra", "tetrahedra_lin",
                            "tetrahedra_opt", "from_input"}:
        issues.append("不支持的 occupations")
    if "degauss" in params and number(params["degauss"]) < 0:
        issues.append("degauss 不得为负")
    if occupations == "smearing" and number(params.get("degauss", "0")) <= 0:
        issues.append("smearing 要求正的 degauss，单位 Ry")
    if occupations == "from_input" and "occupations" not in cards:
        issues.append("from_input 需要 OCCUPATIONS 卡片")
    if occupations.startswith("tetrahedra") and task in {"relax", "vc-relax"}:
        warnings.append("核实四面体算法是否适合力和应力，另测收敛")
    k = kpoints(cards, task, occupations, issues, warnings)
    wfc = positive(params.get("ecutwfc", ""))
    rho = positive(params.get("ecutrho", 4*wfc))
    if rho < wfc:
        issues.append("ecutrho 小于 ecutwfc")
    if "ecutrho" not in params:
        warnings.append("ecutrho 按默认 4×ecutwfc 记录，需独立验证")
    for key in ("conv_thr", "etot_conv_thr", "forc_conv_thr", "press_conv_thr"):
        if key in params:
            positive(params[key])
    for key in ("nbnd", "nstep", "electron_maxstep"):
        if key in params:
            integer(params[key])
    for key in ("nosym", "noinv", "tstress", "tprnfor", "lda_plus_u", "scf_must_converge"):
        if key in params:
            flag(params[key])
    nspin = integer(params.get("nspin", 1))
    nc = flag(params.get("noncolin", ".false."))
    soc = flag(params.get("lspinorb", ".false."))
    if nspin not in {1, 2, 4} or (nspin == 2 and nc) or (nspin == 4 and not nc):
        issues.append("检查 nspin 与 noncolin 的组合")
    if soc and not nc:
        issues.append("SOC 需要 noncolin=.true.")
    if "tot_magnetization" in params and any(k.startswith("starting_magnetization(") for k in params):
        issues.append("不要同时指定总磁矩和各物种初始磁矩")
    for key, value in params.items():
        if key.startswith("starting_magnetization("):
            if integer(key.split("(")[1][:-1]) > len(species):
                issues.append("starting_magnetization 索引超出物种数")
            if version == "7.0" and abs(number(value)) > 1:
                issues.append("QE 7.0 初始磁化按价电子比例填写")
        if key.startswith(("hubbard_u(", "hubbard_j(", "hubbard_j0(")):
            number(value)
            warnings.append(f"{key} 单位 eV，核对投影、价态与 U 的来源")
    legacy = any(key.startswith(("hubbard_", "lda_plus_u", "u_projection_type")) for key in params)
    if version == "7.0" and "hubbard" in cards:
        issues.append("QE 7.0 使用旧式 &SYSTEM Hubbard 参数，单位 eV")
    if version == "modern" and legacy:
        issues.append("新版模式请核对目标版本并使用 HUBBARD 卡片")
    if "hubbard" in cards:
        if not cards["hubbard"][1]:
            issues.append("空 HUBBARD 卡片")
        for row in cards["hubbard"][1]:
            if row[0].lower() in {"u", "j0"}:
                if len(row) != 3 or row[1].split("-")[0] not in species:
                    issues.append("HUBBARD 的 U 或 J0 需核实物种、轨道和能量参数")
                else:
                    number(row[2])
        warnings.append("需人工核查 HUBBARD 卡片的投影、轨道及单位")
    if legacy and not flag(params.get("lda_plus_u", ".false.")):
        warnings.append("旧式 Hubbard 参数未启用 lda_plus_u")
    expected_electrons = None
    charge = number(params.get("tot_charge", 0))
    if upf_dir is None:
        warnings.append("未提供 --upf-dir，未检查 UPF 实物和价电子")
    else:
        root = Path(upf_dir).resolve(strict=True)
        records = []
        for label, item in species.items():
            record = upf(root, item["upf"], label, issues, warnings)
            if record:
                item["header"] = record
                records.append(record)
        if not issues and len(records) == len(species):
            expected_electrons = math.fsum(species[row[0]]["header"]["z_valence"]
                                           for row in cards["atomic_positions"][1]) - charge
            if expected_electrons <= 0:
                issues.append("UPF 价电子与 tot_charge 导出非正电子数")
            if "nbnd" in params and nspin == 1 and not nc:
                if integer(params["nbnd"])*2 < expected_electrons:
                    issues.append("nbnd 不足以容纳给定电子数")
            for rec in records:
                for field, cutoff in (("wfc_cutoff", wfc), ("rho_cutoff", rho)):
                    if rec.get(field) and number(rec[field]) > cutoff:
                        warnings.append(f"{rec['file']} 的 {field} 建议值高于当前输入，需验证收敛")
        if len({rec["functional"].upper() for rec in records if rec.get("functional")}) > 1:
            issues.append("UPF 泛函标识不一致，须核对")
        if soc and not any(rec.get("has_so", "").lower() in {"true", "t", ".true."}
                           or rec.get("relativistic", "").lower() == "full" for rec in records):
            issues.append("未找到包含自旋轨道信息的全相对论 UPF")
        if "input_dft" in params:
            warnings.append("显式 input_dft 可能覆盖赝势泛函，请逐个核对")
    card = {"calculation": task, "ecutwfc_Ry": wfc, "ecutrho_Ry": rho, "occupations": occupations,
            "nat": integer(params["nat"]), "species": species, "k_points": k,
            "expected_electrons": expected_electrons,
            "atomic_positions": dict(zip(("unit", "rows"), cards.get("atomic_positions", ("", [])))),
            "cell_parameters": dict(zip(("unit", "rows"), cards["cell_parameters"]))
            if "cell_parameters" in cards else None,
            "noncolin": nc, "soc": soc, "settings": {key: value for key, value in params.items()
                                                       if key.split("(")[0] in expected and key != "title"}}
    return ({"source": source, "ok": not issues, "issues": issues, "warnings": warnings,
             "profile": version, "card": card}, params, cards)


def compare_pw_output(card, values, issues, warnings):
    """只比对可辨认的输入和输出字段。不可约点数本身不能反推出完整网格。"""
    for field in ("nat", "ecutwfc_Ry", "ecutrho_Ry"):
        if field not in values or not math.isclose(card[field], values[field],
                                                    abs_tol=0.000051, rel_tol=0):
            issues.append(f"输入输出 {field} 不匹配或缺失")
    params = card["settings"]
    if "nbnd" in params and integer(params["nbnd"]) != values.get("nbnd"):
        issues.append("显式 nbnd 与输出带数不符或缺失")
    if "ntyp" in values and len(card["species"]) != values["ntyp"]:
        issues.append("输出物种数与输入不一致")
    ne = card["expected_electrons"]
    if ne is not None and not math.isclose(ne, values.get("electrons", -1), abs_tol=.0051, rel_tol=0):
        issues.append("电子数与 UPF 及总电荷不符或缺失")
    sample = card["k_points"]
    limit = {"gamma": 1, "crystal": sample.get("count"), "tpiba": sample.get("count"),
             "automatic": math.prod(sample.get("grid", []))}.get(sample["kind"])
    if limit and values.get("nk", 0) > limit * (2 if params.get("nspin") == "2" else 1):
        issues.append("输出 k 点数超过输入上限")
    species = list(card["species"].values())
    names = [PureWindowsPath(item["upf"]).name for item in species]
    if "pseudo_files" not in values:
        warnings.append("日志未识别出赝势文件名，未核实实际 UPF 路径及顺序")
    elif names != values["pseudo_files"]:
        issues.append("日志赝势文件名或顺序与 ATOMIC_SPECIES 不符")
    if "pseudo_hashes" not in values:
        warnings.append("日志未识别出赝势 MD5，未比对运行时指纹")
    elif len(values["pseudo_hashes"]) != len(names):
        issues.append("日志赝势 MD5 数量与 ntyp 不符")
    elif all("header" in item for item in species):
        hashes = [item["header"]["md5"] for item in species]
        if hashes != [v.lower() for v in values["pseudo_hashes"]]:
            issues.append("日志赝势 MD5 与指定 UPF 文件不符，需复核文件与换行")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--upf-dir", type=Path, help="显式指定本地 UPF v2 目录")
    parser.add_argument("--version", default="7.0", choices=("7.0", "modern"),
                        help="选择旧式或 HUBBARD 卡片模式，不自动推测二进制版本")
    args = parser.parse_args()
    return inspect(args.input, args.upf_dir, args.version)[0]


if __name__ == "__main__":
    raise SystemExit(run(main))
