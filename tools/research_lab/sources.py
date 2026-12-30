"""Local evidence catalogue. Only known formats and anchored, immutable references."""

from __future__ import annotations

from datetime import datetime
from fnmatch import fnmatchcase
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from stat import S_ISDIR, S_ISLNK, S_ISREG

MAX_TEXT = 16 * 1024 * 1024
HASH_LIMIT = 32 * 1024 * 1024
SHA = re.compile(r"[a-fA-F0-9]{64}")
DENY = {
    "potcar",
    "id_rsa",
    "id_ed25519",
    "auth.json",
    "plugin.local.json",
    "writer.local.md",
    "credentials",
    "secrets",
    "tokens",
    "private",
}
LINK_EXT = {
    ".md",
    ".tsv",
    ".csv",
    ".json",
    ".txt",
    ".out",
    ".log",
    ".err",
    ".in",
    ".outcar",
    ".xml",
    ".dat",
    ".gnu",
    ".gp",
    ".freq",
    ".modes",
    ".dos",
    ".eig",
    ".wout",
    ".trace",
    ".sha256",
    ".png",
    ".jpg",
    ".jpeg",
    ".pdf",
}
NO_SCAN = {
    ".git",
    ".backup",
    ".tmp_logs",
    "versions",
    "drafts",
    "archive",
    "node_modules",
    "backups",
    "__pycache__",
}


def stamp(epoch):
    return datetime.fromtimestamp(epoch).astimezone().isoformat(timespec="seconds")


def digest(raw):
    return sha256(raw).hexdigest()


def is_allowed(name):
    n = name.casefold()
    return (
        n not in DENY | NO_SCAN
        and not n.startswith((".", "potcar", "backup-", "_archive"))
        and not any(x in n for x in ("credential", "password", "secret", "private_key"))
        and not n.endswith((".key", ".pem", ".pfx", ".upf", ".bak", ".raw"))
        and not re.search(r'[:*?"<>|\\/\x00-\x1f]', name)
    )


def within(root, path):
    """Reject path traversal, reparse points (including junctions) and special names."""
    if not path.is_absolute() or not path.is_relative_to(root):
        return False
    here = root
    for part in path.relative_to(root).parts:
        if not is_allowed(part) or part.rstrip(". ") != part:
            return False
        here = here / part
        try:
            st = here.lstat()
            if here.is_symlink() or getattr(st, "st_file_attributes", 0) & 1024:
                return False
        except FileNotFoundError:
            return False
        except OSError:
            return False
    return True


def stable_bytes(path, limit=MAX_TEXT):
    stat = path.stat()
    if not S_ISREG(stat.st_mode) or stat.st_size > limit:
        raise ValueError("文件不是普通文件或超出读取上限")
    with path.open("rb") as stream:
        data = stream.read(stat.st_size + 1)
    after = path.stat()
    if (
        len(data) != stat.st_size
        or stat.st_size != after.st_size
        or stat.st_mtime_ns != after.st_mtime_ns
        or stat.st_ino != after.st_ino
    ):
        raise ValueError("文件仍在变化")
    return data


def safe_text(text, size=170):
    """Avoid putting full commands, identifiers or machine paths in an offline report."""
    text = re.sub(r"\[([^\]]*)\]\([^)]+\)", r"\1", str(text))
    text = re.sub(r"(?i)(?:[a-z]:[/\\]|[/~]home/|~/|https?://)\S+", "〔路径〕", text)
    text = re.sub(r"\b[a-fA-F0-9]{24,}\b", "〔摘要〕", text)
    text = re.sub(
        r"(?i)\b(?:key|token|secret|user|owner|password|actor|api_key)\s*[:=]\s*\S+", "〔已省略〕", text
    )
    return " ".join(text.replace("**", "").replace(chr(96), "").strip("# -\t").split())[:size]


def json_data(text):
    def reject(_):
        raise ValueError("非有限 JSON 值")

    def unique(items):
        data = dict(items)
        if len(data) != len(items):
            raise ValueError("JSON 键重复")
        return data

    return json.loads(text, parse_constant=reject, object_pairs_hook=unique)


class Catalog:
    def __init__(self, root):
        self.root = Path(root).resolve(strict=True)
        if not self.root.is_dir():
            raise ValueError("需要科研根目录")
        self.files = []
        self.issues = []
        self._ids = {}
        self._stats = {self.root: self.root.stat()}
        self._dirs = {}

    def children(self, folder):
        if folder not in self._dirs:
            if not self.valid(folder) or not S_ISDIR(self._stats[folder].st_mode):
                return ()
            items = []
            try:
                with os.scandir(folder) as entries:
                    for entry in entries:
                        if not is_allowed(entry.name) or entry.name.rstrip(". ") != entry.name:
                            continue
                        info = entry.stat(follow_symlinks=False)
                        if S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 1024:
                            continue
                        if S_ISREG(info.st_mode) or S_ISDIR(info.st_mode):
                            p = folder / entry.name
                            self._stats[p] = info
                            items.append(p)
            except OSError:
                self.warn(folder, "目录清单不完整")
            self._dirs[folder] = sorted(items)
        return self._dirs[folder]

    def valid(self, path):
        if path not in self._stats:
            if not path.is_relative_to(self.root) or not is_allowed(path.name):
                return False
            self.children(path.parent)
        return path in self._stats

    def isfile(self, path):
        return self.valid(path) and S_ISREG(self._stats[path].st_mode)

    def size(self, path):
        return self._stats[path].st_size

    def name(self, path):
        return path.relative_to(self.root).as_posix()

    def glob(self, folder, pattern):
        if not self.valid(folder):
            return []
        # Patterns are literals chosen by the caller. Never follow a junction during descent.
        entries = [folder]
        for part in pattern.split("/"):
            next_entries = []
            for entry in entries:
                next_entries.extend(p for p in self.children(entry) if fnmatchcase(p.name, part))
            entries = next_entries
        return sorted(entries)

    def walk(self, folder):
        if not self.valid(folder):
            return
        for path in self.children(folder):
            if self.isfile(path):
                yield path
            else:
                yield from self.walk(path)

    def warn(self, path, why):
        row = {
            "path": self.name(path) if path.is_relative_to(self.root) else "范围外",
            "reason": safe_text(why),
        }
        if row not in self.issues:
            self.issues.append(row)

    def ref(self, path, raw=None):
        if not self.isfile(path):
            return None
        if path not in self._ids:
            s = self._stats[path]
            self._ids[path] = len(self.files)
            self.files.append(
                {
                    "path": self.name(path),
                    "size": s.st_size,
                    "modified": stamp(s.st_mtime),
                    "open": path.suffix.lower() in LINK_EXT,
                }
            )
        index = self._ids[path]
        if raw is not None:
            h = digest(raw)
            item = self.files[index]
            if item.setdefault("sha256", h) != h:
                item["conflict"] = True
                raise ValueError("读取期间证据发生变化")
        return index

    def text(self, path, limit=MAX_TEXT):
        if not self.valid(path):
            return ""
        raw = stable_bytes(path, limit)
        self.ref(path, raw)
        if b"\0" in raw:
            raise ValueError("预期文本却读取了二进制内容")
        return raw.decode("utf-8-sig")

    def optional(self, path, as_json=False):
        try:
            s = self.text(path)
            if not as_json:
                return s
            value = json_data(s) if s else {}
            if not isinstance(value, dict):
                raise ValueError("需要 JSON 对象")
            return value
        except (OSError, ValueError, RecursionError):
            self.warn(path, "读取或格式核查失败")
            return {} if as_json else ""

    def verify(self, path, wanted, size=None):
        if not SHA.fullmatch(wanted):
            return "摘要无效"
        if not self.isfile(path):
            return "未定位"
        try:
            entry = self.files[self.ref(path)]
            if size is not None and size != entry["size"]:
                status = "长度变化"
            elif entry["size"] > HASH_LIMIT:
                return "大文件未核"
            else:
                if "sha256" not in entry:
                    self.ref(path, stable_bytes(path, HASH_LIMIT))
                if entry["sha256"] == wanted.lower() and not entry.get("conflict"):
                    return "一致"
                status = "摘要变化"
            entry["conflict"] = True
            self.warn(path, status + "，请回查下游图表")
            return status
        except (OSError, ValueError):
            self.warn(path, "核对时文件不可用")
            return "未核实"


def manifest(catalog, manifest_path, task, attempt):
    """Read the project's TSV source/outputs conventions, never guess by basename."""
    rows = []
    for raw in catalog.optional(manifest_path).splitlines():
        if manifest_path.name.casefold() == "sha256sums.txt":
            m = re.fullmatch(r"([A-Fa-f0-9]{64}) [ *](.+)", raw)
            if m and all(is_allowed(p) and p.rstrip(". ") == p for p in m[2].split("/")):
                file = attempt / m[2]
                rows.append(
                    {
                        "path": catalog.name(file),
                        "sha256": m[1].lower(),
                        "check": catalog.verify(file, m[1]),
                        "source": catalog.ref(file),
                        "manifest": catalog.ref(manifest_path),
                    }
                )
            elif raw.strip() and not raw.startswith("#"):
                catalog.warn(manifest_path, "含格式不明或受限条目，仅核验安全相对路径")
            continue
        parts = raw.strip().split("\t")
        if len(parts) < 2 or not SHA.fullmatch(parts[-1]):
            continue
        rel, expected = parts[0].replace("\\", "/"), parts[-1].lower()
        size = int(parts[-2]) if len(parts) >= 3 and parts[-2].isdigit() and len(parts[-2]) < 18 else None
        if not all(is_allowed(p) and p for p in rel.split("/")):
            continue
        material = catalog.name(task).split("/", 1)[0]
        if rel.startswith(("_checks/", material + "/")):
            base = catalog.root
        elif re.match(r"^results/pt[0-9]+/output/", rel):
            base = attempt
        elif rel.startswith(("steps/", "runs/", "results/")):
            base = task
        elif rel.startswith(("input/", "output/", "figures/", "scripts/")):
            base = attempt
        else:
            base = attempt / ("input" if manifest_path.name.startswith("input") else "output")
            if not catalog.valid(base / rel) and catalog.valid(attempt / rel):
                base = attempt
        file = base / rel
        check = catalog.verify(file, expected, size)
        rows.append(
            {
                "path": catalog.name(file),
                "sha256": expected,
                "check": check,
                "source": catalog.ref(file),
                "manifest": catalog.ref(manifest_path),
            }
        )
    return rows
