#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
DP（形变势）模型：由 C、E1、m* 计算载流子迁移率 μ 和弛豫时间 τ。

三个输入从哪来：
    输入同一方向的弹性常数、已对齐的形变势和有效质量。

python3 calc_mobility.py --C11 50.4 --E1e 2.34 --E1h -1.87 --me 0.31 --mh 0.45
    python3 calc_mobility.py --C11 50.4 --E1e 2.34 --E1h -1.87 --me 0.31 --mh 0.45 \
                             --Tmin 300 --Tmax 900 --dT 50 --plot
    python3 calc_mobility.py --C11 5.04e10 --c-unit Pa ...   # C11 直接给 Pa

公式（Xi 2012 式 22，3D）：
    μ = 2√(2π)·e·C·ħ⁴ / [3·(k_BT)^{3/2}·E1²·m*^{5/2}]
    打包后：μ[cm²/Vs] = 3.17501303e-4 · C[Pa] / (E1[eV]² · m_r^{5/2} · T^{3/2})
    τ = μ·m*/e

⚠️ 式 (22) 分子是 **2√(2π)**（π 在根号内），不是 2√2·π；两者差 √π ≈ 1.7725 倍。
   原文见 `Xi et al. (2012)` 第 6 页右栏式 (22)（DOI 10.1039/c2nr30585b）。
"""
import argparse
import math
from decimal import Decimal, InvalidOperation, localcontext
import os

E_CHARGE = 1.602176634e-19   # C
M0 = 9.1093837015e-31        # kg
COEF = 3.17501303e-4         # 见文件头（Xi 式 22，2√(2π) 版）


def mu_of_T(C_pa, E1_eV, mr, T):
    return COEF * C_pa / (E1_eV ** 2 * mr ** 2.5 * T ** 1.5)


def tau_of(mu_cm2, mr):
    """μ[cm²/Vs] 与 m*[m0] → τ[s]"""
    return mu_cm2 * 1e-4 * mr * M0 / E_CHARGE


def kelvin(token):
    try:
        value = Decimal(token)
        if value.is_finite() and 0 < float(value) < math.inf:
            return value
    except (InvalidOperation, OverflowError, ValueError):
        pass
    raise argparse.ArgumentTypeError("请给出正且有限的开尔文温度或步长")


def temperatures(lo, hi, step):
    """Exact decimal indices with no tolerance beyond the upper bound."""
    if hi < lo:
        raise ValueError("Tmax 小于 Tmin")
    with localcontext() as ctx:
        inputs = (lo, hi, step)
        ctx.prec = max(v.adjusted() for v in inputs) - min(v.as_tuple().exponent for v in inputs) + 10
        span = hi - lo
        if span > step * 100000:
            raise ValueError("扫描范围超过 100000 个步长，请分段处理")
        previous = 0.0
        for index in range(int(span // step) + 1):
            exact = lo + index * step
            numeric = float(exact)
            if numeric <= previous:
                raise ValueError("相邻温度无法按当前数值精度区分")
            previous = numeric
            yield format(exact.normalize(), "f"), numeric


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--C11", type=float, required=True, help="C11，单位由 --c-unit 决定")
    ap.add_argument("--c-unit", "--C-unit", dest="c_unit", choices=["GPa", "Pa"],
                    default="GPa",
                    help="--C11 的单位（默认 GPa）")
    ap.add_argument("--E1e", type=float, required=True, help="电子形变势，eV")
    ap.add_argument("--E1h", type=float, required=True, help="空穴形变势，eV")
    ap.add_argument("--me", type=float, required=True, help="电子有效质量，单位 m0")
    ap.add_argument("--mh", type=float, required=True, help="空穴有效质量，单位 m0")
    ap.add_argument("--Tmin", type=kelvin, default="300")
    ap.add_argument("--Tmax", type=kelvin, default="900")
    ap.add_argument("--dT", type=kelvin, default="50")
    ap.add_argument("--plot", action="store_true")
    ap.add_argument("--outdir", default="result")
    args = ap.parse_args()

    C_pa = args.C11 * 1e9 if args.c_unit == "GPa" else args.C11
    E1e = abs(args.E1e)
    E1h = abs(args.E1h)

    if not all(math.isfinite(v) and v > 0 for v in (C_pa, args.me, args.mh, E1e, E1h)):
        ap.error("弹性常数、质量和形变势幅值须为正且有限，请检查单位换算")
    rows = []
    try:
        for label, T in temperatures(args.Tmin, args.Tmax, args.dT):
            mue = mu_of_T(C_pa, E1e, args.me, T)
            muh = mu_of_T(C_pa, E1h, args.mh, T)
            te = tau_of(mue, args.me) * 1e15
            th = tau_of(muh, args.mh) * 1e15
            if not all(math.isfinite(v) and v > 0 for v in (mue, muh, te, th)):
                raise ValueError("迁移率或弛豫时间超出数值范围")
            rows.append((label, mue, muh, te, th))
    except ArithmeticError:
        ap.error("物性计算溢出或下溢，请检查参数和单位")
    except ValueError as exc:
        ap.error(str(exc))

    log = []

    def emit(s=""):
        print(s)
        log.append(s)

    emit("输入：")
    emit("  C11 = %.4g GPa = %.4e Pa（--c-unit %s）" % (C_pa / 1e9, C_pa, args.c_unit))
    emit("  E1e = %+.4f eV    E1h = %+.4f eV  （取绝对值代入）" % (args.E1e, args.E1h))
    emit("  me  = %.4f m0     mh  = %.4f m0" % (args.me, args.mh))
    emit()
    emit("%8s %14s %14s %12s %12s" % ("T(K)", "μ_e(cm²/Vs)", "μ_h(cm²/Vs)", "τ_e(fs)", "τ_h(fs)"))
    emit("-" * 66)

    for row in rows:
        emit("%8s %14.4g %14.4g %12.4g %12.4g" % row)

    emit()
    # ★ 首行温度按实际取：旧实现把 rows[0] 固定标成 "300 K"，
    #   用 --Tmin 600 之类跑时标题与数值不符，抄进报告就错。
    mue300 = rows[0][1]
    muh300 = rows[0][2]
    emit("%s K 结果（首行；由 --Tmin 决定，不一定是 300 K）：" % rows[0][0])
    emit("   μ_e = %.4g cm²/(V·s)    τ_e = %.4g fs" % (mue300, rows[0][3]))
    emit("   μ_h = %.4g cm²/(V·s)    τ_h = %.4g fs" % (muh300, rows[0][4]))

    bad = False
    for nm, v in (("μ_e", mue300), ("μ_h", muh300)):
        if v < 1e-1 or v > 1e4:
            emit("   !! %s = %.3g 超出常见范围（1–1000 cm²/Vs），检查 C 的单位是否用了 Pa" % (nm, v))
            bad = True
    for nm, v in (("τ_e", rows[0][3]), ("τ_h", rows[0][4])):
        if v < 0.1 or v > 1e3:
            emit("   !! %s = %.3g fs 超出常见范围（1–100 fs）" % (nm, v))
            bad = True
    if not bad:
        emit("   量级检查通过（μ 在 0.1–1e4 cm²/Vs、τ 在 0.1–1e3 fs）")
        emit("请独立验证三维标量模型、散射机制和多谷假设。")

    emit()
    emit("温度标度（用于检查）：μ ∝ T^-1.5，τ ∝ T^-1.5（τ = μ·m*/e）")

    try:
        os.makedirs(args.outdir, exist_ok=False)
    except OSError as exc:
        ap.error(str(exc))
    csv = os.path.join(args.outdir, "mu_tau_vs_T.csv")
    with open(csv, "x", encoding="utf-8", newline="\n") as f:
        f.write("T_K,mu_e_cm2Vs,mu_h_cm2Vs,tau_e_fs,tau_h_fs\n")
        for r in rows:
            f.write("%s,%.12g,%.12g,%.12g,%.12g\n" % r)
    with open(os.path.join(args.outdir, "mobility.txt"), "x", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(log) + "\n")
    print("\n数据: %s" % csv)

    if args.plot:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        T = [float(r[0]) for r in rows]
        fig, ax = plt.subplots(figsize=(4.2, 3.2))
        ax.semilogy(T, [r[1] for r in rows], "o-", ms=3, label="electron")
        ax.semilogy(T, [r[2] for r in rows], "s-", ms=3, label="hole")
        ax.set_xlabel("T (K)")
        ax.set_ylabel("mobility (cm$^2$/V·s)")
        ax.legend()
        fig.tight_layout()
        out = os.path.join(args.outdir, "mobility_vs_T.png")
        fig.savefig(out, dpi=150)
        plt.close(fig)
        print("图: %s" % out)


if __name__ == "__main__":
    main()
