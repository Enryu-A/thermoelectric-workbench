"""QE 能带数据读取以及共用的显式能量参考和输出规则。"""
import hashlib
from io import BytesIO
from pathlib import Path

import numpy as np

from qe_common import number, read


def bands(path):
    text, source = read(path)
    blocks, block = [], []
    for line in text.splitlines() + [""]:
        if line.lstrip().startswith("#"):
            continue
        if not line.strip():
            if block:
                blocks.append(block)
                block = []
            continue
        cols = line.split()
        if len(cols) != 2:
            raise ValueError("需要按空行分带的两列路径距离和能量（eV）")
        block.append([number(v) for v in cols])
    if not blocks or len(blocks[0]) < 2 or any(len(b) != len(blocks[0]) for b in blocks):
        raise ValueError("空文件、路径过短或能带长度不一致")
    data = np.asarray(blocks)
    axis = data[0, :, 0]
    if np.any(np.diff(axis) < 0) or axis[0] >= axis[-1] or not np.allclose(
            data[:, :, 0], axis, atol=1e-8, rtol=0):
        raise ValueError("路径没有单调延伸或各带的路径不同")
    return axis, data[:, :, 1].T, source


def options(p):
    p.add_argument("--zero", type=number, required=True, help="与文件同一标尺的绘图零点，eV")
    p.add_argument("--reference", required=True, choices=("VBM", "Fermi", "absolute", "custom"))
    p.add_argument("--ylim", nargs=2, type=number, metavar=("LOW", "HIGH"), help="相对零点，eV")
    p.add_argument("--out", type=Path, required=True, help="新建 .svg、.pdf 或 .png")


def canvas(args):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    if args.reference == "absolute" and args.zero != 0:
        raise ValueError("absolute 只能搭配 --zero 0")
    if args.ylim and args.ylim[0] >= args.ylim[1]:
        raise ValueError("纵轴上下限顺序错误")
    plt.rcParams.update({"svg.fonttype": "none", "pdf.fonttype": 42, "font.family": "sans-serif",
                         "font.sans-serif": ["Arial", "DejaVu Sans", "Liberation Sans",
                                             "Microsoft YaHei", "SimHei", "Noto Sans CJK SC"],
                         "axes.spines.top": False, "axes.spines.right": False, "font.size": 10,
                         "axes.labelsize": 11, "axes.labelpad": 6, "text.usetex": False,
                         "text.parse_math": False, "savefig.dpi": 320})
    fig, ax = plt.subplots(figsize=(183/25.4, 120/25.4), layout="constrained")
    label = {"absolute": "Energy", "VBM": "E − VBM", "Fermi": "E − Fermi energy",
             "custom": f"E − ({args.zero:g} eV)"}[args.reference]
    ax.set_ylabel(label + " (eV)")
    if args.reference != "absolute":
        ax.axhline(0, lw=1, ls="--", color="#A54D24", zorder=1)
    if args.ylim:
        ax.set_ylim(*args.ylim)
    return fig, ax


def save(fig, args):
    import matplotlib.pyplot as plt
    fmt = args.out.suffix.lower().lstrip(".")
    if fmt not in {"svg", "png", "pdf"}:
        raise ValueError("选择 .svg、.pdf 或 .png")
    output = BytesIO()
    try:
        fig.savefig(output, format=fmt)
    finally:
        plt.close(fig)
    data = output.getvalue()
    with args.out.open("xb") as stream:
        stream.write(data)
    return {"ok": True, "reference": args.reference, "zero_eV": args.zero, "ylim_eV": args.ylim,
            "plot": args.out.name, "sha256": hashlib.sha256(data).hexdigest()}
