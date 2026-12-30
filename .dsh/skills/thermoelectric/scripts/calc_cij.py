#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
从 strains/*/OUTCAR 的应力算弹性常数（应变-应力法，中心差分）。

用法（在含十二组应变输出的隔离目录运行）：
    python3 calc_cij.py
    python3 calc_cij.py --strain 0.01

输出：屏幕表格 + result/elastic.txt

单位：VASP 的 "in kB" 是 kBar，1 kB = 0.1 GPa，脚本里已换算。
符号：VASP 的 "in kB" **压应力为正**，与"张力为正"的通用约定相反，
      所以内部一律先取 σ = -(OUTCAR 值) 再做中心差分（见 diff()）。
      判据：+0.01 张应变一侧的 OUTCAR 应力分量为负，算出的 Cij 为正。
立方体系：C11 C12 C44 三个独立常数，其余由对称性给出。
"""
import argparse
import math
import os
import sys

# Voigt 索引：0=xx 1=yy 2=zz 3=xy 4=yz 5=zx
PAIRS = [
    ("e1", "xx"),
    ("e2", "yy"),
    ("e3", "zz"),
    ("e6", "xy"),
    ("e4", "yz"),
    ("e5", "zx"),
]


def last_stress(fn):
    """取 OUTCAR 里最后一条 'in kB' 的 6 个应力分量（kBar）。"""
    s = None
    try:
        with open(fn, encoding="utf-8", errors="ignore") as f:
            for line in f:
                if "in kB" in line:
                    p = line.split()
                    try:
                        s = [float(x) for x in p[2:8]]
                    except (ValueError, IndexError):
                        pass
    except FileNotFoundError:
        return None
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--strain", type=float, default=0.01)
    ap.add_argument("--dir", default="strains")
    ap.add_argument("--outdir", default="result")
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")

    d = args.strain
    if not math.isfinite(d) or d <= 0:
        ap.error("--strain 必须为有限正数")
    log = []

    def emit(s=""):
        print(s)
        log.append(s)

    stresses = {}
    missing = []
    for tag, _ in PAIRS:
        for sign in ("p", "m"):
            name = tag + sign
            fn = os.path.join(args.dir, name, "OUTCAR")
            s = last_stress(fn)
            if s is None:
                missing.append(name)
            else:
                stresses[name] = s
            print("%-6s %s" % (name, "ok" if s else "缺失"))

    if missing:
        emit()
        emit("以下目录没有可用的应力，先补算： " + " ".join(missing))
        if len(missing) == 12:
            raise SystemExit("一个都没读到，检查路径")

    def diff(tag, comp):
        p = stresses.get(tag + "p")
        m = stresses.get(tag + "m")
        if not p or not m:
            return None
        # ★ 符号：VASP 的 "in kB" 输出**压应力为正**（与"张力为正"的通用约定相反），
        #   所以物理应力 σ = -(OUTCAR 值)。中心差分再补一个负号：
        #       C = [σ(+d) − σ(−d)] / (2d) = −[σ_vasp(+d) − σ_vasp(−d)] / (2d)
        #   旧实现漏了这个负号，C11/C12/C44 会**整体反号**，弹性模量、稳定性判据
        #   和各向异性因子全部随之出错。
        #   判据：立方体系受张应变时 VASP 给负值，此处应得正的弹性常数。
        return -(p[comp] - m[comp]) / (2.0 * d) * 0.1  # kBar -> GPa

    c11_list, c12_list, c44_list = [], [], []
    for tag, kind in (("e1", "xx"), ("e2", "yy"), ("e3", "zz")):
        i = {"xx": 0, "yy": 1, "zz": 2}[kind]
        v = diff(tag, i)
        if v is not None:
            c11_list.append(v)
            # 横向应力取另外两个正分量中的第一个
            j = {"xx": 1, "yy": 2, "zz": 0}[kind]
            w = diff(tag, j)
            if w is not None:
                c12_list.append(w)

    for tag, comp in (("e6", 3), ("e4", 4), ("e5", 5)):
        v = diff(tag, comp)
        if v is not None:
            c44_list.append(v)

    if not (c11_list and c12_list and c44_list):
        raise SystemExit("应力数据不足，无法求解")

    emit()
    emit("各方向单独求解（立方体系应当一致，差 >2% 说明计算有问题）：")
    emit("  C11: " + "  ".join("%.2f" % v for v in c11_list) + "  GPa")
    emit("  C12: " + "  ".join("%.2f" % v for v in c12_list) + "  GPa")
    emit("  C44: " + "  ".join("%.2f" % v for v in c44_list) + "  GPa")

    C11 = sum(c11_list) / len(c11_list)
    C12 = sum(c12_list) / len(c12_list)
    C44 = sum(c44_list) / len(c44_list)

    # ★ 符号自检：立方体系的 C11/C44 必须为正。
    #   如果整组反号，多半是应变方向与应力符号对不上（或用了未取负的旧公式）。
    if C11 < 0 or C44 < 0:
        emit()
        emit("⚠️  C11 或 C44 为负（%.2f / %.2f GPa），弹性常数不可能为负。" % (C11, C44))
        emit("    回查：① 两侧的应变是否真的反号（%sp/ 与 %sm/ 的 POSCAR 比一比）；" % (PAIRS[0][0], PAIRS[0][0]))
        emit("    ② OUTCAR 的 'in kB' 是不是**最新一步**（脚本取最后一条）；")
        emit("    ③ 结构是否在弛豫后已经失稳（看弛豫是否正常收敛）。")
        emit("    在查清前不要把下面的模量与 Zener 因子拿去用。")

    B = (C11 + 2 * C12) / 3.0
    GV = (C11 - C12 + 3 * C44) / 5.0
    gr_denom = 4.0 * C44 + 3.0 * (C11 - C12)
    GR = 5.0 * (C11 - C12) * C44 / gr_denom if abs(gr_denom) > 1e-12 else float("nan")
    GH = 0.5 * (GV + GR)
    bh_denom = 3.0 * B + GH
    E = 9.0 * B * GH / bh_denom if math.isfinite(GH) and abs(bh_denom) > 1e-12 else float("nan")
    nu = (3.0 * B - 2.0 * GH) / (2.0 * bh_denom) if math.isfinite(GH) and abs(bh_denom) > 1e-12 else float("nan")

    emit()
    emit("=" * 52)
    emit(" 弹性常数（GPa）")
    emit("=" * 52)
    emit("   C11 = %9.3f" % C11)
    emit("   C12 = %9.3f" % C12)
    emit("   C44 = %9.3f" % C44)
    emit()
    emit(" 弹性模量")
    emit("   B  (体模量, Hill)   = %8.3f GPa" % B)
    emit("   G  (剪切模量)  Voigt=%7.3f  Reuss=%7.3f  Hill=%7.3f GPa" % (GV, GR, GH))
    emit("   E  (杨氏模量)       = %8.3f GPa" % E)
    emit("   ν  (泊松比)         = %8.4f" % nu)
    emit()
    emit(" 机械稳定性判据（立方）")
    ok = True
    for name, val in (("C11 - C12 > 0", C11 - C12), ("C11 + 2C12 > 0", C11 + 2 * C12), ("C44 > 0", C44)):
        flag = val > 0
        ok = ok and flag
        emit("   %-16s %9.3f   %s" % (name, val, "OK" if flag else "失败"))
    emit()
    emit(" 稳定性: " + ("通过" if ok else "不通过，结构可能失稳"))

    # 各向异性
    if math.isfinite(GH) and GH > 0 and abs(C11 - C12) > 1e-12:
        A = 2 * C44 / (C11 - C12)
        emit("   Zener 各向异性因子 A = %.3f （1 为各向同性）" % A)

    os.makedirs(args.outdir, exist_ok=True)
    out = os.path.join(args.outdir, "elastic.txt")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(log) + "\n")
    print("\n结果已存: " + out)


if __name__ == "__main__":
    main()
