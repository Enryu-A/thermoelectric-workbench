#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
汇总多档截断的 ShengBTE 结果, 输出 kappa 表并画 kappa_L vs N 收敛图。

用法:
  python collect_kappa.py N4 N5 N6 N7 --T 300 --file conv
  python collect_kappa.py N4 N5 N6 N7 --T 300 --file rta --xvals 4 5 6 7

--file 可选 conv (BTE.KappaTensorVsT_CONV, 默认, 论文口径) / rta (..._RTA) / sg (..._sg, 单位 W/(m*K*nm), 仅诊断用)
输出: kappa_summary.csv + kappa_vs_N.png (有 matplotlib 时)
"""

import os
import sys
import csv
import re
import math
import argparse


def read_kappa(path):
    """读 BTE.KappaTensorVsT_* : 每行 T + 9 个张量分量 (xx xy xz yx yy yz zx zy zz)"""
    rows, seen = [], set()
    iterative = os.path.basename(path).lower().endswith("_conv")
    with open(path, encoding="utf-8-sig") as f:
        for line_no, line in enumerate(f, 1):
            fields = line.partition("#")[0].split()
            if not fields:
                continue
            try:
                values = [float(x.replace("D", "E").replace("d", "e")) for x in fields]
            except ValueError:
                raise ValueError(f"{path} 第 {line_no} 行不是数值表") from None
            if len(values) not in (10, 11) or not all(map(math.isfinite, values)):
                raise ValueError(f"{path} 第 {line_no} 行须为温度、九个张量分量和可选步数")
            if iterative and (len(values) != 11 or values[-1] < 1 or not values[-1].is_integer()):
                raise ValueError("CONV 缺有效迭代步数")
            T = values[0]
            if T <= 0 or T in seen:
                raise ValueError("无效温度或重复温度")
            seen.add(T)
            xx, yy, zz = values[1], values[5], values[9]
            rows.append((T, xx, yy, zz, (xx+yy+zz)/3.0))
    return rows


def pick_T(rows, T):
    """禁止以邻近温度代替请求值。"""
    hit = next((row for row in rows if row[0] == T), None)
    return hit, hit is not None


def guess_x(name):
    m = re.search(r'(\d+\.?\d*)', os.path.basename(os.path.normpath(name)))
    return float(m.group(1)) if m else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('dirs', nargs='+', help='各档目录, 如 N4 N5 N6 N7')
    ap.add_argument('--T', type=float, default=300.0)
    ap.add_argument('--file', choices=['conv', 'rta', 'sg'], default='conv',
                    help='conv=迭代解 BTE.KappaTensorVsT_CONV（默认，论文口径）; '
                         'rta=RTA; sg=未迭代小晶粒极限，单位 W/(m*K*nm)，只用于诊断')
    ap.add_argument('--xvals', nargs='*', type=float, default=None,
                    help='横轴数值 (如最大近邻距离 Å); 缺省从目录名提取数字')
    ap.add_argument('--xlabel', default='N (neighbor shell)')
    ap.add_argument('--out', default='kappa_summary')
    args = ap.parse_args()

    if not math.isfinite(args.T) or args.T <= 0:
        ap.error("温度须为有限正数")
    if args.xvals is not None and (len(args.xvals) != len(args.dirs) or not all(map(math.isfinite, args.xvals))):
        ap.error("横轴须与目录一一对应且全部有限")
    if any(os.path.lexists(args.out + ext) for ext in (".csv", ".png")):
        ap.error("目标已存在，请改用新 --out")
    if args.file == 'sg':
        print('=' * 72)
        print('!! 警告: 你选了 --file sg = BTE.KappaTensorVsT_sg')
        print('!! 该文件的单位是 W/(m*K*nm) 且是【迭代前】的纯谐波小晶粒极限量。')
        print('!! 区分 RTA 和 CONV，另核迭代和网格收敛。')
        print('=' * 72)

    fname = {'conv': 'BTE.KappaTensorVsT_CONV',
             'rta': 'BTE.KappaTensorVsT_RTA',
             'sg': 'BTE.KappaTensorVsT_sg'}[args.file]

    data = []
    for d in args.dirs:
        p = os.path.join(d, fname)
        try:
            rows = read_kappa(p)
        except (ValueError, OSError) as exc:
            ap.error(str(exc))
        hit, exact = pick_T(rows, args.T)
        if not exact:
            ap.error(f"{d} 缺少 {args.T:g} K，停止跨温度比较")
        data.append((d, hit, exact))
        print('%-8s %s K   kappa_avg = %.4f  (xx %.4f  yy %.4f  zz %.4f)'
              % (d, ('%g' % hit[0]), hit[4], hit[1], hit[2], hit[3]))

    if args.xvals:
        xs = list(args.xvals)
    else:
        xs = [guess_x(d[0]) for d in data]
        if any(x is None for x in xs):
            xs = list(range(1, len(data) + 1))

    # 以最后一档为参考, 算相对偏差
    ref = data[-1][1][4]
    print('\n%-10s %10s %10s %10s' % ('dir', 'kappa_avg', 'vs ref', 'x'))
    for (d, hit, _), x in zip(data, xs):
        dev = (hit[4] - ref) / ref * 100.0 if ref else float('nan')
        print('%-10s %10.4f %9.2f%% %10.3f' % (d, hit[4], dev, x))

    out_csv = args.out + '.csv'
    with open(out_csv, 'x', encoding='utf-8', newline='') as f:
        w = csv.writer(f)
        w.writerow(['dir', 'T', 'kappa_avg', 'kappa_xx', 'kappa_yy',
                    'kappa_zz', 'x', 'dev_vs_last_percent'])
        for (d, hit, _), x in zip(data, xs):
            dev = (hit[4] - ref) / ref * 100.0 if ref else ''
            w.writerow([d, hit[0], hit[4], hit[1], hit[2], hit[3], x, dev])
    print('\n写入 %s' % out_csv)

    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
    except ImportError:
        print('没有 matplotlib, 跳过画图')
        return

    fig, ax = plt.subplots(figsize=(5.2, 4.0), dpi=150)
    ys = [h[4] for _, h, _ in data]
    ax.plot(xs, ys, 'o-', color='#c0392b', ms=6, lw=1.6,
            markerfacecolor='white', markeredgewidth=1.6)
    for x, y in zip(xs, ys):
        ax.annotate('%.2f' % y, (x, y), textcoords='offset points',
                    xytext=(0, 8), ha='center', fontsize=8)
    ax.axhline(ref * 1.02, ls=':', lw=1, color='gray')
    ax.axhline(ref * 0.98, ls=':', lw=1, color='gray')
    ax.set_xlabel(args.xlabel)
    unit = 'W/(m K nm)' if args.file == 'sg' else 'W/(m K)'
    ax.set_ylabel(f'{args.file.upper()} ({unit}) @ {args.T:g} K')
    ax.set_title('Third-order IFC cutoff convergence')
    ax.grid(alpha=0.3, ls='--')
    fig.tight_layout()
    png = args.out + '.png'
    with open(png, 'xb') as stream:
        fig.savefig(stream, format='png')
    print('写入 %s' % png)


if __name__ == '__main__':
    main()
