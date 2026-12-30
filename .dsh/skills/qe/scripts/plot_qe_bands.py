"""绘制 bands.x 的 .gnu 或 Wannier90 的两列能带文件。"""
import argparse
from pathlib import Path

import numpy as np

from qe_common import integer, number, read, run
from qe_plot import bands, canvas, options, save


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bands", type=Path)
    options(parser)
    labels = parser.add_mutually_exclusive_group()
    labels.add_argument("--tick", action="append", nargs=2, metavar=("INDEX", "LABEL"),
                        help="从 1 起的路径点及标签，如 --tick 1 Γ")
    labels.add_argument("--labels", type=Path, help="Wannier90 的 *_band.labelinfo.dat")
    parser.add_argument("--occupied", type=integer, help="已核实固定占据的价带条数，限单通道")
    parser.add_argument("--break-before", action="append", type=integer, default=[],
                        help="在指定点前断开路径，点号从 1 起，可重复指定多个断点")
    args = parser.parse_args()
    x, energy, source = bands(args.bands)
    info = {"source": source, "k_count": len(x), "band_count": energy.shape[1]}
    ticks = args.tick or []
    if args.labels:
        text, info["labels"] = read(args.labels)
        for line in text.splitlines():
            parts = line.split()
            if not parts or parts[0].startswith("#"):
                continue
            if len(parts) < 3:
                raise ValueError("高对称点标签应含名称、序号、累计距离")
            idx = integer(parts[1])
            if idx > len(x) or abs(x[idx-1] - number(parts[2])) > 1e-5:
                raise ValueError("标签与实际路径不匹配")
            ticks.append((idx, parts[0]))
    marks = {}
    previous = 0
    for raw, label in ticks:
        idx = integer(raw)
        if idx <= previous or idx > len(x) or not label.strip():
            raise ValueError("标签序号应从 1 起递增且不越界")
        previous = idx
        marks.setdefault(x[idx-1], []).append(label)
    stops = sorted(set(args.break_before))
    if any(i <= 1 or i > len(x) for i in stops) or len(stops) != len(args.break_before):
        raise ValueError("路径断点必须是 2 至末点之间的不同点号")
    edges = [0] + [i-1 for i in stops] + [len(x)]
    if any(right-left < 2 for left, right in zip(edges, edges[1:])):
        raise ValueError("路径各段至少需要两个点")
    fig, ax = canvas(args)
    for left, right in zip(edges, edges[1:]):
        ax.plot(x[left:right], energy[left:right] - args.zero, color="#165B81", lw=1.2)
    if stops:
        info["break_before"] = stops
    ax.set_xlim(x[0], x[-1])
    ax.set_xlabel("Wave vector" if marks else "Path distance (input units)")
    if marks:
        for pos in marks:
            ax.axvline(pos, color="#C6D2DA", lw=0.8, zorder=0)
        ax.set_xticks(list(marks), [" | ".join(v) for v in marks.values()])
    if args.occupied:
        n = args.occupied
        if n >= energy.shape[1]:
            raise ValueError("未包含未占据带")
        ordered = np.sort(energy, axis=1)
        v, c = ordered[:, n-1], ordered[:, n]
        for values, extremum, color, key in ((v, v.max(), "#994D00", "vbm"),
                                              (c, c.min(), "#09725E", "cbm")):
            idx = np.flatnonzero(np.isclose(values, extremum, atol=1e-6, rtol=0))
            ax.scatter(x[idx], values[idx]-args.zero, color=color, zorder=4, s=28, label=key.upper())
            info["path_" + key] = {"energy_eV": float(extremum), "indices": (idx+1).tolist()}
        info["path_gap_eV"] = float(c.min() - v.max())
        info["scope"] = "固定占据假设下的路径极值，不能证明全布里渊区带隙"
        ax.legend(frameon=False)
    return {**save(fig, args), **info}


if __name__ == "__main__":
    raise SystemExit(run(main))
