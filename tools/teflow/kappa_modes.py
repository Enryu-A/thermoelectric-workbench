"""Accumulate already weighted modal RTA conductivities and check a separate tensor.

Compatible with the thermal_conductivity_freq.dat column convention. This is an
independent table transformation, with no re-evaluation of lifetimes or IFCs.
"""
from __future__ import annotations

from itertools import groupby
from math import fsum, isclose
from operator import itemgetter
from pathlib import Path

from .._inputs import need, sha
from ..research_lab.charts import finite
from ..research_lab.transport import sheng_chart
from .results import to_csv

COLUMNS = ["freq_THz", "tcx_W/mK", "tcy_W/mK", "tcz_W/mK", "tcv_W/mK"]


def stable(path):
    path = Path(path)
    stat = path.stat()
    raw = path.read_bytes()
    after = path.stat()
    need(stat.st_size == after.st_size == len(raw) and stat.st_mtime_ns == after.st_mtime_ns
         and stat.st_ino == after.st_ino, "input changed during read")
    return raw.decode("utf-8-sig"), sha(raw)


def cumulative(source, output, rta, temperature, tolerance):
    need(temperature > 0 and 0 < tolerance < 1, "specify T in K and a fractional tolerance between 0 and 1")
    need(rta.name == "BTE.KappaTensorVsT_RTA", "compare modal RTA data with BTE.KappaTensorVsT_RTA only")
    text, origin = stable(source)
    table, tensor = stable(rta)
    reference = sheng_chart(table, "RTA")
    need(temperature in reference["x"], "no exact RTA temperature match")
    at = reference["x"].index(temperature)
    target = [s["y"][at] for s in reference["series"]]
    need(all(x >= 0 for x in target), "negative RTA conductivity")
    lines = iter(line for line in text.splitlines() if line.strip())
    need(next(lines, "").split() == COLUMNS, "expected " + " ".join(COLUMNS))
    modes = []
    for i, line in enumerate(lines, 2):
        row = [finite(x) for x in line.split()]
        need(len(row) == 5 and min(row) >= 0, f"invalid or negative RTA row {i}")
        need(isclose(fsum(row[1:4])/3, row[4], rel_tol=tolerance, abs_tol=1e-12),
             f"inconsistent trace/3 at row {i}")
        modes.append(row)
    need(modes and len({r[0] for r in modes}) > 1, "need two or more distinct frequencies")
    # Sum modes at exactly equal frequencies before forming a cumulative series.
    # Keep the zero-frequency point. Avoid the legacy mode × bin nested loop.
    modes.sort(key=itemgetter(0))
    sums, compensation = [0.] * 3, [0.] * 3
    points = []
    for freq, group in groupby(modes, key=itemgetter(0)):
        block = list(group)
        for axis in range(3):
            delta = fsum(r[axis+1] for r in block) - compensation[axis]
            updated = sums[axis] + delta
            compensation[axis] = (updated - sums[axis]) - delta
            sums[axis] = updated
        points.append((freq, *sums))
    for observed, expected, axis in zip(sums, target, ("xx", "yy", "zz")):
        need(isclose(observed, expected, rel_tol=tolerance, abs_tol=1e-12),
             f"{axis} sum {observed} disagrees with RTA {expected}. Check weights, units and temperature")
    rows = [dict(plot=f"Cumulative RTA {temperature:g} K", x_label="Frequency", x_unit="THz",
                 x=point[0], series=axis, y_label="Cumulative lattice conductivity", y_unit="W/(m K)",
                 y=point[k], break_before=0, tick="", evidence="modes-" + origin + "-RTA-" + tensor)
            for k, axis in enumerate(("xx", "yy", "zz"), 1) for point in points]
    return to_csv(output, rows) | {"modes":len(modes), "frequencies":len(points), "T_K":temperature,
                                  "sum_WmK":sums, "reference_WmK":target, "rel_tol":tolerance,
                                  "scope":"Weighted diagonal RTA contributions only. Review q sampling and weights."}
