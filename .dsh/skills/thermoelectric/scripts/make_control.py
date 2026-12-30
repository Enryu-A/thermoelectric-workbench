#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
从 POSCAR + BORN 生成 ShengBTE 的 CONTROL 文件（非交互，可嵌进循环）。

用法：
    python3 make_control.py > CONTROL
    python3 make_control.py --ngrid 12 12 12 --scell 3 3 3 --scalebroad 0.4 > CONTROL
    python3 make_control.py --poscar CONTCAR --born BORN --T 300 900 100 > CONTROL

读的东西：
    POSCAR  → lattvec、elements、types、positions
    BORN    → epsilon(3x3)、born(3x3 x natom)，第一行的因子忽略（CONTROL 用 lfactor）

不读的东西（用命令行给）：ngrid、scell、温度、scalebroad、norientations
"""
import argparse
import math
import re
import os
import sys


def read_poscar(fn):
    if not os.path.exists(fn):
        sys.exit("找不到 " + fn)
    with open(fn, encoding="utf-8-sig") as f:
        lines = [l.rstrip("\n") for l in f]

    if len(lines) < 8 or len(lines[1].split()) != 1:
        sys.exit("仅支持单一比例因子的 POSCAR")
    scale = float(lines[1].split()[0])
    if scale == 0 or not math.isfinite(scale):
        sys.exit("比例因子必须非零且有限")
    lat = [[float(x) for x in lines[i].split()[:3]] for i in (2, 3, 4)]

    # ★ 负比例下的**坐标缩放系数**：见下面对 Cartesian
    #   坐标的说明。正比例时恒为 1（坐标只受第 2 行的 scale 影响）。
    coord_factor = 1.0

    # ★ 负比例因子：按 VASP 的 POSCAR 规范，第 2 行给负数时
    #   它的**绝对值是目标体积（Å³）**，程序据此整体缩放晶格矢量，使 |det| 等于
    #   该体积。旧实现直接 `lat * scale`，把符号也带进了晶格矢量：实测边长 2、
    #   比例 −27 会得到对角线 −54 Å 的晶格（det = −157464）——lattvec、positions
    #   与派生体积全错，而 CONTROL 本身照常生成、不报错。
    #   这里统一折算成**正数比例**：先按目标体积求出各向同性的缩放系数，再把
    #   scale 归一为 1.0（晶格已含绝对 Å）。这样后面所有 `v * scale` 都自动正确。
    det = (lat[0][0] * (lat[1][1] * lat[2][2] - lat[1][2] * lat[2][1])
               - lat[0][1] * (lat[1][0] * lat[2][2] - lat[1][2] * lat[2][0])
               + lat[0][2] * (lat[1][0] * lat[2][1] - lat[1][1] * lat[2][0]))
    if not math.isfinite(det) or abs(det) < 1e-12:
        sys.exit("晶胞退化或非有限")
    if scale < 0:
        factor = (abs(scale) / abs(det)) ** (1.0 / 3.0)
        lat = [[v * factor for v in row] for row in lat]
        coord_factor = factor
        scale = 1.0

    # VASP5 第 6 行是元素名、第 7 行是原子数；VASP4 没有元素行
    def is_int_line(s):
        try:
            [int(x) for x in s.split()]
            return True
        except ValueError:
            return False

    if is_int_line(lines[5]):
        elements = ["X%d" % (i + 1) for i in range(len(lines[5].split()))]
        counts = [int(x) for x in lines[5].split()]
        mode = lines[6].strip()
        pos_start = 7
    else:
        elements = lines[5].split()
        counts = [int(x) for x in lines[6].split()]
        mode = lines[7].strip()
        pos_start = 8

    selective = mode.lower().startswith("s")
    if selective:
        mode = lines[pos_start].strip()
        pos_start += 1
    if not mode.lower().startswith(("d", "c", "k")):
        sys.exit("无法识别 Direct 或 Cartesian 坐标")
    if (not counts or min(counts) < 1 or len(counts) != len(elements)
            or not all(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", e) for e in elements)):
        sys.exit("物种与原子数不符")
    natoms = sum(counts)
    positions = []
    for i in range(natoms):
        p = lines[pos_start + i].split()
        if selective and [x.upper() for x in p[3:6]] != ["T", "T", "T"]:
            sys.exit("含选择性约束或标志不全，不能默认为自由原胞")
        row = [float(x) for x in p[:3]]
        if len(row) != 3 or not all(map(math.isfinite, row)):
            sys.exit("原子坐标须为三个有限数")
        positions.append(row)

    if mode.lower().startswith("c") or mode.lower().startswith("k"):
        # ★ Cartesian → 分数坐标。CONTROL 的 positions 只接受
        #   **分数坐标**，而 VASP 的 Cartesian 坐标要乘上第 2 行给出的缩放：
        #     · 正比例 scale：坐标乘 scale，晶格**未**含 scale，
        #       pos_frac = pos*scale @ inv(lat*scale)；
        #     · 负比例：晶格已在上面的折算里吸收了 coord_factor（= 由目标体积定出
        #       的等效长度系数）、scale 已归 1，所以坐标要乘的正是 coord_factor，
        #       pos_frac = pos*coord_factor @ inv(lat)。
        #   第三轮复查指出旧实现把折算系数只给了晶格、漏了坐标：边长 2、目标体积
        #   27、x = 0.5 时应得 0.25，旧实现得 1/6，整个结构的原子位置都偏了。
        #   两种情形统一写成 pos*(scale*coord_factor) @ inv(lat*scale)：
        #   正比例下 coord_factor=1、晶格不含 factor；负比例下 scale=1、晶格含
        #   factor —— 两条路径都自洽。
        import numpy as np
        A = np.array(lat) * scale
        positions = (np.array(positions) * scale * coord_factor
                     @ np.linalg.inv(A)).tolist()

    return scale, lat, elements, counts, positions, natoms


def read_born(fn, natoms):
    if not os.path.exists(fn):
        sys.exit("找不到 %s —— ShengBTE 需要介电张量和 Born 电荷" % fn)
    with open(fn, encoding="utf-8-sig") as f:
        lines = [line.partition("#")[0].strip() for line in f]
    lines = [line for line in lines if line]
    if lines and len(lines[0].split()) == 1:
        factor = lines.pop(0)
        if factor.lower() != "default" and not math.isfinite(float(factor)):
            sys.exit("BORN 因子异常")
    vals = [float(x.replace("d", "e").replace("D", "E")) for line in lines for x in line.split()]
    if len(vals) != 9*(1+natoms) or not all(map(math.isfinite, vals)):
        sys.exit("BORN 需要一个介电张量和全部原子的有效电荷张量，核对原子数、顺序和数值")

    eps = [vals[0:3], vals[3:6], vals[6:9]]
    z = []
    k = 9
    for i in range(natoms):
        z.append([vals[k:k + 3], vals[k + 3:k + 6], vals[k + 6:k + 9]])
        k += 9
    return eps, z


def fmt3(v):
    return "%14.8f %14.8f %14.8f" % tuple(v)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--poscar", default="POSCAR")
    ap.add_argument("--born", default="BORN")
    ap.add_argument("--ngrid", type=int, nargs=3, default=[12, 12, 12])
    ap.add_argument("--scell", type=int, nargs=3, default=[3, 3, 3])
    ap.add_argument("--T", type=float, nargs=3, default=[300, 300, 100],
                    metavar=("TMIN", "TMAX", "TSTEP"))
    ap.add_argument("--scalebroad", type=float, default=0.4)
    ap.add_argument("--norientations", type=int, default=0,
                    help="体相填 0，方向数 1–3 依次取 x、y、z")
    ap.add_argument("--lfactor", type=float, default=0.10,
                    help="lattvec 用 Å 时填 0.1（Å→nm）")
    ap.add_argument("--no-iter", action="store_true",
                    help="纯 RTA（convergence=.FALSE.），默认是迭代解 BTE")
    args = ap.parse_args()

    if (min(args.ngrid + args.scell) < 1 or args.norientations not in (0, 1, 2, 3)
            or not all(math.isfinite(x) and x > 0 for x in [*args.T, args.scalebroad, args.lfactor])
            or args.T[0] > args.T[1]):
        ap.error("核对正网格、超胞、温区、缩放和方向数（0 至 3）")
    if args.lfactor != 0.1:
        ap.error("此工具从 POSCAR 输出 Å，lfactor 必须为 0.1")
    scale, lat, elements, counts, positions, natoms = read_poscar(args.poscar)
    eps, z = read_born(args.born, natoms)

    # lattvec 乘上 POSCAR 的缩放因子；lfactor 负责 Å→nm
    latt = [[v * scale for v in row] for row in lat]

    types = []
    for i, c in enumerate(counts, 1):
        types.extend([i] * c)

    out = []
    w = out.append
    w("&allocations")
    w("    nelements=%d" % len(elements))
    w("    natoms=%d" % natoms)
    w("    ngrid(:)=%d %d %d" % tuple(args.ngrid))
    w("    norientations=%d" % args.norientations)
    w("&end")
    w("")
    w("&crystal")
    w("    lfactor=%g" % args.lfactor)
    for i in range(3):
        w("    lattvec(:,%d)= %s" % (i + 1, fmt3(latt[i])))
    w("    elements=" + " ".join('"%s"' % e for e in elements))
    w("    types=" + " ".join(str(t) for t in types))
    for i in range(natoms):
        w("    positions(:,%d)= %s" % (i + 1, fmt3(positions[i])))
    for i in range(3):
        w("    epsilon(:,%d)= %s" % (i + 1, fmt3(eps[i])))
    for i in range(natoms):
        for r in range(3):
            w("    born(:,%d,%d)= %s" % (r + 1, i + 1, fmt3(z[i][r])))
    w("    scell(:)=%d %d %d" % tuple(args.scell))
    basis_dirs = ("1 0 0", "0 1 0", "0 0 1")
    for idx in range(args.norientations):
        w("    orientations(:,%d)=%s" % (idx + 1, basis_dirs[idx]))
    w("&end")
    w("")
    w("&parameters")
    w("    T_min=%g" % args.T[0])
    w("    T_max=%g" % args.T[1])
    w("    T_step=%g" % args.T[2])
    w("    scalebroad=%g" % args.scalebroad)
    w("&end")
    w("")
    w("&flags")
    w("    convergence=.%s." % ("FALSE" if args.no_iter else "TRUE"))
    w("&end")

    print("\n".join(out))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, IndexError, OSError) as exc:
        sys.exit(f"生成 CONTROL 失败 · {exc}")
