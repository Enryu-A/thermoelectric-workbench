# Copyright (C) 2011 Atsushi Togo
# All rights reserved.
#
# This file is part of phonopy.
#
# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions
# are met:
#
# * Redistributions of source code must retain the above copyright
#   notice, this list of conditions and the following disclaimer.
#
# * Redistributions in binary form must reproduce the above copyright
#   notice, this list of conditions and the following disclaimer in
#   the documentation and/or other materials provided with the
#   distribution.
#
# * Neither the name of the phonopy project nor the names of its
#   contributors may be used to endorse or promote products derived
#   from this software without specific prior written permission.
#
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
# "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
# LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS
# FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE
# COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT,
# INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING,
# BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES;
# LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
# CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT
# LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN
# ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
# POSSIBILITY OF SUCH DAMAGE.
"""Modified from phonopy v2.38.2 phonopy/scripts/phonopy_bandplot.py, _read_band_yaml.
https://github.com/phonopy/phonopy/blob/v2.38.2/phonopy/scripts/phonopy_bandplot.py
Workbench adaptation: safe YAML, segmented plot.csv, explicit units and evidence.
No plotting backend, HDF5 or external code execution.
"""
from itertools import accumulate

from .._inputs import need, positive, sha
from ..research_lab.charts import finite
from .results import to_csv


def convert(path, output, frequency_unit, distance_unit):
    import yaml

    need(path.stat().st_size <= 32 * 1024 * 1024, "band.yaml exceeds 32 MiB. Export frequencies without eigenvectors.")
    raw = path.read_bytes()
    try:
        data = yaml.safe_load(raw)
    except yaml.YAMLError:
        raise ValueError("invalid band.yaml") from None
    points = data["phonon"]
    n = len(points)
    segments = data.get("segment_nqpoint", [n])
    need(n >= 2 and data.get("nqpoint", n) == n and all(positive(i) for i in segments)
         and sum(segments) == n, "inconsistent q point counts")
    breaks = set(accumulate(segments[:-1]))
    distances, frequencies, qpoints = [], [], []
    for v in points:
        frequencies.append([finite(f["frequency"]) for f in v["band"]])
        qpoints.append([finite(x) for x in v["q-position"]])
        distances.append(finite(v["distance"]))
    count = len(frequencies[0])
    need(all(len(q) == 3 for q in qpoints) and count and count % 3 == 0 and
         all(len(row) == count for row in frequencies) and count == 3 * data.get("natom", count // 3),
         "inconsistent q vectors or branch counts")
    need(distances[0] < distances[-1] and all(a <= b for a, b in zip(distances, distances[1:])),
         "path distance must increase")
    fingerprint = sha(raw)
    labels = data.get("labels", [])
    ticks = {}
    if labels:
        need(len(labels) == len(segments), "inconsistent path labels")
        start = 0
        for pair, length in zip(labels, segments):
            need(isinstance(pair, list) and len(pair) == 2, "expected endpoint label pairs")
            for at, label in zip((start, start + length - 1), pair):
                need(isinstance(label, str) and len(label) <= 80 and not label.lstrip().startswith(("=", "+", "-", "@")),
                     "unsupported label")
                ticks[at] = label
            start += length
    rows = [dict(plot="Phonopy", x_label="Distance", x_unit=distance_unit, x=x, series=f"branch {b+1}",
                 y_label="Frequency", y_unit=frequency_unit, y=frequencies[i][b],
                 break_before=int(i in breaks), tick=ticks.get(i, ""), evidence="sha256-" + fingerprint)
            for b in range(count) for i, x in enumerate(distances)]
    low = min(range(n), key=lambda idx: min(frequencies[idx]))
    return to_csv(output, rows) | {"minimum": min(frequencies[low]), "unit": frequency_unit,
                                   "q": qpoints[low], "negative_samples": sum(r["y"] < 0 for r in rows),
                                   "scope": "Sampled path only. Check q mesh and numerical noise before claiming stability."}
