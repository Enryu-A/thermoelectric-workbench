"""Compare the plan, actual QE input and observed output without filling in defaults."""

from __future__ import annotations

import importlib.util
import json
import math
from pathlib import Path
import re

from .sources import digest, safe_text

_QE = Path(__file__).resolve().parents[2] / ".dsh/skills/qe/scripts/qe_common.py"
_spec = importlib.util.spec_from_file_location("research_qe_common", _QE)
qe = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(qe)

IGNORED = {
    "prefix",
    "title",
    "outdir",
    "pseudo_dir",
    "dvscf_dir",
    "verbosity",
    "disk_io",
    "fildyn",
    "fildvscf",
    "filband",
    "filpdos",
    "filplot",
    "filout",
    "fildos",
    "flfrc",
}
MESH = ("nk", "nq", "nkf", "nqf")
CARD = re.compile(r"^(k_points|atomic_positions|atomic_species|cell_parameters|hubbard)\b(.*)$", re.I)
PROJECTORS = {"atomic", "ortho-atomic", "norm-atomic", "wf", "pseudo"}
UNPARSED = "未展开输入卡片"


def value(v):
    if isinstance(v, bool):
        return v
    s = str(v).strip()
    if s.lower() in (".true.", ".false.", "true", "false"):
        return s.lower().strip(".") == "true"
    try:
        n = float(s.lower().replace("d", "e"))
        if math.isfinite(n):
            return int(n) if n.is_integer() and abs(n) < 1e12 else n
    except ValueError:
        pass
    return safe_text(s, 96)


def signature(rows):
    encoded = json.dumps(rows, ensure_ascii=False, separators=(",", ":"))
    return digest(encoded.encode())


def params(groups):
    result = {}
    for fields in groups.values():
        if not isinstance(fields, dict):
            continue
        for key, v in fields.items():
            key = key.lower()
            if key in IGNORED or (
                key not in ("edir", "gdir")
                and re.search(r"dir|file|path|secret|token|user|password", key)
            ):
                continue
            if isinstance(v, (list, dict)):
                result[key] = signature(v)
            else:
                result[key] = value(qe.unquote(v) if isinstance(v, str) else v)
    for name in MESH:
        keys = [name + str(i) for i in (1, 2, 3)]
        if all(k in result for k in keys):
            result[name] = "×".join(str(result.pop(k)) for k in keys)
    return result


def hubbard_row(fields):
    """Normalize recognized PW Hubbard rows for comparison, without publishing their contents."""
    code = fields[0].upper()
    if code == "V" and len(fields) == 6:
        labels, indices, strength = fields[1:3], fields[3:5], fields[5]
    elif code in ("U", "J0", "J", "B", "E2", "E3", "ALPHA") and len(fields) >= 3:
        labels, indices, strength = fields[1:2], fields[3:], fields[2]
        if indices and code not in ("U", "ALPHA"):
            return None
    else:
        return None
    if any("-" not in label for label in labels) or any(not i.isdigit() for i in indices):
        return None
    n = value(strength)
    if type(n) in (int, float):
        return [code, labels, indices, n]
    return None


def parse_input(text, *, scf=False):
    groups, cards = qe.namelists(text)
    result = params(groups)
    seen, unknown = set(), []
    i = 0
    while i < len(cards):
        line = cards[i][1]
        i += 1
        header = CARD.fullmatch(line)
        if not header:
            # A PH/EPW title is allowed. In a PW scan every unconsumed line needs review.
            if scf or "system" in groups:
                unknown.append(line.split())
            continue
        name = header[1].lower()
        if name in seen:
            unknown.append([name, "duplicate"])
        seen.add(name)
        kind = header[2].lower().strip().strip("{}()").strip()
        if name == "hubbard":
            rows = []
            while i < len(cards):
                row = hubbard_row(cards[i][1].split())
                if row is None:
                    break
                rows.append(row)
                i += 1
            if kind not in PROJECTORS or not rows:
                unknown.append(line.split())
            result[name] = signature([kind, rows])
            if kind in PROJECTORS:
                result["HUBBARD 投影"] = kind
            continue
        if name == "k_points":
            result["k_kind"] = kind
            if kind == "gamma":
                result["mesh"] = "1×1×1"
                continue
            fields = cards[i][1].split()
            i += 1
            if kind == "automatic":
                if (
                    len(fields) != 6
                    or any(int(k) < 1 for k in fields[:3])
                    or any(s not in ("0", "1") for s in fields[3:])
                ):
                    raise ValueError("自动网格不完整")
                result["mesh"] = "×".join(fields[:3])
                result["offset"] = " ".join(fields[3:])
                continue
            n = int(fields[0])
        else:
            n = int(result.get("ntyp" if name == "atomic_species" else "nat", 0))
            if name == "cell_parameters":
                n = 3
        if n < 1 or len(cards) < i + n:
            raise ValueError("卡片行数不符")
        raw = [row.split() for _, row in cards[i : i + n]]
        i += n
        if name == "atomic_species":
            result["pseudo_files"] = " · ".join(Path(r[-1]).name for r in raw)
        result[name] = kind + " " + signature([[value(x) for x in r] for r in raw])
    if unknown:
        result[UNPARSED] = signature(unknown)
    return result


def generated_parameters(text, incar):
    """Only the project's one-assignment-per-line INCAR / CONTROL format."""
    values = {}
    for row in text.splitlines():
        row = row.strip()
        if not row or row.startswith(("#", "!", "&", "/")):
            continue
        match = re.fullmatch(r"([\w(),:]+)\s*=\s*(.+)", row)
        if not match or match[1].lower() in values:
            raise ValueError("unrecognized or duplicate parameter")
        key, field = match[1].lower(), match[2]
        if key in ("ngrid(:)", "scell(:)"):
            values[key] = "×".join(part.strip() for part in field.split(","))
        elif incar or ("," not in field and key not in ("types", "elements")):
            values[key] = field
    return params({"settings": values})


def planned(card):
    out = params(card.get("groups", {}) if isinstance(card.get("groups"), dict) else {})
    if isinstance(card.get("tags"), dict):
        tags = {k: " ".join(map(str, v)) if isinstance(v, list) else v for k, v in card["tags"].items()}
        out.update(params({"incar": tags}))
    if card.get("stage") == "shengbte":
        for group, key in (("allocations", "ngrid(:)"), ("crystal", "scell(:)")):
            row = card.get("groups", {}).get(group, {})
            if isinstance(row, dict) and isinstance(row.get(key), list):
                out[key] = "×".join(map(str, row[key]))
    for section in ("epw", "inputph", "input"):
        if isinstance(card.get(section), dict):
            out.update(params({section: card[section]}))
    for k in ("mesh", "offset"):
        if isinstance(card.get(k), list):
            out[k] = ("×" if k == "mesh" else " ").join(map(str, card[k]))
    if isinstance(card.get("species"), list) and all(isinstance(x, list) and x for x in card["species"]):
        out["pseudo_files"] = " · ".join(Path(str(x[-1])).name for x in card["species"])
    return out


def parse_output(report):
    vals = report.get("values", {})
    out = {}
    for key in (
        "nat",
        "ntyp",
        "nbnd",
        "nk",
        "electrons",
        "volume_bohr3",
        "ecutwfc_Ry",
        "ecutrho_Ry",
        "xc",
        "pseudo_files",
        "nbndsub",
        "fsthick_eV",
        *MESH,
    ):
        if key not in vals:
            continue
        v = vals[key]
        name = key.removesuffix("_Ry").removesuffix("_eV")
        if key == "nk" and not isinstance(v, list):
            name = "实际 k 点数"
        if key == "pseudo_files":
            n = vals.get("ntyp")
            if type(n) is int and n > 0 and len(v) % n == 0 and v[:n] * (len(v) // n) == v:
                v = v[:n]
            v = " · ".join(Path(str(x)).name for x in v)
        elif isinstance(v, list):
            v = "×".join(map(str, v))
        out[name] = value(v) if name != "pseudo_files" else v
    if "ENCUT_eV" in vals:
        out["encut"] = value(vals["ENCUT_eV"])
    if report.get("version"):
        out["软件版本"] = safe_text(report["version"])
    return out


def extract(cat, folder):
    card = cat.optional(folder / "input/params.json", True)
    if not card:
        card = cat.optional(folder / "card.json", True)
    plan = planned(card)
    inputs = {}
    names = []
    sources = cat.glob(folder / "input", "*.in")
    if not sources and folder.parent.parent.name == "results":
        sources = cat.glob(folder / "remote_transfer/server_inputs", "*.in")
    for file in sources:
        if not re.fullmatch(r"[\w.-]+\.in", file.name):
            continue
        try:
            if file.name in ("INCAR.in", "CONTROL.in"):
                one = generated_parameters(cat.text(file), file.name == "INCAR.in")
            else:
                one = parse_input(cat.text(file))
            if one:
                names.append((file.name, one))
        except (ValueError, OSError, IndexError, TypeError):
            cat.warn(file, "输入格式未覆盖，保留原件链接")
    for name, item in names:
        prefix = name + " / " if len(names) > 1 else ""
        inputs.update({prefix + k: v for k, v in item.items()})
    pbs = cat.optional(folder / "input/batch.pbs")
    if not pbs:
        candidates = cat.glob(folder / "input", "*.pbs")
        if len(candidates) == 1:
            pbs = cat.optional(candidates[0])
    # Only one homogeneous PBS request can be converted into requested core-hours.
    pbs = "\n".join(s.strip() for s in pbs.splitlines() if s.strip().startswith("#PBS "))
    allocations = re.findall(r"\bnodes\s*=\s*([^\s,]+)", pbs)
    shape = re.fullmatch(r"([1-9]\d*):ppn=([1-9]\d*)", allocations[0]) if len(allocations) == 1 else None
    if shape and not re.search(r"\b(?:select|ncpus)\s*=", pbs):
        inputs["节点"], inputs["每节点核数"] = map(int, shape.groups())
    elif allocations:
        inputs["资源申请"] = "异构、重复或未识别，核时待核"
    for name, pattern in (
        ("时限", r"walltime=([0-9:]+)"),
        ("队列", r"#PBS\s+-q\s+([\w-]+)"),
    ):
        match = re.search(pattern, pbs)
        if match:
            inputs[name] = value(match[1])
    if isinstance(card.get("job"), dict):
        for k, label in (("queue", "队列"), ("walltime", "时限"), ("pools", "池数")):
            if k in card["job"]:
                plan[label] = value(card["job"][k])
    report = cat.optional(folder / "output/parsed.json", True)
    observed = parse_output(report)
    mismatch = []
    for key in sorted(plan.keys() | inputs.keys() | observed.keys()):
        items = [m[key] for m in (plan, inputs, observed) if key in m]
        if len(set(map(str, items))) > 1:
            mismatch.append(key)
    return {
        "plan": plan,
        "input": inputs,
        "observed": observed,
        "mismatch": mismatch,
        "program_end": report.get("end_marker") if isinstance(report.get("end_marker"), bool) else None,
        "stage": safe_text(card.get("stage") or report.get("stage", ""), 40),
    }
