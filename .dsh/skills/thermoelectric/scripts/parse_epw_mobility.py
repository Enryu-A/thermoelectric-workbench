#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""核对 EPW 迁移率。仅以同一轮、同一通道的完整末块及收敛声明为依据。
主值和张量分量需区分，历史块只用于诊断。推算 τ 需要质量和模型假设。
输出可能含本地路径，请在授权的本地目录保留。
"""

import argparse
from decimal import Decimal
import os
import re
import sys

import numpy as np

# ----------------------------------------------------------------- 常量（有出处）
M0 = 9.1093837015e-31          # kg，CODATA 2018
QE = 1.602176634e-19           # C
RY2EV = 13.605693122994        # eV
TAU_FS_PER_MU = M0 / QE * 1e-4 * 1e15   # = 0.5685630 ：μ[cm²/Vs] 与 m*/m₀ → τ[fs]

# 自检区间（只报警不阻断）
TAU_MIN_FS, TAU_MAX_FS = 0.1, 3.0e3
MU_MIN, MU_MAX = 1.0e-3, 1.0e6          # cm²/(V·s)，比 DP 的 0.1–1e4 放宽（EPW 含金属极限）

# 块数超过这个值，屏幕默认只显示每通道最后一块（CSV 始终写全部）
AUTO_LAST_ONLY_ABOVE = 8

# 数字（含 Fortran 可能出现的 D 指数）：统一在 _num() 里把 D/d 换成 E
_NUM = r"[-+]?[0-9]*\.?[0-9]+(?:[EeDd][-+]?[0-9]+)?"

# --- 表头：格式 A（transport_coeffs，源码 transport.f90:767-770 / 1099-1101）逐字
RE_HDR_EIG = re.compile(
    r"Temp \[K\]\s+Fermi \[eV\]\s+(Hole|Electron|Elec) density \[cm\^-(\d)\]\s+"
    r"(Hole|Electron|Elec) mobility \[cm\^2/Vs\]")
# --- 表头：格式 B（prtmob，源码 printing.f90:945-949）逐字。
#     ★ 与格式 A 不同，这里的表头是【两行】：第 1 行只有标题，
#       单位 [cm^-3] / [h per cell] 在第 2 行。所以这里只匹配第 1 行，
#       dim 由紧随其后的单位行单独取（见 _dim_from_unit_line）。
RE_HDR_TEN = re.compile(
    r"Temp\s+Fermi\s+(Hole|Electron|Elec) density\s+"
    r"Population SR\s+(Hole|Electron|Elec) mobility")
# 单位行里的维数：[cm^-3] 或 [cm^-2]（system_2d）
RE_UNIT_DIM = re.compile(r"\[cm\^-(\d)\]")
# --- 表头：金属（assume_metal，printing.f90:952-953）；本脚本不解析，只用于给回查提示
RE_HDR_METAL = re.compile(r"Temp\s+Fermi\s+DOS\s+Population SR\s+Conductivity")

# ---------------------------------------------------------------- 求解状态标记
# ★ 取样块（block_idx）与求解状态是**两件事**，必须分开记录。
#   块数多只说明「打了多少张表」，不说明「判据达没达到」——旧实现把末块直接
#   当成"最终 IBTE"，未收敛也照导，等于把未收敛的数当结果给出去。
#
# 标记一：迭代到 mob_maxiter 上限仍未达判据（源码 transport_iter.f90:295-299，
#   判据是 DO WHILE(MAXVAL(error) > eps6)，eps6 = 1.0E-6，constants_epw.f90:70）。
#   未收敛提示示例 `The iteration reached the maximum but did not converge.`
RE_NOT_CONVERGED = re.compile(
    r"^\s*The iteration reached the maximum but did not converge\b", re.M | re.I)
# 标记二：满足判据、EPW 自己宣布收敛（源码按 int_mob / ncarrier 分支分别打印
#   "IBTE is converged with value for hole/electron mobility of <X>"）。
RE_CONVERGED = re.compile(
    r"^\s*IBTE is converged with value for\s+(hole|electron|elec)\s+mobility of\s+"
    r"(%s)(?=\s|$)" % _NUM, re.I)
RE_RUN = re.compile(r"^\s*Program\s+EPW\b", re.I)
RE_END = re.compile(r"^\s*Total program execution\b", re.I)
RE_SOLVE = re.compile(
    r"^\s*(?:Start solving (?:iterative Boltzmann Transport Equation|IBTE)"
    r"|(?:Starting|Restarting|Restart)\s+IBTE|IBTE\s+restart|Scattering rate for IBTE)\b", re.I)
RE_TABLE_START = re.compile(r"^\s*Temp\s+(?:\[K\]\s+)?Fermi\b", re.I)
RE_ITER = re.compile(r"^\s*Iteration number\s*:\s*(\d*)", re.I)
RE_TEMP = re.compile(r"^\s*Temperature\s+(%s)\s+K\s*$" % _NUM, re.I)

# 状态取值
ST_CONVERGED = "converged"          # EPW 明确宣布满足判据
ST_PLATEAU = "not_converged"        # 打到 mob_maxiter 上限仍未达判据
ST_UNKNOWN = "unknown"              # 文本里没有求解状态信息，**不能**假定收敛

# --- 行：格式 A
RE_X = re.compile(r"^\s*(%s)\s+(%s)\s+(%s)\s+(%s)\s+x-axis" % ((_NUM,) * 4))
RE_YZ = re.compile(r"^\s*(%s)\s+(y|z)-axis" % _NUM)
RE_AVG = re.compile(r"^\s*(%s)\s+avg" % _NUM)
# --- 行：格式 B（首行 7 个数 = T, Ef, n, pop, m11, m12, m13；后两行各 3 个数）
RE_TEN_ROW = re.compile(r"^\s*%s\s*$" % r"\s+".join(["(%s)" % _NUM] * 7))
RE_TEN_CONT = re.compile(r"^\s*%s\s*$" % r"\s+".join(["(%s)" % _NUM] * 3))


def _num(s):
    """把 Fortran 可能写出的 D 指数（1.0D+00）归一成 Python 能读的 E 指数。"""
    return float(s.replace("D", "E").replace("d", "e"))


def kind_of(tag):
    """把源码里的 Hole / Electron / Elec 归一成 hole / electron。"""
    return "hole" if tag.lower().startswith("hole") else "electron"


def _parse_eig_block(lines, j, n, warns):
    """格式 A：表头后按「T 行 + y/z/avg」逐点读。返回 (recs, next_j)。"""
    recs = []
    while j < n:
        mx = RE_X.match(lines[j])
        if not mx:
            # 允许块内空行；遇到非空且非 y/z/avg 就认为块结束
            if lines[j].strip() == "":
                j += 1
                continue
            break
        T, ef, dens, mxx = (_num(mx.group(1)), _num(mx.group(2)),
                            _num(mx.group(3)), _num(mx.group(4)))
        myy = mzz = np.nan
        mavg = np.nan
        k = j + 1
        while k < n:
            mz = RE_YZ.match(lines[k])
            if mz:
                v = _num(mz.group(1))
                if mz.group(2) == "y":
                    myy = v
                else:
                    mzz = v
                k += 1
                continue
            ma = RE_AVG.match(lines[k])
            if ma:
                mavg = _num(ma.group(1))
                k += 1
            break
        if np.isnan(myy) or np.isnan(mzz):
            warns.append("第 %d 行附近的温度点（T=%s K）只有 x-axis 行，"
                         "缺 y/z —— 文件可能被截断或作业中途被杀" % (j + 1, temperature_text(T)))
        recs.append(dict(T=T, ef=ef, n=dens, n_text=mx.group(3), pop=np.nan,
                         mxx=mxx, myy=myy, mzz=mzz, mavg=mavg,
                         mat=None, line=j + 1))
        j = k

    return recs, j


def _parse_tensor_block(lines, j, n, warns):
    """格式 B（prtmob）：表头后每点 3 行，组成未对角化的 3×3 张量。

    第 1 行 = T, Ef, n, Population SR, m(1,1), m(1,2), m(1,3)
    第 2 行 = m(2,1), m(2,2), m(2,3)
    第 3 行 = m(3,1), m(3,2), m(3,3)
    返回 (recs, next_j)。
    """
    recs = []
    while j < n:
        m1 = RE_TEN_ROW.match(lines[j])
        if not m1:
            if lines[j].strip() == "":
                j += 1
                continue
            break
        g = [_num(x) for x in m1.groups()]
        T, ef, dens, pop = g[0], g[1], g[2], g[3]
        row1 = g[4:7]

        m2 = RE_TEN_CONT.match(lines[j + 1]) if j + 1 < n else None
        m3 = RE_TEN_CONT.match(lines[j + 2]) if j + 2 < n else None
        if not (m2 and m3):
            warns.append("第 %d 行附近的温度点（T=%s K）张量只读到第 1 行，"
                         "缺第 2/3 行 —— 文件可能被截断或作业中途被杀" % (j + 1, temperature_text(T)))
            break
        mat = [row1, [_num(x) for x in m2.groups()], [_num(x) for x in m3.groups()]]

        diag = [mat[0][0], mat[1][1], mat[2][2]]
        recs.append(dict(T=T, ef=ef, n=dens, n_text=m1.group(3), pop=pop,
                         mxx=diag[0], myy=diag[1], mzz=diag[2],
                         mavg=float(np.mean(diag)),   # EPW 不打印 avg，这里自算 trace/3
                         mat=mat, line=j + 1))
        j += 3

    return recs, j


def assess_solves(text, blocks, expected_temps=None):
    """按原始行号绑定末轮判据。空启动、空迭代和截断表头也使旧块失效。"""
    by_line = {b["hdr_line"]: b for b in blocks}
    run = solve = 1
    iteration = None
    started = ended = False
    listed_temps = set()
    grids = {}
    latest = {}
    verdicts = {}
    failed = None

    for line_no, line in enumerate(text.splitlines(), 1):
        new_run = RE_RUN.match(line)
        new_solve = RE_SOLVE.match(line)
        step = RE_ITER.match(line)
        header = RE_HDR_TEN.search(line) or RE_HDR_EIG.search(line)
        table = header or RE_TABLE_START.match(line)
        temp = RE_TEMP.match(line)
        if RE_END.match(line):
            ended = True
            continue
        # 无第二个启动横幅的拼接日志也可能出现新的表或迭代。
        if new_run or (ended and (new_solve or step or table or temp)):
            if started or ended:
                run += 1
            solve = 1
            ended = False
            listed_temps.clear()
            new_solve = True
            started = False
        if ended:
            continue

        if temp:
            listed_temps.add(_num(temp.group(1)))
        step_no = int(step.group(1)) if step and step.group(1) else None
        reset_step = step_no is not None and iteration is not None and step_no <= iteration
        # 有结论后再见表头或迭代，不能把结论传给后面的数据。
        if new_solve or reset_step or ((verdicts or failed) and (table or step or temp)):
            if started and (latest or iteration is not None or verdicts or failed):
                solve += 1
            grids.clear()
            iteration = failed = None
            verdicts.clear()
            latest.clear()
        if new_run or new_solve or table or step or temp:
            started = True
        if step:
            iteration = step_no
            latest.clear()
        if table:
            if not header:
                latest.clear()
                continue
            kind = kind_of(header.group(1))
            block = by_line.get(line_no)
            latest[kind] = block
            if block:
                block.update(run=run, solve=solve, iteration=iteration)
                grids.setdefault(kind, set()).update(r["T"] for r in block["temps"])
            continue
        if RE_NOT_CONVERGED.match(line):
            failed = line_no
        match = RE_CONVERGED.match(line)
        if match and np.isfinite(_num(match.group(2))):
            verdicts[kind_of(match.group(1))] = line_no

    def assess(kind):
        b = latest.get(kind)
        where = "运行 %d，求解 %d，%s" % (run, solve, kind)
        # EPW 5.4.1 在触顶后还会打印 N+1 的迭代号，但没有新表。
        # 失败声明覆盖本求解段，成功声明则必须匹配当前迭代的完整表。
        if failed and kind in grids:
            return ST_PLATEAU, "%s，第 %d 行 did not converge" % (where, failed)
        if not b or b["fmt"] != "tensor" or not b["complete"]:
            return ST_UNKNOWN, where + "，缺少完整的本轮 IBTE 末块"
        where += "，block %d" % b["idx"]
        if kind not in verdicts:
            return ST_UNKNOWN, where + "，缺少本轮同通道收敛声明"
        temps = [r["T"] for r in b["temps"]]
        target = grids[kind] | listed_temps | set(expected_temps or ())
        if (temps != sorted(target) or not all(np.isfinite(t) and t > 0 for t in temps)
                or not all(np.isfinite(r["mat"]).all() for r in b["temps"])):
            return ST_UNKNOWN, where + "，温度序列缺失、重复、乱序或张量无效"
        return ST_CONVERGED, "%s，第 %d 行 IBTE is converged" % (where, verdicts[kind])

    channels = {k: assess(k) for k in sorted({b["kind"] for b in blocks})}
    last_by_kind = {b["kind"]: b for b in blocks}
    for b in blocks:
        b["status"] = channels[b["kind"]][0] if last_by_kind[b["kind"]] is b else ST_UNKNOWN
    # 总览只汇总本轮，逐通道导出仍以各自的声明为准。
    active = [channels[k] for k in latest if k in channels]
    if failed:
        summary = ST_PLATEAU, "本轮第 %d 行 did not converge" % failed
    elif active and len(active) == len(latest) and all(st == ST_CONVERGED for st, _ in active):
        summary = ST_CONVERGED, "；".join(detail for _, detail in active)
    else:
        summary = ST_UNKNOWN, "末轮缺完整数据或同通道收敛证据，逐通道核查"
    return summary, channels


def solve_status(text):
    return assess_solves(text, parse_blocks(text)[0])[0]


def channel_status(text, kind):
    channels = assess_solves(text, parse_blocks(text)[0])[1]
    return channels.get(kind, (ST_UNKNOWN, "无对应通道的迁移率表"))


def parse_blocks(text):
    """按表头把 epw2.out 切成若干个块，两种格式都认。

    返回 (blocks, warns)；每块：
      {idx, kind, dim, fmt, temps:[{T, ef, n, pop, mxx, myy, mzz, mavg, mat, line}],
       hdr_line, data_line}
      fmt = 'eig'（格式 A，对角化本征值）或 'tensor'（格式 B，未对角化 3×3）
    """
    lines = text.splitlines()
    blocks, warns = [], []

    i, n = 0, len(lines)
    while i < n:
        me = RE_HDR_EIG.search(lines[i])
        mt = None if me else RE_HDR_TEN.search(lines[i])
        if not (me or mt):
            if RE_HDR_METAL.search(lines[i]):
                warns.append("第 %d 行是 assume_metal 的『Conductivity』表（源码 "
                             "printing.f90:952），**不是迁移率**。本脚本不解析它；"
                             "金属导电率请另想办法，或把 assume_metal 关掉重跑。"
                             % (i + 1))
            i += 1
            continue

        m = me or mt
        fmt = "eig" if me else "tensor"
        kind = kind_of(m.group(1))
        # 格式 A 的维数写在表头行里（[cm^-2] / [cm^-3]）；
        # 格式 B 的表头是两行，维数在紧随其后的单位行里。
        dim = int(m.group(2)) if me else 0
        hdr_line = i + 1

        j = i + 1
        # 表头后常有单位行与 '====='，跳过（同时从未知维数时从单位行补 dim）
        while j < n and (lines[j].strip().startswith("=") or
                         (lines[j].strip().startswith("[") and "eV" in lines[j])):
            if not dim:
                md = RE_UNIT_DIM.search(lines[j])
                if md:
                    dim = int(md.group(1))
            j += 1

        n_warn = len(warns)
        if fmt == "eig":
            recs, j = _parse_eig_block(lines, j, n, warns)
        else:
            recs, j = _parse_tensor_block(lines, j, n, warns)

        if recs:
            # 数值行不完整时，前面已读到的温度点仍保留作诊断。
            partial = j < n and re.match(r"^\s*%s\s+[-+.\d*]" % _NUM, lines[j])
            blocks.append(dict(idx=len(blocks) + 1, kind=kind, dim=dim, fmt=fmt,
                               complete=(len(warns) == n_warn and dim in (2, 3)
                                         and kind_of(m.groups()[-1]) == kind
                                         and not partial),
                               temps=recs, hdr_line=hdr_line, data_line=recs[0]["line"]))
        i = max(j, i + 1)

    return blocks, warns


def _collapse(warns, max_per_key=2):
    """把同一类告警（把数字抹掉后同形）折叠，只留前几条 + 计数。

    51 个块会产生大量同形告警，全列出来会把屏幕淹掉。
    """
    groups = {}
    order = []
    for w in warns:
        key = re.sub(r"[-+]?[0-9]*\.?[0-9]+(?:[EeDd][-+]?[0-9]+)?", "#", w)
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(w)

    out = []
    for key in order:
        ws = groups[key]
        out.extend(ws[:max_per_key])
        if len(ws) > max_per_key:
            out.append("（上面这类告警共 %d 条，其余 %d 条同类已折叠）"
                       % (len(ws), len(ws) - max_per_key))
    return out


def check_blocks(blocks, warns, mstar, status=ST_UNKNOWN, status_detail="", chan=None):
    """报警式自检：只在有问题时打印，返回 (n_warn, n_info)。

    `chan` = {kind: (status, detail)}，**分通道**的求解状态。
    不给时退回全文状态 `status`。
    """
    n_warn = 0
    chan = chan or {}

    def st_of(kind):
        return chan.get(kind, (status, status_detail))

    if not blocks:
        warns.append("没解析到任何迁移率表。回查顺序：\n"
                     "    ① epw2.out 里有没有表头 —— 典型格式B（开了 iterative_bte）搜 "
                     "`Population SR`；格式A（纯 SERTA）搜 `Temp [K]`；\n"
                     "    ② `carrier=.true.` 有没有写；`ncarrier` 的符号与你要的通道是否一致"
                     "（正=电子、负=空穴）。**只开 scattering_serta 时会走 transport_coeffs"
                     "（格式A），开了 iterative_bte 会走 prtmob（格式B）**；\n"
                     "    ③ `scattering=.true.` 与 `scattering_serta=.true.` 至少开一个；\n"
                     "    ④ 作业是否真的跑到了输运段（`grep -n 'Total program execution' epw2.out`；"
                     "EPW 不打 `JOB DONE`，别用它判断）；\n"
                     "    ⑤ assume_metal 是否被意外打开（那是 Conductivity 表，不是 μ）。")
        return 1, 0

    kinds = {}
    for b in blocks:
        kinds.setdefault((b["kind"], b["fmt"]), []).append(b)

    for (k, fmt), bs in sorted(kinds.items()):
        if len(bs) > 1:
            ids = ", ".join(str(b["idx"]) for b in bs)
            if fmt == "tensor":
                warns.append("「%s」通道出现 %d 个表块（block_idx %s）。"
                             "历史和中间块只作诊断。本轮状态依据：%s"
                             % (k, len(bs), ids, st_of(k)[1]))
            else:
                warns.append("「%s」通道出现了 %d 个表块（block_idx %s），且都是**格式 A**"
                             "（对角化三轴）。格式 A 只在 `iterative_bte=.false.` 时出现，"
                             "正常应只有一个块；出现多块说明文件里混有两种配方的输出"
                             "（或文件被拼接）。报数前必须逐块确认来源，"
                             "并用 `--label` 把标签写死。" % (k, len(bs), ids))
            n_warn += 1

    # ★ 求解状态与块数无关：哪怕只有一块，未收敛也要报（换行时最容易漏）
    #   ★ 逐通道报：未收敛的宣告覆盖本轮，但"没有宣告"只针对
    #     该通道——`check_blocks` 里必须按 kind 分别说清，否则电子收敛会掩盖
    #     空穴未宣告这件事。
    for kind in sorted({b["kind"] for b in blocks}):
        _st, _det = st_of(kind)
        if _st == ST_PLATEAU:
            warns.append("**IBTE 未达判据（%s 通道）**：%s。这一份输出不能直接当"
                         "收敛结果用；取值范围见 `references/epw-mobility.md §3`"
                         "（判据是**绝对**误差 1e-6，本类体系可能不可达）。"
                         % (kind, _det))
            n_warn += 1
        elif _st == ST_UNKNOWN and any(
                b["fmt"] == "tensor" for b in blocks if b["kind"] == kind):
            warns.append("**无法确认是否收敛（%s 通道）**：%s" % (kind, _det))
            n_warn += 1

    for b in blocks:
        # 温度单调性
        Ts = [r["T"] for r in b["temps"]]
        if len(Ts) > 1 and any(Ts[i + 1] <= Ts[i] for i in range(len(Ts) - 1)):
            warns.append("block %d（%s）的温度列不是递增的：%s" % (b["idx"], b["kind"], Ts))
            n_warn += 1

        for r in b["temps"]:
            mu = r["mavg"]
            if not np.isnan(mu):
                if not (MU_MIN <= mu <= MU_MAX):
                    warns.append("block %d T=%s K 的 μ=%.4g cm²/(V·s) 超出 [%.0e, %.0e]。"
                                 "先查：① 细网格 nkf/nqf 是否太粗；"
                                 "② fsthick 是否把带边漏在外面；"
                                 "③ 散射窗口中心（efermi_read/fermi_energy）是否对准带边——"
                                 "错位会让绝大多数 1/τ 为 0，μ 被系统性低估；"
                                 "④ 是否误读了 σ（而非 μ）。"
                                 % (b["idx"], temperature_text(r["T"]), mu, MU_MIN, MU_MAX))
                    n_warn += 1
                axes = [r["mxx"], r["myy"], r["mzz"]]
                if all(not np.isnan(a) for a in axes):
                    lo = min(axes)
                    hi = max(axes)
                    sign_flip = lo < 0 < hi
                    if sign_flip or (lo > 0 and hi / lo > 1.5):
                        if b["fmt"] == "eig":
                            what = ("三轴本征值差异 > 50%%（%.4g vs %.4g）。立方体系本应接近相等；"
                                    "若体系是低对称的，请注意 xx/yy/zz 是**对角化后的本征值方向**，"
                                    "不是晶轴。" % (lo, hi))
                        else:
                            what = ("对角元差异 > 50%%（%.4g vs %.4g）。注意这是**未对角化的张量"
                                    "xx/yy/zz 分量**，只有在主轴取在晶轴上时才等于「三个方向的迁移率」；"
                                    "要判各向异性请连非对角元一起看。" % (lo, hi))
                        warns.append("block %d T=%s K 的 %s" % (b["idx"], temperature_text(r["T"]), what))
                        n_warn += 1

                # 格式 B：非对角元相对量级（各向异性的直接证据）
                if b["fmt"] == "tensor" and r["mat"] is not None:
                    off = max(abs(r["mat"][0][1]), abs(r["mat"][0][2]), abs(r["mat"][1][2]))
                    dmax = max(abs(a) for a in axes)
                    if dmax > 0 and off / dmax > 0.2:
                        warns.append("block %d T=%s K 的非对角元最大到对角元的 %.0f%%"
                                     "（%.4g vs %.4g）—— 张量明显非对角，"
                                     "三轴/张量分量的方向不能当晶轴用，报各向异性前先做主轴旋转。"
                                     % (b["idx"], temperature_text(r["T"]), 100.0 * off / dmax, off, dmax))
                        n_warn += 1

    # τ 量级（给了 m* 才算）
    if mstar is not None:
        for b in blocks:
            ms = mstar.get(b["kind"])
            if ms is None:
                continue
            for r in b["temps"]:
                if np.isnan(r["mavg"]):
                    continue
                tau = r["mavg"] * ms * TAU_FS_PER_MU
                if not (TAU_MIN_FS <= tau <= TAU_MAX_FS):
                    warns.append("block %d T=%s K 的 τ=%.4g fs 超出 [%g, %g]。"
                                 "回查：① m* 是不是传错量级（应是 m*/m₀，不是 kg）；"
                                 "② μ 是不是被当成了 σ；③ 网格是否粗到不可信。"
                                 % (b["idx"], temperature_text(r["T"]), tau, TAU_MIN_FS, TAU_MAX_FS))
                    n_warn += 1

    return n_warn, len(blocks)


def temperature_text(T):
    """保留原有三位小数，必要时增加位数以区分相邻温度。"""
    return np.format_float_positional(float(T), min_digits=3, trim="k")


def density_matches(row, ncarrier):
    """表内为正的浓度大小。按打印末位取半格，低精度简写不能放宽到整数量级。"""
    if not np.isfinite(row["n"]) or row["n"] <= 0:
        return False
    actual = Decimal(row["n_text"].lower().replace("d", "e"))
    target = Decimal(str(abs(ncarrier)))
    half_step = Decimal("0.5").scaleb(actual.as_tuple().exponent)
    # prtmob 的 0.10000E+19 有五位有效数字，半格相对误差最多为 5e-5。
    return abs(actual - target) <= min(half_step, actual * Decimal("5e-5"))


def export_issue(block, ncarrier, mass, label):
    """收敛声明不证明工况正确。核对本通道末块，不改写 EPW 的求解状态。"""
    if ncarrier is not None:
        expected = "electron" if ncarrier > 0 else "hole"
        if block["kind"] != expected:
            return "--ncarrier=%g 要求 %s 通道" % (ncarrier, expected)
        if block["dim"] != 3:
            return "--ncarrier 使用 cm^-3，表中单位不符或未知"
        for row in block["temps"]:
            if not density_matches(row, ncarrier):
                return ("第 %d 行 T=%s K 的浓度 %s 与 --ncarrier=%g cm^-3 不符"
                        % (row["line"], temperature_text(row["T"]), row["n_text"], ncarrier))
    if block["fmt"] == "tensor" and label.strip().upper() == "SERTA":
        return "不能把 IBTE 末块标记为 SERTA"
    if mass is not None:
        for row in block["temps"]:
            tau = row["mavg"] * mass * TAU_FS_PER_MU
            if not np.isfinite(tau) or tau <= 0 or round(tau, 6) == 0:
                return "第 %d 行的 τ 不是可按六位小数导出的有限正数" % row["line"]
    return None


def main():
    ap = argparse.ArgumentParser(
        description="解析 EPW 输出的 (电子/空穴) 迁移率表，可选换算 τ。",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("epw_out", help="EPW 第二次运行的输出（通常 epw2.out）")
    ap.add_argument("--mstar-e", type=float, default=None, metavar="M",
                    help="电子有效质量 m*/m₀（用核实过的能带和方向拟合）。不给就不算 τ。")
    ap.add_argument("--mstar-h", type=float, default=None, metavar="M",
                    help="空穴有效质量 m*/m₀。不给就不算 τ。")
    ap.add_argument("--out", default=None, metavar="PREFIX",
                    help="输出前缀，默认 <epw_out 去掉扩展名>；会写出 PREFIX_mu_tau.csv 等")
    ap.add_argument("--label", default="", metavar="TXT",
                    help="写进 CSV 的标签，如 SERTA / IBTE（来源口径必须写清）")
    ap.add_argument("--ncarrier", type=float, default=None, metavar="N",
                    help="核对末块每个温度的浓度（cm^-3）。正为电子，负为空穴，如 --ncarrier=-1e18")
    ap.add_argument("--print-blocks", choices=["auto", "all"], default="auto",
                    help="屏幕打印哪些块。auto（默认）：块数 > %d 时只打印每通道最后一块"
                         "（CSV 始终写全部）；all：全打印。" % AUTO_LAST_ONLY_ABOVE)
    ap.add_argument("--block", type=int, default=None, metavar="N",
                    help="仅在第 N 块为本轮同通道已收敛末块时导出两列 τ(T)，历史块仅供诊断")
    ap.add_argument("--temperatures", nargs="+", type=float, metavar="K",
                    help="预期温度列表（K），两列 τ(T) 必须完整覆盖这些温度")
    args = ap.parse_args()
    if args.ncarrier is not None and (not np.isfinite(args.ncarrier) or args.ncarrier == 0):
        ap.error("--ncarrier 必须为有限非零数，本次未更新输出")
    for flag, mass in (("--mstar-e", args.mstar_e), ("--mstar-h", args.mstar_h)):
        if mass is not None and (not np.isfinite(mass) or mass <= 0):
            ap.error("%s 必须为有限正数，本次未更新输出" % flag)

    if not os.path.isfile(args.epw_out):
        raise SystemExit("找不到文件：%s" % args.epw_out)

    with open(args.epw_out, "r", encoding="utf-8", errors="ignore") as f:
        text = f.read()

    blocks, warns = parse_blocks(text)

    mstar = None
    if args.mstar_e is not None or args.mstar_h is not None:
        mstar = {"electron": args.mstar_e, "hole": args.mstar_h}

    prefix = args.out or os.path.splitext(os.path.basename(args.epw_out))[0]
    (status, status_detail), chan = assess_solves(text, blocks, args.temperatures)
    n_warn, n_block = check_blocks(blocks, warns, mstar, status, status_detail, chan)
    last_blocks = {b["kind"]: b for b in blocks}
    blocked = {}
    for kind, b in last_blocks.items():
        issue = export_issue(b, args.ncarrier, mstar and mstar.get(kind), args.label)
        if issue:
            blocked[kind] = issue
            warns.append("%s 末块仅供诊断，%s" % (kind, issue))
    if mstar and not any(mstar.get(k) for k in chan):
        warns.append("给出的有效质量没有对应的载流子通道，未导出两列 τ(T)")

    print("=" * 74)
    print("EPW 迁移率解析")
    print("=" * 74)
    print("来源文件 : %s" % os.path.abspath(args.epw_out))
    print("解析到   : %d 个表块（%s）" % (
        n_block, ", ".join("block %d=%s/%s" % (b["idx"], b["kind"], b["fmt"])
                           for b in blocks[:6]) +
        (" …" if n_block > 6 else "") or "无"))
    fmt_seen = sorted({b["fmt"] for b in blocks})
    if "tensor" in fmt_seen:
        print("格式     : B（prtmob，未对角化 3×3 张量；开了 iterative_bte）")
    if "eig" in fmt_seen:
        print("格式     : A（transport_coeffs，对角化三轴；纯 SERTA）")
    if args.label:
        print("来源标签 : %s" % args.label)
    # ★ 求解状态必须单独打出来（与"取哪一块"无关）
    _status_zh = {ST_CONVERGED: "已收敛（EPW 宣告满足判据）",
                  ST_PLATEAU: "**未收敛**（打到 mob_maxiter 上限仍未达判据）",
                  ST_UNKNOWN: "无法确认（本轮证据不足）"}
    print("求解状态 : %s" % _status_zh[status])
    print("           %s" % status_detail)
    # ★ 分通道状态：只要块涉及多个通道，就把每个通道单独说清，
    #   免得"电子已收敛"被读成"两个通道都收敛"。
    if len(chan) > 1 or status == ST_UNKNOWN or any(v[0] != status for v in chan.values()):
        for _k in sorted(chan):
            print("  └ %-8s : %s" % (_k, _status_zh[chan[_k][0]]))
            print("             %s" % chan[_k][1])
    if status == ST_PLATEAU:
        print("⚠️  本次输出的末块**不是收敛结果**，只是打到迭代上限的那一次；"
              "报数前按 references/epw-mobility.md §3 声明判据状态。")
        print("⚠️  未收敛的输出**不导出**两列 τ(T) 文件（避免被下游当成最终值）；"
              "下面对应的导出会被跳过。")
    print("-" * 74)

    if not blocks:
        for w in _collapse(warns):
            print("⚠️  %s" % w)
        raise SystemExit(1)

    need_tau = mstar is not None and not (args.mstar_e is None and args.mstar_h is None)

    # ---------------------------------------------------- 决定屏幕显示哪些块
    if args.print_blocks == "all" or n_block <= AUTO_LAST_ONLY_ABOVE:
        shown = blocks
    else:
        last_of_kind = {}
        for b in blocks:
            last_of_kind[b["kind"]] = b
        shown = [b for b in blocks if b is last_of_kind[b["kind"]]]
        print("屏幕只显示每通道**最后一块**（共 %d 块；全部块都写进 CSV）："
              % n_block)

    # ---------------------------------------------------------- 屏幕表
    for b in shown:
        ms = None
        if mstar is not None:
            ms = mstar.get(b["kind"])
        print("\n[block %d] 通道 = %s，格式 = %s，维度 = %dD，表头在 %s:%d"
              % (b["idx"], b["kind"],
                 "B(张量)" if b["fmt"] == "tensor" else "A(对角化本征值)",
                 b["dim"], os.path.basename(args.epw_out), b["hdr_line"]))
        print("  运行 %d，求解 %d，迭代 %s，块状态 %s"
              % (b["run"], b["solve"], b["iteration"] or "-", b["status"]))
        head = "  %8s  %12s  %14s  %12s  %12s  %12s  %12s" % (
            "T[K]", "Fermi[eV]", "n[cm^-3]", "mu_xx", "mu_yy", "mu_zz", "mu_avg")
        if need_tau and ms:
            head += "  %12s" % "tau_avg[fs]"
        print(head + "   (μ 单位 cm²/(V·s)，EPW 原样)")
        if b["fmt"] == "tensor":
            print("  %8s  %12s  %14s  %12s  %12s  %12s  %12s"
                  % ("", "", "", "m_xy", "m_xz", "m_yz", "pop_SR"))
        for r in b["temps"]:
            row = "  %8s  %12.4f  %14.6E  %12.4E  %12.4E  %12.4E  %12.4E" % (
                temperature_text(r["T"]), r["ef"], r["n"], r["mxx"], r["myy"], r["mzz"], r["mavg"])
            if need_tau and ms:
                row += "  %12.4f" % (r["mavg"] * ms * TAU_FS_PER_MU)
            print(row)
            if b["fmt"] == "tensor" and r["mat"] is not None:
                print("  %8s  %12s  %14s  %12.4E  %12.4E  %12.4E  %12.4E"
                      % ("", "", "", r["mat"][0][1], r["mat"][0][2], r["mat"][1][2], r["pop"]))

    # ---------------------------------------------------------- 自检输出
    if mstar is None:
        print("\n提示：没有给 --mstar-e/--mstar-h，**未计算 τ**（τ = μ·m*/e，缺 m* 算不出）。")
        print("      有效质量须核对能带、方向和拟合范围。")
    elif not any(mstar.values()):
        print("\n提示：--mstar-e/--mstar-h 都为空。")
    else:
        given = ", ".join("%s=%s" % (k, v) for k, v in mstar.items() if v is not None)
        print("\nτ 换算用了：%s（m*/m₀）；换算式 τ[fs] = μ[cm²/(V·s)] × m*/m₀ × %.6e"
              % (given, TAU_FS_PER_MU))
        print("⚠️  τ 的**口径声明**（论文里必须写）：是从 EPW 的 μ 反推的"
              "**电声散射单独**给出的 τ；三维各向异性体系按 trace/3 的 μ 反推，"
              "与本 skill 形变势路线的 τ 不是同一个数。")

    print("-" * 74)
    if warns:
        collapsed = _collapse(warns)
        print("自检：%d 条提示（折叠后显示 %d 条）" % (len(warns), len(collapsed)))
        for w in collapsed:
            print("⚠️  %s" % w)
    else:
        print("自检：无提示（量级区间均通过。注意这只说明**不离谱**，不说明已收敛）")
    print("=" * 74)

    # ---------------------------------------------------------- 落盘
    csv_main = prefix + "_mu_tau.csv"
    cols = ["source_label", "block_idx", "block_fmt", "carrier", "dim", "T_K", "fermi_eV", "n_cm3",
            "mu_xx", "mu_yy", "mu_zz", "mu_avg_cm2Vs", "mu_xy", "mu_xz", "mu_yz",
            "pop_SR", "source_line"]
    if need_tau:
        cols += ["mstar_over_m0", "tau_avg_fs"]
    cols += ["run_idx", "solve_idx", "iteration", "block_status"]
    with open(csv_main, "w", encoding="utf-8", newline="\n") as f:
        f.write("# 由 parse_epw_mobility.py 生成；来源 = %s\n" % os.path.abspath(args.epw_out))
        f.write("# 单位：T[K]、Fermi[eV]、n[cm^-3]、mu[cm^2/(V·s)]、tau[fs]\n")
        f.write("# 标签 = %s（SERTA 还是 IBTE 必须与论文口径一致）\n" % (args.label or "未标注"))
        f.write("# block_fmt：eig = 格式A（对角化后本征值，EPW 自己打印 avg）；\n")
        f.write("#            tensor = 格式B（未对角化 3×3；mu_xx/yy/zz 是**对角元**，\n")
        f.write("#            mu_avg_cm2Vs 是本脚本自算的 trace/3，EPW 不打印这一栏）\n")
        f.write("# 全块诊断表。历史块、中间块和证据不足的块标为 unknown，不可直接用于下游。\n")
        f.write("# 本轮求解状态 = %s：%s\n" % (status, status_detail))
        if args.ncarrier is not None:
            f.write("# --ncarrier=%s cm^-3，按通道核对末块的全部温度\n" % args.ncarrier)
        for kind, (state, detail) in chan.items():
            f.write("# %s = %s：%s\n" % (kind, state, detail))
            if kind in blocked:
                f.write("# %s 末块仅供诊断，%s\n" % (kind, blocked[kind]))
        f.write(",".join(cols) + "\n")
        for b in blocks:
            ms = mstar.get(b["kind"]) if mstar else None
            for r in b["temps"]:
                mat = r["mat"]
                off = [""] * 3 if mat is None else ["%.4E" % v for v in
                                                    (mat[0][1], mat[0][2], mat[1][2])]
                row = [args.label or "", str(b["idx"]), b["fmt"], b["kind"], str(b["dim"]),
                       temperature_text(r["T"]), "%.4f" % r["ef"], "%.6E" % r["n"],
                       "%.4E" % r["mxx"], "%.4E" % r["myy"], "%.4E" % r["mzz"],
                       "%.6E" % r["mavg"]] + off + \
                      ["" if np.isnan(r["pop"]) else "%.5E" % r["pop"], str(r["line"])]
                if need_tau:
                    row += ["%g" % ms if ms else "", "%.6f" % (r["mavg"] * ms * TAU_FS_PER_MU)
                            if ms else ""]
                row += [str(b["run"]), str(b["solve"]), str(b["iteration"] or ""), b["status"]]
                f.write(",".join(row) + "\n")
    print("写出：%s" % os.path.abspath(csv_main))

    # 单通道的 τ(T) 仅作为反推诊断
    wrote_pair = []
    if need_tau:
        for kind, (cst, cdet) in chan.items():
            ms = mstar.get(kind)
            if not ms:
                continue
            b = last_blocks[kind]
            fn = "%s_%s_%s.csv" % (prefix, kind[:4], args.label.lower() or "block%d" % b["idx"])
            reason = blocked.get(kind)
            if cst != ST_CONVERGED:
                reason = cdet
            elif args.block is not None and args.block != b["idx"]:
                reason = "--block %d 不是本轮同通道末块" % args.block
            if reason:
                print("⚠️ [%s] 跳过两列 τ(T) 导出，仅供诊断。%s" % (kind, reason))
                if os.path.exists(fn):
                    print("⚠️ 同名文件来自旧运行，本次未更新，请勿引用：%s" % fn)
                continue
            with open(fn, "w", encoding="utf-8", newline="\n") as f:
                f.write("# 由 parse_epw_mobility.py 生成；来源 = %s\n" % os.path.abspath(args.epw_out))
                f.write("# 用的块：block_idx=%d，表头第 %d 行\n" % (b["idx"], b["hdr_line"]))
                f.write("# 本通道的状态依据：%s\n" % cdet)
                if args.ncarrier is not None:
                    f.write("# 已核对 --ncarrier=%s cm^-3，全部温度匹配\n" % args.ncarrier)
                f.write("# 该块格式 = %s\n" % b["fmt"])
                f.write("# T[K],tau[fs] 由迁移率反推，仅作诊断。\n")
                f.write("T_K,tau_fs\n")
                for r in b["temps"]:
                    if np.isnan(r["mavg"]):
                        continue
                    f.write("%s,%.6f\n" % (temperature_text(r["T"]), r["mavg"] * ms * TAU_FS_PER_MU))
            wrote_pair.append(fn)
    for fn in wrote_pair:
        print("写出：%s" % os.path.abspath(fn))

    return 1 if warns or (need_tau and args.block is not None and not wrote_pair) else 0


if __name__ == "__main__":
    sys.exit(main())
