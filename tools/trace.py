"""Convert one verified scalar BoltzTraP trace slice to a workbench CSV. See docs/analysis.md."""
import argparse
import csv
import hashlib
import math
from pathlib import Path
import re


def positive(value):
    value = float(value)
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError("expected a positive finite number")
    return value


def label(value):
    if not re.fullmatch(r"[A-Za-z0-9\u4e00-\u9fff][A-Za-z0-9\u4e00-\u9fff._+\-]{0,79}", value):
        raise argparse.ArgumentTypeError("use a short alphanumeric label")
    return value


def convert(args):
    return convert_slices(args, {args.temperature: (args.tau_fs, args.kl_conv)})


def convert_slices(args, conditions):
    """Evaluate exact T slices in one pass. Each entry gives transport time (fs) and kL (W/m/K)."""
    raw = args.input.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    records = []
    seen = set()
    matched = set()
    for line_no, line in enumerate(raw.decode("utf-8-sig").splitlines(), start=1):
        row = line.partition("#")[0].split()
        if not row:
            continue
        if len(row) != 10:
            raise ValueError(f"line {line_no}: expected 10 columns")
        values = [float(x.replace("d", "e").replace("D", "E")) for x in row]
        if not all(map(math.isfinite, values)) or values[1] <= 0:
            raise ValueError(f"line {line_no}: invalid numbers or temperature")
        ef, temperature, count, _, seebeck, sigma_rate, _, closed_rate, _, _ = values
        if temperature not in conditions or count == 0:
            continue
        if (count > 0) != (args.positive_means == args.carrier):
            continue
        density = abs(count) * 1e24 / args.volume_a3
        if (temperature, density) in seen:
            raise ValueError(f"line {line_no}: duplicate concentration")
        seen.add((temperature, density))
        matched.add(temperature)
        tau_fs, kl = conditions[temperature]
        seconds = tau_fs * 1e-15
        sigma = sigma_rate * seconds
        closed = closed_rate * seconds
        power = seebeck * seebeck * sigma
        electronic = closed - power * temperature
        total = electronic + kl
        if density <= 0 or sigma <= 0 or electronic < 0 or total <= 0:
            raise ValueError(f"line {line_no}: check units, conductivity and thermal terms")
        results = dict(T_K=temperature, n_cm3=density, Ef_Ry=ef, S_uVK=seebeck * 1e6,
                       sigma_Sm=sigma, tau_fs=tau_fs, ke_closed_WmK=closed,
                       ke_open_WmK=electronic, kL_WmK=kl, PF_mWmK2=power * 1e3,
                       total_WmK=total, ZT=power * temperature / total)
        if not all(map(math.isfinite, results.values())):
            raise ValueError(f"line {line_no}: result outside numerical range")
        records.append(dict(material=args.material, model=args.model, series="scalar", carrier=args.carrier,
                            method="BoltzTraP", direction="isotropic", basis="scalar", scattering="CRTA",
                            tau_kind="constant", kL_method="CONV", status="ok",
                            evidence=f"sha256-{digest}-line-{line_no}", **results))
    if not records or matched != conditions.keys():
        raise ValueError("no rows for the requested temperature and carrier")
    return records


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--material", required=True, type=label)
    parser.add_argument("--model", required=True, type=label)
    parser.add_argument("--positive-means", required=True, choices=("n", "p"), help="carrier for positive N")
    parser.add_argument("--carrier", required=True, choices=("n", "p"))
    parser.add_argument("--temperature", required=True, type=positive, help="one exact temperature in K")
    parser.add_argument("--volume-a3", required=True, type=positive, help="cell volume matching N, in cubic angstroms")
    parser.add_argument("--tau-fs", required=True, type=positive, help="constant transport time for this slice")
    parser.add_argument("--kl-conv", required=True, type=positive, help="verified scalar lattice conductivity in W/(m K)")
    parser.add_argument("--verified-scalar", required=True, action="store_true",
                        help="I checked the input, units, convergence and isotropic assumptions")
    args = parser.parse_args(argv)
    if args.output.suffix.lower() != ".csv":
        parser.error("use a new .csv output file")
    try:
        rows = convert(args)
        with args.output.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    except (OSError, ValueError, ArithmeticError) as exc:
        parser.error(str(exc))
    print(f"{len(rows)} points. Scalar constant-time model with user-declared checks. Review before use.")
    if args.output.name.lower() != "transport.csv":
        print("Use manual import, or name the file transport.csv for --data discovery.")


if __name__ == "__main__":
    main()
