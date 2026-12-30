"""按用户给定顺序比较同一结构的 SCF 输入/输出对，输出 meV/atom 能量差。"""
import argparse
from pathlib import Path

from check_qe_input import compare_pw_output, inspect
from parse_qe import parse
from qe_common import positive, run

RY_MEV = 13605.693123


def fingerprint(params, cards, axis):
    ignored = {"prefix", "outdir", "verbosity", "title", "max_seconds"}
    if axis == "cutoff":
        ignored.update(("ecutwfc", "ecutrho"))
    elif axis == "ecutrho":
        ignored.add("ecutrho")
    inputs = {k: v for k, v in params.items() if k not in ignored}
    other = {k: v for k, v in cards.items() if not (axis == "k" and k == "k_points")}
    return inputs, other


def series(points, axis, tol, upf_dir=None, version="7.0"):
    tol = positive(tol)
    if len(points) < 2:
        raise ValueError("至少需要两对输入输出")
    rows, errors, seen, seen_outputs = [], [], set(), set()
    prior = prior_shift = ref = electrons = metadata = None
    for idx, (inp, out) in enumerate(points, 1):
        row = {"point": idx, "input": Path(inp).name, "output": Path(out).name}
        rows.append(row)
        try:
            report, params, cards = inspect(inp, upf_dir, version)
            if not report["ok"]:
                raise ValueError("；".join(report["issues"]))
            card = report["card"]
            if card["calculation"] != "scf":
                raise ValueError("仅接受固定结构 SCF")
            if axis == "k":
                k = card["k_points"]
                if k["kind"] != "automatic":
                    raise ValueError("k 扫描须使用 automatic")
                x = tuple(k["grid"])
                if prior_shift is not None and prior_shift != k["shift"]:
                    raise ValueError("网格偏移发生变化")
                prior_shift = k["shift"]
            elif axis == "cutoff":
                x = (card["ecutwfc_Ry"], card["ecutrho_Ry"])
            else:
                x = (card["ecutrho_Ry"],)
            row.update(grid_or_Ry=x, input_source=report["source"], warnings=report["warnings"])
            if x in seen or (prior is not None and (any(b < a for a, b in zip(prior, x))
                                                   or (axis == "cutoff" and x[0] == prior[0]))):
                raise ValueError("档位重复或未按递增顺序提供")
            seen.add(x)
            prior = x
            fingerprint_i = fingerprint(params, cards, axis)
            if ref is not None and fingerprint_i != ref:
                raise ValueError("扫描变量以外的输入发生变化，请分组比较")
            ref = fingerprint_i
            parsed = parse(out, "scf")
            row.update(output_source=parsed["source"], output_warnings=parsed["warnings"])
            if not parsed["ok"] or parsed["run_count"] != 1:
                raise ValueError("；".join(parsed["issues"]) or "多次运行混合，请先核实来源")
            if parsed["source"]["sha256"] in seen_outputs:
                raise ValueError("重复使用同一输出内容")
            seen_outputs.add(parsed["source"]["sha256"])
            values = parsed["values"]
            conflicts = []
            compare_pw_output(card, values, conflicts, row["warnings"])
            if conflicts:
                raise ValueError("，".join(conflicts))
            if "electrons" not in values or (electrons is not None and electrons != values["electrons"]):
                raise ValueError("电子数缺失或不一致")
            electrons = values["electrons"]
            if upf_dir:
                row["upf_sha256"] = {label: val["header"]["sha256"]
                                     for label, val in card["species"].items()}
            identity = (parsed["version"], values.get("xc"), values.get("pseudo_files"),
                        values.get("pseudo_hashes"), values.get("volume_bohr3"), row.get("upf_sha256"))
            if metadata is not None and identity != metadata:
                raise ValueError("输出中的版本、泛函、赝势或体积发生变化")
            metadata = identity
            if axis != "k" and idx > 1 and rows[-2].get("nk", values["nk"]) != values["nk"]:
                raise ValueError("固定采样下输出 k 点数变化，请检查配对、对称性或并行设置")
            row.update(energy_Ry=values["energy_Ry"], nat=values["nat"], nk=values["nk"])
        except (ValueError, OSError) as exc:
            row["error"] = exc.strerror if isinstance(exc, OSError) else str(exc)
            errors.append(idx)
    result = {"ok": False, "axis": axis, "points": rows, "failed_points": errors,
              "threshold_meV_atom": tol, "energy_plateau": None, "scientific_release": False,
              "scope": "仅比较给定序列总能量。核对任务与文件配对、赝势和完整档位，另测力、带边及目标物性。"}
    if errors:
        return result
    for prev, cur in zip(rows, rows[1:]):
        cur["delta_meV_atom"] = (cur["energy_Ry"] - prev["energy_Ry"]) * RY_MEV / cur["nat"]
    if len(rows) >= 3:
        tail = [r["energy_Ry"] for r in rows[-3:]]
        span = (max(tail) - min(tail)) * RY_MEV / rows[-1]["nat"]
        result.update(last_three_span_meV_atom=span, energy_plateau=span <= tol, ok=span <= tol)
    else:
        result["reason"] = "只报告两点差，末三档平台证据不足"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--axis", required=True, choices=("cutoff", "ecutrho", "k"))
    parser.add_argument("--point", nargs=2, type=Path, required=True, action="append",
                        metavar=("INPUT", "OUTPUT"))
    parser.add_argument("--tol-mev-atom", required=True, help="末三档总能量极差上限")
    parser.add_argument("--upf-dir", type=Path)
    parser.add_argument("--version", default="7.0", choices=("7.0", "modern"))
    args = parser.parse_args()
    return series(args.point, args.axis, args.tol_mev_atom, args.upf_dir, args.version)


if __name__ == "__main__":
    raise SystemExit(run(main))
