"""逐 k 核对 Wannier90 3.1 常规解纠缠能窗。读取同一轮 .win 与排带后的 .eig。"""
import argparse
import math
from pathlib import Path
import re

from qe_common import integer, number, read, run


def settings(text):
    keys = {"num_bands", "num_wann", "mp_grid", "dis_win_min", "dis_win_max",
            "dis_froz_min", "dis_froz_max", "dis_spheres_num"}
    values = {}
    for line in text.splitlines():
        line = re.split(r"[!#]", line, maxsplit=1)[0].strip().lower()
        if not line:
            continue
        parts = re.split(r"\s*[:=]\s*|\s+", line, maxsplit=1)
        key = parts[0]
        if key in keys:
            if key in values or len(parts) != 2:
                raise ValueError(f".win 中 {key} 重复或缺值")
            values[key] = parts[1]
    for key in ("num_bands", "num_wann", "mp_grid"):
        if key not in values:
            raise ValueError(f"本检查需在 .win 中显式给出 {key}")
    grid = [integer(s) for s in values["mp_grid"].split()]
    if len(grid) != 3 or integer(values.get("dis_spheres_num", 0), 0):
        raise ValueError("只支持三维 mp_grid 上所有 k 点使用相同能窗")
    nb, nw = integer(values["num_bands"]), integer(values["num_wann"])
    if nb <= nw:
        raise ValueError("仅核对解纠缠分支，要求排带后 num_bands > num_wann")
    return nb, nw, grid, {k: number(v) for k, v in values.items() if k.startswith(("dis_win", "dis_froz"))}


def spectrum(text, nb, nk):
    energies = []
    for line_no, row in enumerate(text.splitlines(), 1):
        if not row.strip():
            continue
        fields = row.split()
        # QE 7.0 pw2wannier90 的 2i5,f18.12 在大编号时可能没有分隔空格。
        if len(fields) != 3 and len(row) == 28:
            fields = [s.strip() for s in (row[:5], row[5:10], row[10:])]
        k, band = divmod(len(energies), nb)
        if (len(fields) != 3 or integer(fields[0]) != band+1
                or integer(fields[1]) != k+1 or k >= nk):
            raise ValueError(f".eig 第 {line_no} 行应按 k 依次给排带后的带号、k 序号和 eV 能量")
        e = number(fields[2])
        if band and e < energies[-1]:
            raise ValueError(f".eig 第 {line_no} 行能量次序异常，请核对来源和带序")
        energies.append(e)
    if len(energies) != nk*nb:
        raise ValueError(f".eig 需要 {nk*nb} 条本征值，实际 {len(energies)} 条")
    return energies


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--win", required=True, type=Path)
    p.add_argument("--eig", required=True, type=Path)
    args = p.parse_args()
    win, ws = read(args.win)
    eig, es = read(args.eig)
    nb, nw, grid, bounds = settings(win)
    nk = math.prod(grid)
    energies = spectrum(eig, nb, nk)
    lo = bounds.get("dis_win_min", min(energies))
    hi = bounds.get("dis_win_max", max(energies))
    top = bounds.get("dis_froz_max")
    bottom = bounds.get("dis_froz_min", lo)
    if lo > hi or ("dis_froz_min" in bounds and top is None):
        raise ValueError("外窗上下界颠倒或冻结窗缺 dis_froz_max")
    if top is not None and not lo <= bottom <= top <= hi:
        raise ValueError("本检查要求冻结窗有序且包含于外窗")
    issues, warnings = [], []
    least, most = nb, 0
    short, excess = [], []
    for k in range(nk):
        row = energies[k*nb:(k+1)*nb]
        outer = sum(lo <= v <= hi for v in row)
        frozen = sum(bottom <= v <= top for v in row) if top is not None else 0
        least, most = min(least, outer), max(most, frozen)
        if outer < nw:
            short.append({"k_index": k+1, "states": outer})
        if frozen > nw:
            excess.append({"k_index": k+1, "states": frozen})
    if short:
        issues.append(f"{len(short)} 个 k 点外窗态数少于 num_wann")
    if excess:
        issues.append(f"{len(excess)} 个 k 点冻结态数超过 num_wann")
    if top is not None and not most:
        warnings.append("给定冻结窗未包含任何态，请复核能量零点和目标带")
    return {"ok": not issues, "scientific_release": False, "issues": issues, "warnings": warnings,
            "sources": {"win": ws, "eig": es}, "mp_grid": grid, "k_count": nk,
            "num_bands": nb, "num_wann": nw, "outer_eV": [lo, hi],
            "frozen_eV": [bottom, top] if top is not None else None,
            "min_outer": least, "max_frozen": most, "outer_shortfall": short, "frozen_excess": excess,
            "scope": "仅按文件精度计数，未验证 k 坐标、排带来源、投影、目标态覆盖或插值误差"}


if __name__ == "__main__":
    raise SystemExit(run(main))
