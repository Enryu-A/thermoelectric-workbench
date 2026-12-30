"""ShengBTE 扫描汇总、全温区准入及本地只读自检。仅用标准库。"""
import argparse
from collections import Counter
from datetime import datetime
from fractions import Fraction
import math
import os
from pathlib import Path
import re
import sys

NUMBER = re.compile(r"[+-]?([0-9]+(\.[0-9]*)?|\.[0-9]+)([eE][+-]?[0-9]+)?")


def summarize(conv_file, plan, tmin, maxiter_used):
    if not math.isfinite(tmin) or tmin <= 0 or maxiter_used <= 0:
        raise ValueError("提取温度及 maxiter 必须为有效正值")
    rows = []
    skipped = []
    sums = {}
    for line in Path(conv_file).read_text(encoding="utf-8").splitlines():
        p = line.split()
        if (len(p) != 6 or not re.fullmatch("[0-9]+", p[0])
                or not all(NUMBER.fullmatch(x) for x in p[1:5])):          # FAIL / MPI_FAIL(...) 行只有 2 列
            if p:
                skipped.append((p[0], p[1] if len(p) > 1 else "?"))
            continue
        try:
            ng = int(p[0])
            T = float(p[1])
            kx, ky, kz = float(p[2]), float(p[3]), float(p[4])
        except ValueError:
            skipped.append((p[0], p[1] if len(p) > 1 else "?"))
            continue
        it = p[5] if len(p) > 5 else "-"
        rows.append((ng, T, kx, ky, kz, it))
        if all(math.isfinite(k) and k > 0 for k in (kx, ky, kz)):
            # Use the original decimal tokens. Division by three cancels in ratios.
            sums[ng] = sum(Fraction(x) for x in p[2:5])

    rows.sort(key=lambda r: r[0])

    # 按配置核对，不从相邻档位差推断步长。失败行和完全漏写的行都不能参与推荐。
    tokens = plan.split()
    planned = [int(x) for x in tokens if x.isdecimal()]
    counts = Counter(r[0] for r in rows)
    incomplete = []
    if not planned or min(planned) <= 0 or len(set(planned)) != len(tokens):
        incomplete.append("扫描计划为空、含非正值或重复档位")
    for reason, values in (
            ("缺少有效数据", set(planned) - set(counts)),
            ("计划外档位", set(counts) - set(planned)),
            ("重复数据", {ng for ng, count in counts.items() if count > 1})):
        if values:
            incomplete.append("%s：%s" % (reason, "、".join(map(str, sorted(values)))))
    if skipped:
        incomplete.append("存在失败或无法解析的档位")
    for ng, T, kx, ky, kz, it in rows:
        if (T != tmin or not all(math.isfinite(k) and k > 0 for k in (kx, ky, kz, kx+ky+kz))
                or not it.isdecimal()):
            incomplete.append("ngrid = %d 的温度、热导或迭代步数异常" % ng)

    title = ""
    try:
        title = Path(conv_file).resolve().parent.parent.joinpath("POSCAR").read_text(encoding="utf-8", errors="replace").partition("\n")[0].strip()
    except FileNotFoundError:
        pass

    out = []
    w = out.append
    w("# ngrid 收敛性测试汇总")
    w("")
    w("- 体系：%s" % title)
    w("- 生成时间：%s" % datetime.now().strftime("%F %T"))
    w("- 提取温度：%g K" % tmin)
    w("")
    w("| ngrid | T(K) | κxx | κyy | κzz | κ_avg | 迭代步数 |")
    w("|---|---|---|---|---|---|---|")
    for ng, T, kx, ky, kz, it in rows:
        avg = (kx + ky + kz) / 3.0
        flag = ""
        try:
            if maxiter_used and int(it) >= maxiter_used:
                flag = " †"      # 顶到 maxiter：未收敛
        except ValueError:
            pass
        w("| %d | %g | %.4f | %.4f | %.4f | %.4f | %s%s |"
          % (ng, T, kx, ky, kz, avg, it, flag))
    w("")
    if skipped:
        w("以下档位没有可用数据（**不进收敛判断**）：%s"
          % "、".join("%s(%s)" % (a, b) for a, b in skipped))
        w("")

    # 收敛判断：原来「第一个相邻变化 <2% 的 ngrid 就直接推荐」，
    # 单档巧合或后续反弹都会被当成收敛。现在：
    #   ① 把迭代步数顶到 maxiter 的档位（未收敛）**整体排除出 κ 比较**；
    #   ② 要求**连续两档**变化都 <2% 才算走平，并报出其后各档的偏离。
    def _iter_of(r):
        try:
            return int(r[5])
        except (ValueError, IndexError):
            return None


    def _hit_maxiter(r):
        it = _iter_of(r)
        return bool(maxiter_used) and it is not None and it >= maxiter_used


    conv = [r for r in rows if not _hit_maxiter(r)]
    unc = [r for r in rows if _hit_maxiter(r)]
    rows_all = rows
    rows = conv
    if unc and rows:
        incomplete.append("存在未收敛档位")
        w("以下档位的迭代步数**顶到 maxiter=%d（未收敛）**，已排除出 κ 比较：%s"
          % (maxiter_used, "、".join(str(r[0]) for r in unc)))
        w("")

    # ★ 若每一档都没收敛，比较网格没有意义。
    if rows_all and not rows:
        w("**收敛结论**：所测各档的迭代步数**全部顶到 maxiter=%d**，即都没收敛，"
          "**不能据此定 ngrid**。先把 CONTROL 的 `maxiter` 调大（参阅对应版本的 ShengBTE 文档）"
          "后重跑，再做网格比较。" % maxiter_used)
        w("")
        w("注：κ_avg 为 κxx、κyy、κzz 的算术平均；立方体系三者应接近，差异大说明网格或力常数有问题。")
        print("\n".join(out))
        raise SystemExit(1)

    recommended = None
    if incomplete:
        w("**收敛结论**：扫描**不完整，本页不推荐任何 ngrid**。%s。"
          % "；".join(incomplete))
        w("")
        w("  缺档意味着相邻数据点之间可能跨了多档网格、或末尾没有确认档，"
          "κ_avg 的相邻变化不再是相邻网格步的变化，据此定 ngrid 不可靠。"
          "请补齐缺档后重跑（失败档看各自的 `log.dat`；mpirun 段错误/内存不足时"
          "可减小 MPI_NP、或降低 ngrid 上限后重试 —— 本站规定单节点，**不要改用多节点**），"
          "再按本页判据判断。")
    elif len(rows) >= 3:
        totals = [sums[r[0]] for r in rows]
        devs = [None]
        for i in range(1, len(rows)):
            prev, cur = totals[i-1], totals[i]
            devs.append((cur - prev) / prev)

        conv_at = None
        for i in range(1, len(rows) - 1):
            d1, d2 = devs[i], devs[i+1]
            if abs(d1) * 50 < 1 and abs(d2) * 50 < 1:
                conv_at = rows[i][0]
                break

        if conv_at is not None:
            idx = [i for i, r in enumerate(rows) if r[0] == conv_at][0]
            # 走平之后的后续档位偏离（相对该档）
            tail = [abs(value - totals[idx]) * 100 / totals[idx]
                    for value in totals[idx+1:]]
            # ★ 后续档位是否**反弹**：只看"连续两档 <2%"会把
            #   100→101→102→130 这种后面又跳开的序列判成收敛于 11，还照样写
            #   "推荐采用 ngrid = 11"。实测该序列的最大后续偏离 28.71%，明显不是
            #   走平。这里把判据做完整：只要后续**任一档**偏离超过 2%，就**撤销推荐**。
            worst_tail = max(tail) if tail else 0.0
            tail_str = "、".join("%d→%.2f%%" % (rows[i][0], t)
                                 for i, t in zip(range(idx + 1, len(rows)), tail))
            if tail and worst_tail > 2:
                w("**收敛结论**：ngrid = %d 起虽有两档相邻变化 <2%%（%s），但**后续档位"
                  "又偏离到 %.2f%%**（%s）——这说明 2%% 的走平只是局部巧合，"
                  "**不构成收敛，本页不推荐任何 ngrid**。"
                  % (conv_at,
                     "、".join("%+.2f%%" % (devs[i] * 100.0)
                               for i in (idx, idx + 1) if devs[i] is not None),
                     worst_tail, tail_str))
                w("")
                w("  请把 ngrid 上限调大重测（至少覆盖到 κ_avg 不再单调变化之后的 2–3 档），"
                  "或改用更密的网格；在此之前不要用本批数据定 ngrid。")
            else:
                recommended = conv_at
                w("**收敛结论**：ngrid = %d 起**连续两档** κ_avg 变化均 <2%%（%s），"
                  "且后续各档偏离均 ≤2%%，推荐采用 ngrid = %d。"
                  % (conv_at,
                     "、".join("%+.2f%%" % (devs[i] * 100.0)
                               for i in (idx, idx + 1) if devs[i] is not None),
                     conv_at))
                if tail:
                    w("")
                    w("  后续档位相对 ngrid = %d 的偏离：%s（最大 %.2f%%）。"
                      % (conv_at, tail_str, worst_tail))
        else:
            worst, idx = max((abs(devs[i]), i) for i in range(1, len(rows)))
            w("**收敛结论**：未找到连续两次相邻变化均 <2%% 的平台。最大相邻变化 %.2f%% "
              "出现在 ngrid %d→%d。本页不推荐任何 ngrid。"
              % (worst * 100, rows[idx-1][0], rows[idx][0]))
    elif len(rows) == 2:
        w("**收敛结论**：只有两档数据，无法判断是否走平，请多测几档。")
    else:
        w("**收敛结论**：数据不足，无法判断。")
    w("")
    w("注：κ_avg 为 κxx、κyy、κzz 的算术平均；立方体系三者应接近，差异大说明网格或力常数有问题。")
    if unc:
        w("注：迭代步数标 † 的档位顶到了 maxiter=%d，说明该档**未收敛**，"
          "其 κ 不能用于比较网格，需调大 maxiter（CONTROL 的 &parameters 段）后重跑。" % maxiter_used)
    print("\n".join(out))
    if incomplete:
        raise SystemExit(1)
    return recommended


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", default=os.environ.get("CONV") or "CONV.dat")
    parser.add_argument("--plan", default=os.environ.get("NGRID_LIST", ""))
    parser.add_argument("--tmin", type=float, default=os.environ.get("TMIN", ""))
    parser.add_argument("--maxiter", type=int, default=os.environ.get("MAXITER", ""))
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--summary", action="store_true", help="允许完整但未收敛的扫描存档")
    action.add_argument("--select", type=int, help="独立自检或全温区启动前要求与推荐值一致")
    args = parser.parse_args()
    grid = summarize(args.file, args.plan, args.tmin, args.maxiter)
    if not args.summary and (grid is None or grid != args.select):
        sys.exit("未确认所选网格，禁止启动全温区计算。请核对扫描计划、完整数据与推荐值。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, OverflowError) as exc:
        sys.exit("无法判定收敛：" + str(exc))
