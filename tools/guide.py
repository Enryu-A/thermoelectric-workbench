"""按节查阅项目内热电手册，不加载历史记录或外部资料。"""
import argparse
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1] / ".dsh/skills/thermoelectric"
DOCS = {p.stem: p for p in sorted((ROOT / "references").glob("*.md"))}
DOCS["scripts"] = ROOT / "scripts/README.md"
HEADING = re.compile(r"^(#{2,4})\s+§?(\d+[a-z]?(?:\.\d+[a-z]?)*)\.?(?:\s|$)")
SCRIPT = re.compile(r"^### 2\.\d+ \x60([A-Za-z0-9_.-]+)\x60")


def sections(lines):
    """Return exact section keys, level, first line and optional script alias."""
    fence = None
    for index, line in enumerate(lines):
        marker = re.match(r"^ {0,3}(\x60{3,}|~{3,})", line)
        if marker:
            if not fence:
                fence = marker[1]
            elif line.strip().rstrip(fence[0]) == "" and len(marker[1]) >= len(fence):
                fence = None
        if not fence:
            heading = HEADING.match(line)
            if heading:
                script = SCRIPT.match(line)
                yield heading[2], len(heading[1]), index, script[1] if script else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("doc", nargs="?", choices=DOCS)
    parser.add_argument("section", nargs="?", help="节号或 scripts 手册中的脚本名")
    parser.add_argument("--find", metavar="关键词", help="查包含原文的章节，忽略大小写")
    args = parser.parse_args()
    if not args.doc:
        if args.find is not None:
            parser.error("请指定手册")
        for key, path in DOCS.items():
            with path.open(encoding="utf-8") as f:
                print(f"{key:22} {f.readline().lstrip('# ').strip()}")
        return
    lines = DOCS[args.doc].read_text(encoding="utf-8").splitlines()
    headings = list(sections(lines))
    if args.find is not None:
        if args.section or not args.find.strip():
            parser.error("--find 需要非空关键词，不能与节号同用")
        matches = 0
        for n, (_, _, start, _) in enumerate(headings):
            stop = headings[n+1][2] if n+1 < len(headings) else len(lines)
            if any(args.find.casefold() in line.casefold() for line in lines[start:stop]):
                print(lines[start].lstrip("# "))
                matches += 1
        if not matches:
            parser.error("没有匹配章节")
    elif not args.section:
        for _, _, start, _ in headings:
            print(lines[start].lstrip("# "))
    else:
        matches = [row for row in headings if args.section in (row[0], row[3])]
        if len(matches) != 1:
            parser.error("节号或脚本名不唯一或不存在，请查手册目录")
        _, level, start, _ = matches[0]
        end = next((i for _, depth, i, _ in headings if i > start and depth <= level), len(lines))
        print("\n".join(lines[start:end]).rstrip())


if __name__ == "__main__":
    main()
