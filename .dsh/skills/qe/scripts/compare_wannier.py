"""同一路径上按已确认的连续带子空间，比较 DFT 和 Wannier 本征值集合。"""
import argparse
from pathlib import Path

import numpy as np

from qe_common import integer, number, positive, read, run
from qe_plot import bands


def coords(path, count):
    text, source = read(path)
    rows = [row.split() for row in text.splitlines() if row.strip() and not row.startswith("#")]
    if rows and len(rows[0]) == 1 and integer(rows[0][0]) == count:
        rows.pop(0)
    if len(rows) != count or any(len(row) not in (3, 4) for row in rows):
        raise ValueError("每个采样点须给三列分数倒空间坐标，第四列权重可选")
    return np.array([[number(v) for v in row[:3]] for row in rows]), source


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("dft", "wannier", "dft-k", "wannier-k"):
        p.add_argument("--" + key, required=True, type=Path)
    p.add_argument("--first-band", required=True, type=integer, help="从 1 起的 DFT 能量排序首带")
    p.add_argument("--window", nargs=2, type=number, required=True, help="对齐后比较的 eV 范围")
    p.add_argument("--dft-zero", required=True, type=number)
    p.add_argument("--wannier-zero", required=True, type=number)
    p.add_argument("--tol-mev", default=10.0, type=positive, help="严格上限，默认取项目带边标准")
    a = p.parse_args()
    _, dft, ds = bands(a.dft)
    _, wan, ws = bands(a.wannier)
    if ds["sha256"] == ws["sha256"] or a.dft.samefile(a.wannier):
        raise ValueError("不能使用同一份能带数据自证插值精度")
    if a.dft_k.samefile(a.wannier_k):
        raise ValueError("请分别提供两次计算实际输出的坐标文件")
    kd, dks = coords(a.dft_k, len(dft))
    kw, wks = coords(a.wannier_k, len(wan))
    if kd.shape != kw.shape or np.max(np.abs(kd-kw-np.rint(kd-kw))) > 1.1e-6:
        raise ValueError("路径点数量、顺序或坐标不符，不自动插值或重排")
    lo, hi = a.window
    if lo >= hi:
        raise ValueError("能量窗上下界错误")
    dft = np.sort(dft, axis=1) - a.dft_zero
    wan = np.sort(wan, axis=1) - a.wannier_zero
    start, stop = a.first_band-1, a.first_band-1+wan.shape[1]
    if stop > dft.shape[1]:
        raise ValueError("DFT 带数不足")
    # 例如 6.7 - 6.6 比 0.1 多几个浮点末位。只放宽闭窗掩码，不放宽误差上限。
    margin = 8 * np.finfo(float).eps * max(1., abs(lo), abs(hi), abs(a.dft_zero),
                                          abs(a.wannier_zero))

    def included(energy):
        return (lo - margin <= energy) & (energy <= hi + margin)

    inside = included(dft)
    if not np.any(inside) or np.any(inside[:, :start]) or np.any(inside[:, stop:]):
        raise ValueError("窗口为空或带映射遗漏窗内 DFT 态")
    mask = inside[:, start:stop] | included(wan)
    delta = np.abs(dft[:, start:stop]-wan) * 1000
    i, j = np.unravel_index(np.argmax(np.where(mask, delta, -1)), delta.shape)
    peak = float(delta[i, j])
    return {"ok": peak < a.tol_mev and not np.isclose(peak, a.tol_mev, rtol=1e-12, atol=0),
            "scientific_release": False, "sources": [ds, ws, dks, wks], "window_eV": a.window,
            "dft_zero_eV": a.dft_zero, "wannier_zero_eV": a.wannier_zero,
            "first_band": a.first_band, "compared_states": int(mask.sum()),
            "compared_k": int(mask.any(axis=1).sum()), "total_k": len(kd),
            "tolerance_meV_exclusive": a.tol_mev, "max_meV": peak,
            "rms_meV": float(np.sqrt(np.mean(delta[mask]**2))),
            "worst": {"k_index": int(i)+1, "fractional": kd[i].tolist(),
                      "dft_energy_rank": int(j)+start+1},
            "scope": "仅比较指定连续子空间的能谱，须独立确认同基、能量零点、轨道及窗覆盖"}


if __name__ == "__main__":
    raise SystemExit(run(main))
