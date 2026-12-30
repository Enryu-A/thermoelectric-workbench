"""Build one isolated candidate or check its bytes. No network, ledger or submission."""
import hashlib
import itertools
import json
import math
import re
import runpy
import subprocess
import sys
from pathlib import Path
from string import Template

ROOT = Path(__file__).resolve().parents[1]
TPL = ROOT / ".dsh/skills/thermoelectric/templates"
STAGES = json.loads((TPL / "stages.json").read_text(encoding="utf-8"))
HEX = r"[a-f0-9]{64}"


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def unique(items):
    result = {}
    for k, v in items:
        need(k not in result, f"重复字段 {k}")
        result[k] = v
    return result


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_hash(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1048576), b""):
            h.update(chunk)
    return h.hexdigest()


def render(template, **values):
    return Template((TPL / template).read_text(encoding="utf-8")).substitute(values)


def number(x):
    return type(x) in (int, float) and math.isfinite(x)


def positive(x):
    return type(x) is int and x > 0


def filename(value):
    need(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.+-]*", value) and
         not value.endswith(".") and not re.fullmatch(r"(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?", value), "文件名非法")
    return value


def literal(v, incar=False):
    if type(v) is bool:
        return ".true." if v else ".false."
    if number(v):
        return str(v)
    if isinstance(v, list):
        need(v and all(not isinstance(x, list) for x in v), "要求非空一维数组")
        return (" " if incar else ", ").join(literal(x, incar) for x in v)
    need(isinstance(v, str) and v.strip() and not re.search(r"[\x00-\x1f'!;{}$\\]", v),
         "无效字符串或占位符")
    need(not incar or not re.search(r"[#=]", v), "INCAR 字符串不能含注释或赋值符")
    need(not v.startswith(("/", "~")) and ".." not in v.split("/"), "仅允许作业内相对路径")
    return v if incar else "'" + v + "'"


def table(rows):
    return "\n".join(" ".join(map(str, row)) for row in rows)


def path_points(rows):
    need(len(rows) >= 2 and all(len(r) == 4 and all(number(x) for x in r)
         and type(r[3]) is int and r[3] >= 0 for r in rows), "路径须给出坐标和分段点数")
    return f"{len(rows)}\n{table(rows)}"


def kpoints(stage, card):
    if stage == "bands":
        return "crystal_b\n" + path_points(card["path"])
    mesh = card["mesh"]
    need(len(mesh) == 3 and all(map(positive, mesh)), "网格应有三个正整数")
    if stage != "epw-nscf":
        offset = card["offset"]
        need(len(offset) == 3 and all(type(i) is int and i in (0, 1) for i in offset), "偏移应为 0/1")
        return "automatic\n" + table([mesh + offset])
    n = math.prod(mesh)
    need(n <= 1000000, "显式粗网格过大，请核实用途")
    origin = card["origin"]
    need(origin == "positive" or (origin == "centered" and n == 1),
         "BUG-007 · EPW 5.4.1 要求 [0,1)，请核实后用 origin=positive 新建候选，勿改旧波函数")
    axes = [[f"{i/m:.17g}" for i in range(m)] for m in mesh]
    return f"crystal\n{n}\n" + table((*pt, f"{1/n:.17g}") for pt in itertools.product(*axes))


def structure(card, fixed):
    s, pos, cell = (card[k] for k in ("species", "positions", "cell"))
    need(s and all(len(r) == 3 and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,2}", r[0])
                   and number(r[1]) and r[1] > 0 and filename(r[2]) for r in s), "物种、质量或 UPF 无效")
    labels = {r[0] for r in s}
    need(len(labels) == len(s) and labels == {p[0] for p in pos}
         and all(len(p) == 4 and all(map(number, p[1:])) for p in pos), "物种与分数坐标不符")
    need(len(cell) == 3 and all(len(r) == 3 and all(map(number, r)) for r in cell), "晶格须为 3×3 Å")
    a, b, c = cell
    volume = sum(a[i]*(b[(i+1)%3]*c[(i+2)%3]-b[(i+2)%3]*c[(i+1)%3]) for i in range(3))
    need(volume > 1e-10, "晶格体积非正或退化")
    fixed.update({"system.nat": len(pos), "system.ntyp": len(s), "control.pseudo_dir": "./pseudo"})
    return {"species": table(s), "positions": table(pos), "cell": table(cell)}


def groups_text(groups, order, required, fixed):
    need(set(groups) <= set(order), "存在非本阶段 namelist")
    values = {f"{g}.{k}": v for g, row in groups.items() for k, v in row.items()}
    for key, val in fixed.items():
        need(key not in values, f"{key} 由模板固定，删除重复赋值")
        values[key] = val
    missing = set(required) - values.keys()
    need(not missing, f"缺少 {sorted(missing)}")
    for key, val in values.items():
        k = key.split(".", 1)[1]
        need(re.fullmatch(r"[a-z][a-z0-9_]*(\([0-9,:]+\))?", k), f"字段无效 {key}")
        if k in ("nbnd", "nbndsub", "nstemp", "natoms", "nelements") or re.fullmatch("n[kq]f?[123]", k):
            need(positive(val), f"{key} 应为正整数")
        if k in ("ecutwfc", "ecutrho", "conv_thr", "tr2_ph", "deltae", "degaussw", "fsthick",
                 "forc_conv_thr", "lfactor", "scalebroad"):
            need(number(val) and val > 0, f"{key} 应为正数")
        if k == "degauss":
            need(number(val) and val >= 0, f"{key} 不得为负")
        if k in ("recover", "restart", "selecqread", "epbread"):
            need(val is False, "常规模板禁止隐式重启或复用旧筛选")
        if k == "restart_mode":
            need(val == "from_scratch", "重启需单独核实")
    result = []
    for group in order:
        lines = [f"  {key.split('.')[1]} = {literal(v)}" for key, v in values.items()
                 if key.startswith(group + ".")]
        if lines:
            result.extend(["&" + group.upper(), *lines, "/"])
    return "\n".join(result)


def make_input(card, spec):
    stage, exe = card["stage"], spec["exe"]
    fixed = spec["fixed"].copy()
    assets = card["assets"]
    fields = {"stage", "assets", "groups"}
    if exe == "vasp_std":
        tags = card["tags"]
        need(isinstance(tags, dict), "tags 须为对象")
        need(set(card) == fields - {"groups"} | {"tags"}, "核对 VASP 顶层字段")
        need(not tags.keys() & fixed.keys(), "不要覆盖固定 INCAR 标签")
        need(set(spec["required"]) <= tags.keys(), "缺少必需 INCAR 标签")
        need(all(re.fullmatch("[A-Z][A-Z0-9_]*", k) for k in tags), "INCAR 标签须大写")
        need({"POSCAR", "KPOINTS", "POTCAR"} <= assets.keys(), "缺少 VASP 输入摘要")
        need(all(number(tags[k]) and tags[k] > 0 for k in ("ENCUT", "EDIFF")), "核对 ENCUT 和 EDIFF")
        if "EDIFFG" in tags:
            need(number(tags["EDIFFG"]) and tags["EDIFFG"] != 0, "核对 EDIFFG")
        need(type(tags["ISTART"]) is int and tags["ISTART"] in (0, 1, 2), "核对 ISTART")
        for key in ("ISMEAR", "NSW", "IBRION", "ISIF", "ISYM", "LORBIT", "NEDOS", "NFREE"):
            need(key not in tags or type(tags[key]) is int, f"{key} 须为整数")
        for key in ("NEDOS", "NFREE"):
            need(key not in tags or positive(tags[key]), f"{key} 须为正整数")
        if stage == "vasp-relax":
            need(positive(tags["NSW"]) and tags["IBRION"] in (1, 2, 3), "该模板仅支持常规结构优化")
        charge = fixed.get("ICHARG", tags.get("ICHARG", 2 if tags["ISTART"] == 0 else 0))
        need(type(charge) is int and charge in (0, 1, 2, 11), "此模板不覆盖该 ICHARG")
        need(charge != 11 or fixed.get("ICHARG") == 11, "该阶段不支持固定电荷")
        need(charge != 0 or tags["ISTART"] != 0, "ICHARG=0 需要已核实的波函数")
        if charge in (1, 11):
            need("CHGCAR" in assets, "缺少上游 CHGCAR")
        if tags["ISTART"] != 0:
            need("WAVECAR" in assets, "缺少上游 WAVECAR")
        return render("vasp.INCAR.tpl", tags="\n".join(f"{k} = {literal(v, True)}"
                      for k, v in (fixed | tags).items()))
    groups = card["groups"]
    order = [spec["required"][0].split(".")[0]]
    title = tail = ""
    if exe == "ShengBTE":
        order = ["allocations", "crystal", "parameters", "flags"]
        need(set(card) == fields and {"FORCE_CONSTANTS_2ND", "FORCE_CONSTANTS_3RD"} <= assets.keys(),
             "核对 CONTROL 组及二三阶力常数")
        a, c = groups["allocations"], groups["crystal"]
        need(len(c["types"]) == a["natoms"] and len(c["elements"]) == a["nelements"], "晶胞计数不符")
        for k in (a["ngrid(:)"], c["scell(:)"]):
            need(len(k) == 3 and all(map(positive, k)), "网格/超胞须为正整数三元组")
        for name, n in [("lattvec", 3), ("positions", a["natoms"])]:
            for i in range(1, n+1):
                row = c[f"{name}(:,{i})"]
                need(len(row) == 3 and all(map(number, row)), "晶格或坐标维数不符")
        need(all(positive(x) and x <= a["nelements"] for x in c["types"]), "原子类型越界")
        params = groups["parameters"]
        need(("t" in params) != bool({"t_min", "t_max", "t_step"} & params.keys()), "指定单温度或温区")
        if "t" in params:
            need(number(params["t"]) and params["t"] > 0, "指定正温度")
        else:
            need(all(number(params.get(k)) for k in ("t_min", "t_max", "t_step"))
                 and 0 < params["t_min"] <= params["t_max"] and params["t_step"] > 0, "温区错误")
        need(all(type(groups["flags"][key]) is bool for key in ("nonanalytic", "convergence")),
             "nonanalytic 和 convergence 必须为布尔值")
        need("maxiter" not in params or positive(params["maxiter"]), "maxiter 必须为正整数")
        if groups["flags"]["nonanalytic"]:
            for i in range(1, 4):
                for tag in [f"epsilon(:,{i})"] + [f"born(:,{i},{n+1})" for n in range(a["natoms"])]:
                    need(len(c[tag]) == 3 and all(map(number, c[tag])), "核对介电张量与 Born 电荷")
        return render("sheng.CONTROL.tpl", groups=groups_text(groups, order, spec["required"], fixed))
    if exe == "pw.x":
        fields |= {"species", "positions", "cell"}
        fields |= {"path"} if stage == "bands" else {"mesh", "origin" if stage == "epw-nscf" else "offset"}
        order = ["control", "system", "electrons"]
        if stage.endswith("relax"):
            order += ["ions"] + (["cell"] if stage == "vc-relax" else [])
        geometry = structure(card, fixed)
        need(all("pseudo/" + r[2] in assets for r in card["species"]), "缺少对应 UPF 摘要")
        if groups["system"]["occupations"] == "smearing":
            need({"smearing", "degauss"} <= groups["system"].keys(), "缺少展宽方法或宽度")
            need(number(groups["system"]["degauss"]) and groups["system"]["degauss"] > 0,
                 "smearing 要求正的 degauss")
    if stage not in ("matdyn", "q2r"):
        fields.add("prefix")
        prefix = filename(card["prefix"])
        fixed.update({order[0]+".prefix": prefix, order[0]+".outdir": "./out"})
        save = "out/" + prefix + ".save/"
        if stage in ("bands", "nscf", "epw-nscf", "ph", "projwfc", "dos", "bands-pp", "epw-coarse"):
            need(save+"data-file-schema.xml" in assets, "缺少匹配 prefix 的上游 schema")
        if stage in ("bands", "nscf", "epw-nscf", "ph"):
            need(save+"charge-density.dat" in assets, "缺少电荷密度")
        if stage in ("ph", "projwfc", "epw-coarse"):
            need(any(k.startswith(save+"wfc") for k in assets), "缺少波函数")
    if stage == "matdyn":
        fields.add("path")
        tail = "\n" + path_points(card["path"])
        need(groups["input"]["flfrc"] in assets, "缺少力常数")
    if stage == "q2r":
        runpy.run_path(str(ROOT / ".dsh/skills/qe/scripts/qe_common.py"))["q2r_files"](
            groups["input"]["fildyn"], assets)
    if exe == "epw.x":
        title = "EPW " + stage + "\n"
        g = groups["inputepw"]
        need("dis_win_min" not in g, "目标版不采用 dis_win_min，核对 bands_skipped")
        need(all(positive(g.get(f"nk{i}")) and positive(g.get(f"nq{i}"))
                 and g[f"nk{i}"] % g[f"nq{i}"] == 0 for i in (1, 2, 3)),
             "逐轴 nk 应为 nq 的整数倍")
        for key in ("dis_froz_min", "dis_froz_max", "dis_win_max"):
            if key in g:
                need(number(g[key]), f"{key} 应为有限实数")
        if "dis_froz_min" in g and "dis_froz_max" in g:
            need(g["dis_froz_min"] < g["dis_froz_max"], "冻结窗上下界无效")
        if "dis_win_max" in g:
            need(all(g[k] <= g["dis_win_max"] for k in ("dis_froz_min", "dis_froz_max") if k in g),
                 "冻结窗超出外窗")
        if g.get("efermi_read"):
            need(number(g["fermi_energy"]), "缺少能量参考")
        for axis in ("k", "q"):
            key = f"fil{axis}f"
            if key in g:
                need(g[key].removeprefix("./") in assets and not any(
                    f"n{axis}f{i}" in g for i in (1, 2, 3)), "路径缺失或与细网格冲突")
        if g.get("band_plot"):
            need("filkf" in g or "filqf" in g, "绘制插值路径须给路径文件")
        if stage == "epw-coarse":
            folder = g["dvscf_dir"].removeprefix("./").rstrip("/") + "/"
            need(any(k.startswith(folder) and "dvscf" in k for k in assets), "缺少势微扰")
        else:
            need(f"out/{prefix}.epmatwp1" in assets, "须在 out/ 下给出匹配前缀的粗网格矩阵")
            need(number(g["degaussw"]) and number(g["fsthick"]) and 0 < 4*g["degaussw"] < g["fsthick"],
                 "核实展宽和窗口")
            if stage == "epw-ibte":
                need(positive(g["mob_maxiter"]), "核对迭代上限")
            temps = g["temps"]
            need(len(temps) == g["nstemp"] and all(number(t) and t > 0 for t in temps), "须显式列出各温度")
            need(number(g["ncarrier"]) and g["ncarrier"] != 0, "本模板用于非零载流子浓度")
    need(fields == card.keys(), f"核对顶层字段 {sorted(fields ^ card.keys())}")
    text = groups_text(groups, order, spec["required"], fixed)
    if exe == "pw.x":
        return render("pw.in.tpl", groups=text, kpoints=kpoints(stage, card), **geometry)
    return render("namelist.in.tpl", title=title, groups=text, tail=tail)


def epw_tools():
    scripts = str(ROOT / ".dsh/skills/qe/scripts")
    sys.path.insert(0, scripts)
    try:
        for mod in ("qe_common", "check_qe_input", "parse_qe"):
            if mod in sys.modules:
                need(Path(sys.modules[mod].__file__).resolve() == Path(scripts) / (mod + ".py"),
                     f"已加载其他来源的 {mod}，请在独立进程中执行")
        return runpy.run_path(str(Path(scripts) / "check_qe_epw.py"))
    finally:
        sys.path.remove(scripts)


def verify(folder, files, card, assets=None):
    for name, data in files.items():
        path = folder / name
        need(not path.is_symlink() and path.read_bytes() == data, f"{name} 与候选不符")
    if assets is not None:
        for name, digest in card["assets"].items():
            p = assets / name
            need(p.resolve() == assets.resolve() / name and p.is_file() and p.stat().st_size > 0
                 and file_hash(p) == digest, f"缺失、链接或摘要不符 {name}")
        if card["stage"] == "q2r":
            runpy.run_path(str(ROOT / ".dsh/skills/qe/scripts/qe_common.py"))["q2r_files"](
                card["groups"]["input"]["fildyn"], card["assets"], assets)
    spec = STAGES[card["stage"]]
    warnings = []
    if spec["exe"] == "pw.x":
        cmd = [sys.executable, "-B", "-X", "utf8", str(ROOT / ".dsh/skills/qe/scripts/check_qe_input.py"),
               str(folder / spec["input"])]
        if assets is not None:
            cmd.extend(["--upf-dir", str(assets / "pseudo")])
        result = subprocess.run(cmd, capture_output=True, encoding="utf-8")
        need(result.returncode == 0, result.stdout or result.stderr)
        warnings = json.loads(result.stdout)["warnings"]
    elif spec["exe"] == "epw.x":
        options = epw_tools()
        params, _ = options["group_from"](folder / spec["input"], "inputepw")
        issues = []
        options["epw_options"](params, issues, warnings)
        need(not issues, "；".join(issues))
    return {"stage": card["stage"], "candidate": "matched", "asset_count": len(card["assets"]),
            "asset_bytes_checked": assets is not None, "warnings": warnings,
            "pending": "仅核对列出的输入，程序、依赖、收敛、调度和适用性仍需核实",
            "sha256": {k: sha(data) for k, data in files.items()}}


def skeleton(stage):
    spec = STAGES[stage]
    exe = spec["exe"]
    card = {"stage": stage, "assets": {}}
    if exe == "vasp_std":
        card["tags"] = dict.fromkeys(spec["required"])
        card["assets"] = dict.fromkeys(["POSCAR", "KPOINTS", "POTCAR"])
        if spec["fixed"].get("ICHARG") == 11:
            card["assets"]["CHGCAR"] = None
        return card
    groups = card["groups"] = {}
    for key in spec["required"]:
        name, key = key.split(".")
        groups.setdefault(name, {})[key] = None
    if exe == "ShengBTE":
        card["assets"] = dict.fromkeys(["FORCE_CONSTANTS_2ND", "FORCE_CONSTANTS_3RD"])
        groups["parameters"]["t"] = None
        for i in (1, 2, 3):
            groups["crystal"][f"lattvec(:,{i})"] = []
        groups["crystal"]["positions(:,1)"] = []
    elif stage not in ("matdyn", "q2r"):
        card["prefix"] = None
    if exe == "pw.x":
        card.update(species=[], positions=[], cell=[])
        if stage != "bands":
            card["mesh"] = []
            if stage == "epw-nscf":
                card["origin"] = "positive"
            else:
                card["offset"] = []
    if stage in ("bands", "matdyn"):
        card["path"] = []
    return card
