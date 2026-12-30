"""Generate the public demonstration from a fixed synthetic fixture, never a user snapshot."""
import argparse
import hashlib
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.research_lab.site import build, write_html
from tools.research_lab.phonon import parse_xml

FIXTURE = ROOT / "examples/demo.dyn1.xml"
EXPECTED = "7bd2c3900acee62075fa0f5a320e969a4acc130cead4ad8681889a6bf57ee5eb"


def demo():
    raw = FIXTURE.read_bytes()
    if FIXTURE.resolve() != FIXTURE or hashlib.sha256(raw).hexdigest() != EXPECTED:
        raise ValueError("Synthetic fixture was changed. Do not publish user data.")
    structure, point = parse_xml(raw.decode("utf-8"))
    data = build()
    data.update(publicDemo=True, created="", files=[{
        "path": FIXTURE.name, "manual": True, "sha256": EXPECTED, "bytes": len(raw),
        "open": False, "note": "synthetic fixture",
    }], modes=[{
        "task": "", "run": "", "name": "合成双原子晶胞 · Synthetic",
        "kind": "DFPT 原始网格", "structure": structure,
        "points": [dict(point, index=1, source=0)],
    }])
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new .html file in an existing directory")
    target = parser.parse_args().output
    if target.suffix.lower() != ".html":
        parser.error("Use a new .html file.")
    write_html(target, demo())
