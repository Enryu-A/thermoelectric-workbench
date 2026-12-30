"""QE 工具共用的只读输入、数值和 Fortran namelist 子集。"""
import hashlib
import json
import math
from pathlib import Path
import re
import sys

NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eEdD][+-]?\d+)?"
TRUE = {".true.", ".t.", "t"}
FALSE = {".false.", ".f.", "f"}


def check_dos_header(header, *, legacy_spin=False):
    """Check each column declaration independently. Comments cannot override an axis."""
    if not header.strip():
        return  # Historical numeric-only tables require a separately verified eV convention.
    plain = header.lower()
    if re.search(r"\bik\b|\bhartree\b|\b(?:ry(?:dberg)?|ha|[fpnuµμmkgt]ev)\b", plain.replace("_", " ")):
        raise ValueError("DOS 需要非 k 分辨的 eV 能量轴")
    axis = r"(?:e\s*[-−]\s*e_?f|energy|e)(?![a-z0-9])"
    unit = r"(?:\(\s*ev\s*\)|\[\s*ev\s*\]|ev)(?=\s|$)"
    found = False
    for raw in plain.splitlines():
        line = raw.lstrip("# \t")
        if re.search(r"\bstates?\s*/\s*(?!\s*ev\b)", line):
            raise ValueError("DOS 态密度列要求 states/eV")
        match = re.match(axis, line)
        if match:
            tail = line[match.end():].lstrip(" \t_:/")
            if legacy_spin and re.match(r"[lp]?dos[\s_-]*(?:up|down|dw)\b", tail):
                found = True
                continue
            if not re.match(unit, tail):
                raise ValueError("DOS 首列能量必须是 eV")
            found = True
        elif re.match(unit + r"(?:\s+[lp]?dos(?:\b|up|dw|down)|\s*$)", line):
            found = True
        elif re.search(r"(?:^|\s)[lp]?dos(?:\b|up|down|dw)", line):
            raise ValueError("DOS 首列需要明确 eV 单位")
    if not found:
        raise ValueError("DOS 首列能量必须是 eV")


def q2r_files(fildyn, assets, folder=None):
    """QE writes stem0 plus stem1.xml ... stemN.xml for fildyn='stem.xml'."""
    if not isinstance(fildyn, str) or not fildyn.strip():
        raise ValueError("q2r 需要 fildyn 文件前缀")
    xml = fildyn.endswith(".xml")
    stem, suffix = (fildyn[:-4], ".xml") if xml else (fildyn, "")
    base = stem + "0"
    if not stem or base not in assets:
        raise ValueError("q2r 缺少网格索引 " + base)
    if folder is None:
        return
    with (folder / base).open(encoding="utf-8-sig") as stream:
        grid, count = stream.readline().split(), stream.readline().split()
    if (len(grid) != 3 or not all(v.isdigit() and int(v) > 0 for v in grid)
            or len(count) != 1 or not count[0].isdigit()
            or not 0 < int(count[0]) <= math.prod(map(int, grid))):
        raise ValueError("q2r 动力学矩阵索引头无效")
    total = int(count[0])
    if total > len(assets) - 1:
        raise ValueError("q2r 缺少动力学矩阵文件，请核对不可约 q 点数")
    for i in range(1, total + 1):
        required = f"{stem}{i}{suffix}"
        if required not in assets:
            raise ValueError("q2r 缺少动力学矩阵 " + required)


def read(path, *, qe_md5=False):
    """对同一份字节计算摘要和解码，读时变化则拒绝。"""
    path = Path(path)
    before = path.stat()
    if not path.is_file():
        raise ValueError(f"{path.name} 不是普通文件")
    raw = path.read_bytes()
    after = path.stat()
    if (before.st_size != len(raw) or after.st_size != len(raw)
            or before.st_mtime_ns != after.st_mtime_ns or before.st_ino != after.st_ino):
        raise ValueError(f"{path.name} 正在变化，请用稳定副本")
    if not raw.strip() or b"\0" in raw:
        raise ValueError(f"{path.name} 为空或不是文本")
    info = {"file": path.name, "sha256": hashlib.sha256(raw).hexdigest()}
    if qe_md5:
        # 仅用于与 pw.x 打印的历史指纹逐字节对照，来源仍由 SHA-256 标识。
        info["md5"] = hashlib.md5(raw, usedforsecurity=False).hexdigest()
    return raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n"), info


def number(value):
    if not re.fullmatch(NUMBER, str(value)):
        raise ValueError(f"无效实数 {str(value)[:48]}")
    n = float(str(value).lower().replace("d", "e"))
    if not math.isfinite(n):
        raise ValueError("需要有限实数")
    return n


def positive(value):
    n = number(value)
    if n <= 0:
        raise ValueError("需要正数")
    return n


def integer(value, minimum=1):
    if not re.fullmatch(r"[+-]?\d+", str(value)) or int(value) < minimum:
        raise ValueError(f"需要整数且不小于 {minimum}，收到 {str(value)[:48]}")
    return int(value)


def flag(value):
    if value.lower() not in TRUE | FALSE:
        raise ValueError(f"无效逻辑值 {value}")
    return value.lower() in TRUE


def run(main):
    """0 仅代表所选机械检查通过，1 证据不满足，2 无法解析。"""
    try:
        result = main()
        print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
        return 0 if result["ok"] else 1
    except (ValueError, OSError, ArithmeticError) as exc:
        detail = (f"{Path(exc.filename).name if exc.filename else ''} {exc.strerror}"
                  if isinstance(exc, OSError) else str(exc))
        print(json.dumps({"ok": False, "error": detail}, ensure_ascii=False), file=sys.stderr)
        return 2


def mask(text):
    """把引号及内容分开处理。引号内的 !、/、=、逗号不会成为分隔符。"""
    masked = list(text)
    quote = None
    i = 0
    while i < len(text):
        char = text[i]
        if quote:
            masked[i] = "_"
            if char == quote:
                if text[i + 1:i + 2] == quote:
                    i += 1
                    masked[i] = "_"
                else:
                    quote = None
        elif char in "'\"":
            quote = char
            masked[i] = "_"
        elif char == "!":
            return "".join(masked[:i])
        i += 1
    if quote:
        raise ValueError("输入存在未闭合引号或跨行字符串")
    return "".join(masked)


def unquote(value):
    if value[:1] in ("'", '"'):
        q = value[0]
        if not re.fullmatch(q + "(?:[^" + q + "]|" + q + q + ")*" + q, value):
            raise ValueError("字符串字段格式错误")
        return value[1:-1].replace(q + q, q)
    return value


def assignments(lines, group):
    # 保留数组型字段的值，由相应检查器进一步核实类型。
    raw = " ".join(lines)
    pattern = r"(?<!\S)([a-zA-Z]\w*(?:\([\d ,:]+\))?)\s*="
    text = mask(raw).replace(",", " ")
    # 索引中允许逗号。取键名时保留原始索引。
    hits = list(re.finditer(pattern, text))
    if raw[:hits[0].start() if hits else None].strip(" ,\t"):
        raise ValueError(f"&{group} 存在无法识别的字段")
    params = {}
    for i, match in enumerate(hits):
        key = re.sub(r"\s+", "", raw[match.start(1):match.end(1)]).lower()
        stop = hits[i + 1].start() if i + 1 < len(hits) else len(raw)
        value = raw[match.end():stop].strip(" \t,")
        if not value or key in params or "=" in mask(value):
            raise ValueError(f"&{group} 的 {key} 重复、缺值或赋值不完整")
        params[key] = value
    return params


def namelists(text):
    """返回命名段及其余带行号的卡片行。接受 ph.x / epw.x 的标题。"""
    groups, cards, buf = {}, [], []
    group = None
    for line_no, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith(("!", "#")):
            continue
        line = line[:len(mask(line))].strip()
        if line.startswith("&"):
            start = re.match(r"&(\w+)\b", line)
            if group or not start:
                raise ValueError(f"第 {line_no} 行命名段错误，检查上一段的 /")
            group = start[1].lower()
            if group in groups:
                raise ValueError(f"重复的 &{group}")
            line = line[start.end():].strip()
        if group:
            end = mask(line).find("/")
            if end < 0:
                buf.append(line)
                continue
            if line[end + 1:].strip():
                raise ValueError(f"第 {line_no} 行 / 后有多余内容")
            buf.append(line[:end])
            groups[group] = assignments(buf, group)
            group, buf = None, []
        elif line:
            cards.append((line_no, line))
    if group:
        raise ValueError(f"&{group} 缺少结束符 /")
    return groups, cards


def group_from(path, key):
    text, source = read(path)
    groups, _ = namelists(text)
    if set(groups) != {key}:
        raise ValueError(f"{source['file']} 应包含独立的 &{key}")
    return {k: unquote(v) for k, v in groups[key].items()}, source
