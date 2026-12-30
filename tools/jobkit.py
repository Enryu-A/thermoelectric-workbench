"""Prepare and verify input candidates locally. No scheduler, shell or network calls."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "tools"
from . import _inputs as core


def plan(raw):
    card = json.loads(raw, object_pairs_hook=core.unique)
    spec = core.STAGES[card["stage"]]
    name = spec["input"]
    data = core.make_input(card, spec)
    files = {
        name: data.encode("utf-8"),
        "params.json": (json.dumps(card, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode(),
    }
    reserved = {item.casefold() for item in (*files, "manifest.sha256", "payload.sha256")}
    seen = set()
    assets = card["assets"]
    core.need(isinstance(assets, dict), "assets 须为相对文件名到 SHA-256 的映射")
    for path, digest in assets.items():
        for part in path.split("/"):
            core.filename(part)
            core.need(not part.endswith("."), "依赖路径不能以点结尾")
        key = path.casefold()
        core.need(key not in seen and key.split("/")[0] not in reserved, "清单路径冲突")
        core.need(re.fullmatch(core.HEX, digest), f"核对 {path} 的 SHA-256")
        seen.add(key)
    for key in seen:
        parts = key.split("/")
        core.need(not any("/".join(parts[:i]) in seen for i in range(1, len(parts))), "依赖路径冲突")
    def manifest(entries):
        return "".join(f"{entries[k]}  {k}\n" for k in sorted(entries)).encode("utf-8")
    hashes = {k: core.sha(v) for k, v in files.items()}
    files["payload.sha256"] = manifest(hashes | assets)
    files["manifest.sha256"] = manifest(hashes | {"payload.sha256": core.sha(files["payload.sha256"])})
    return files, card


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("list").add_argument("--brief", action="store_true")
    actions.add_parser("show").add_argument("stage", choices=core.STAGES)
    blank = actions.add_parser("card", help="write a new JSON template")
    blank.add_argument("stage", choices=core.STAGES)
    blank.add_argument("output", type=Path)
    for command in ("build", "check"):
        p = actions.add_parser(command)
        p.add_argument("card", type=Path)
        p.add_argument("folder", type=Path)
        p.add_argument("--assets", type=Path, help="also check actual, separately supplied dependencies")
    a = parser.parse_args(argv)
    try:
        if a.action == "list":
            if a.brief:
                for stage, spec in core.STAGES.items():
                    print(f"{stage:16} {spec['exe']:12} {spec['input']}")
            else:
                print(json.dumps(core.STAGES, indent=2))
        elif a.action == "show":
            print(json.dumps({"stage": a.stage, **core.STAGES[a.stage]}, indent=2))
        elif a.action == "card":
            with a.output.open("x", encoding="utf-8", newline="\n") as out:
                json.dump(core.skeleton(a.stage), out, indent=2)
                out.write("\n")
        else:
            files, card = plan(a.card.read_text(encoding="utf-8-sig"))
            core.need(not a.folder.is_symlink() and a.folder.resolve() == a.folder.absolute(),
                      "请使用无链接、不含父级回跳的候选目录")
            created = []
            made_dir = False
            try:
                if a.action == "build":
                    a.folder.mkdir()
                    made_dir = True
                    for name, data in files.items():
                        target = a.folder / name
                        with target.open("xb") as out:
                            out.write(data)
                        created.append(target)
                core.need({p.name for p in a.folder.iterdir()} == files.keys(),
                          "候选目录文件清单改变。实际依赖请单独置于 --assets 指定的目录")
                result = core.verify(a.folder, files, card, a.assets)
            except Exception:
                if made_dir:
                    for target in created:
                        target.unlink(missing_ok=True)
                    try:
                        a.folder.rmdir()
                    except OSError:
                        pass
                raise
            print(json.dumps(result | {"submitted": False, "scientific_release": False},
                             ensure_ascii=False, indent=2))
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError,
            OverflowError, subprocess.CalledProcessError) as exc:
        print(f"Candidate check failed / 候选检查未通过 {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
