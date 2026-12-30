"""比较 QE 7.0 matdyn.x 的 flfrq（cm⁻¹）和配套 EPW 的 phband.freq（meV）。"""
import argparse
import math
from pathlib import Path
import re

from qe_common import integer, number, positive, read, run

# CODATA，1 meV 对应的波数（cm⁻¹）。
CM_PER_MEV = 8.065543937


def columns(row, count, width):
    values = row.split()
    if len(values) != count and len(row) == count*width:
        values = [row[i:i+width].strip() for i in range(0, len(row), width)]
    if len(values) != count:
        raise ValueError(f"记录列数不符，应有 {count} 列，请核对程序、分行与文件完整性")
    return [number(v) for v in values]


def load(path, epw):
    text, source = read(path)
    rows = iter(s for s in text.splitlines() if s.strip())
    header = re.fullmatch(r"\s*&plot\s+nbnd\s*=\s*(\d+)\s*,\s*nks\s*=\s*(\d+)\s*/\s*",
                          next(rows, ""), re.I)
    if not header:
        raise ValueError(f"{path.name} 缺少 &plot nbnd=..., nks=... / 文件头")
    modes, nq = map(integer, header.groups())
    if modes % 3:
        raise ValueError("声子支数应为 3×nat")
    per_row, width = (1000, 14) if epw else (6, 10)
    points = []
    for i in range(nq):
        try:
            coord = next(rows)
            # 两程序均写 10x,3f10.6，按定宽兼容相邻负数。
            q = columns(coord[10:] if len(coord) == 40 and coord[:10].isspace() else coord, 3, 10)
            freq = []
            for j in range(0, modes, per_row):
                freq.extend(columns(next(rows), min(per_row, modes-j), width))
        except (StopIteration, ValueError) as exc:
            raise ValueError(f"{path.name} 第 {i+1} 个 q 点记录不完整或格式错误 {exc}") from exc
        points.append((q, sorted(freq)))
    if next(rows, None) is not None:
        raise ValueError(f"{path.name} 有多余记录")
    return points, source


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--matdyn", type=Path, required=True, help="原始 flfrq，cm⁻¹")
    p.add_argument("--epw", type=Path, required=True, help="原始 phband.freq，meV")
    p.add_argument("--tol-cm1", required=True, help="本次允许的最大绝对差上限，cm⁻¹")
    a = p.parse_args()
    tolerance = positive(a.tol_cm1)
    ref, rs = load(a.matdyn, False)
    test, ts = load(a.epw, True)
    if rs["sha256"] == ts["sha256"]:
        raise ValueError("请提供两条独立来源的输出")
    modes = len(ref[0][1])
    if len(ref) != len(test) or modes != len(test[0][1]):
        raise ValueError("q 点数或声子支数不一致")
    worst, peak, squares = None, -1, 0
    neg_ref = neg_test = changes = 0
    for i, ((q, left), (qt, right)) in enumerate(zip(ref, test), 1):
        if any(abs(x-y) > 1.000001e-6 for x, y in zip(q, qt)):
            raise ValueError(f"第 {i} 个 q 点坐标或顺序不符，请核对倒格基和路径")
        for rank, (x, y) in enumerate(zip(left, right), 1):
            delta = abs(x-y*CM_PER_MEV)
            squares += delta**2
            neg_ref += x < 0
            neg_test += y < 0
            changes += (x < 0) != (y < 0)
            if delta > peak:
                peak = delta
                worst = {"q_index": i, "q_cartesian_2pi_alat": q, "frequency_rank": rank,
                         "matdyn_cm1": x, "epw_meV": y}
    warnings = []
    if neg_ref or neg_test:
        warnings.append("存在负频，保留符号参与比较。须另查振型、ASR、网格及结构稳定性")
    issues = ["最大绝对差超过给定上限"] if peak > tolerance else []
    return {"ok": not issues, "scientific_release": False, "issues": issues, "warnings": warnings,
            "sources": {"matdyn": rs, "epw": ts}, "q_count": len(ref), "modes": modes,
            "negative_matdyn": neg_ref, "negative_epw": neg_test, "negative_flag_changes": changes,
            "cm1_per_meV": CM_PER_MEV, "tolerance_cm1": tolerance, "max_cm1": peak,
            "rms_cm1": math.sqrt(squares/(modes*len(ref))), "worst": worst,
            "scope": "只比较同序 q 点的有符号频率集合，未验证单位来源、晶胞、振型、长程项或电声矩阵"}


if __name__ == "__main__":
    raise SystemExit(run(main))
