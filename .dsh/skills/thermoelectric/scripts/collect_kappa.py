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
import math
import re
import argparse


def read_kappa(path):
    """读 BTE.KappaTensorVsT_* : 每行 T + 9 个张量分量 (xx xy xz yx yy yz zx zy zz)"""
    rows = []
    with open(path, 'r', encoding='utf-8', errors='ignore') as f:
        for ln in f:
            tok = ln.split()
            if len(tok) < 10:
                continue
            try:
                v = [float(x) for x in tok[:10]]
            except ValueError:
                continue
            if not all(math.isfinite(x) for x in v):
                continue
            T = v[0]
            kxx, kyy, kzz = v[1], v[5], v[9]
            rows.append((T, kxx, kyy, kzz, (kxx + kyy + kzz) / 3.0))
    return rows


def pick_T(rows, T):
    """取最接近 T 的一行。返回 (行, 是否精确命中)。

    各档目录的温度范围可能不一致（有的是 300..900 步长 100，
    有的是 290..910），此时「取最接近的一行」会让不同档位比较**不同温度**的 κ，
    却看不出任何异常。所以这里把是否精确命中返回给调用方，由 main() 统一核对。
    """
    if not rows:
        return None, False
    best = min(rows, key=lambda r: abs(r[0] - T))
    exact = abs(best[0] - T) <= 1e-6
    if not exact:
        print('  注意: 没有 %g K, 取最接近的 %g K（相差 %g K）'
              % (T, best[0], abs(best[0] - T)))
    return best, exact


def guess_x(name):
    m = re.search(r'(\d+\.?\d*)', name)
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

    if args.file == 'sg':
        print('=' * 72)
        print('!! 警告: 你选了 --file sg = BTE.KappaTensorVsT_sg')
        print('!! 该文件的单位是 W/(m*K*nm) 且是【迭代前】的纯谐波小晶粒极限量。')
        print('!! 区分 RTA 和 CONV，另核迭代和网格收敛。')
        print('=' * 72)

    if args.xvals is not None and len(args.xvals) != len(args.dirs):
        ap.error('--xvals 数量（%d）与目录数（%d）不一致' % (len(args.xvals), len(args.dirs)))

    fname = {'conv': 'BTE.KappaTensorVsT_CONV',
             'rta': 'BTE.KappaTensorVsT_RTA',
             'sg': 'BTE.KappaTensorVsT_sg'}[args.file]

    data = []
    matched_x = []
    for idx, d in enumerate(args.dirs):
        p = os.path.join(d, fname)
        if not os.path.exists(p):
            print('[skip] %s: 找不到 %s' % (d, fname))
            continue
        rows = read_kappa(p)
        hit, exact = pick_T(rows, args.T)
        if hit is None:
            print('[skip] %s: 文件为空' % d)
            continue
        data.append((d, hit, exact))
        if args.xvals is not None:
            matched_x.append(args.xvals[idx])
        print('%-8s %s K   kappa_avg = %.4f  (xx %.4f  yy %.4f  zz %.4f)'
              % (d, ('%g' % hit[0]), hit[4], hit[1], hit[2], hit[3]))

    if not data:
        sys.exit('没有可用结果')

    # ★ 温度一致性核对：不同档位若取到了不同温度，κ 的比较无效。
    Ts = sorted({hit[0] for _, hit, _ in data})
    if len(Ts) > 1:
        print('')
        print('=' * 72)
        print('!! 各档取到的温度不一致：%s' % '、'.join('%g K' % t for t in Ts))
        print('!! 每一档用的是「最接近 --T %g 的那一行」，温度不同则 κ 不可直接比较。'
              % args.T)
        for d, hit, exact in data:
            if not exact:
                print('!!   %s 取到 %g K（不是 %g K）' % (d, hit[0], args.T))
        print('!! 请把各档的温度范围统一后重跑，或用 --T 选一个所有档都有的温度。')
        print('=' * 72)
    elif not all(exact for _, _, exact in data):
        print('（注意：有档位不是精确命中 %g K，见上面的逐行提示）' % args.T)

    if args.xvals is not None:
        xs = matched_x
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
    with open(out_csv, 'w', encoding='utf-8', newline='') as f:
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
    ax.set_ylabel(r'$\kappa_L$ (W m$^{-1}$ K$^{-1}$) @ %g K' % args.T)
    ax.set_title('Third-order IFC cutoff convergence')
    ax.grid(alpha=0.3, ls='--')
    fig.tight_layout()
    png = args.out + '.png'
    fig.savefig(png)
    plt.close(fig)
    print('写入 %s' % png)


if __name__ == '__main__':
    main()
