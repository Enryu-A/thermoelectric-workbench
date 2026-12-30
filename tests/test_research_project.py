"""Read-only task and schedule snapshot checks. Fixtures are synthetic."""

import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from research_lab import parameters, project
from research_lab.site import build
from research_lab.sources import Catalog, digest, is_allowed, json_data, manifest, safe_text, within


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not isinstance(data, str):
        data = json.dumps(data, ensure_ascii=False)
    path.write_text(data, encoding="utf-8", newline="\n")
    return path


def dataset(root):
    task = root / "Z" / "method" / "run-1"
    put(root / "00_科研总览.md", "台账快照 · 2020-01-02T01:00:00+08:00")
    put(task / "TASK.md", "# 研究")
    put(task / "STATUS.md", "987.example 已退出 Exit_status=0")
    put(
        task / "03_计算/01_当前/README.md",
        "台账快照 · 2020-01-03T01:00:00+08:00\n"
        "| [987.example](../../steps/01_scf/try-001/RUN.md) | running | test |  |\n"
        "| [991.example](../../steps/02_plot/try-001/RUN.md) | failed | test | 收到异常 |\n",
    )
    run, second = task / "steps/01_scf/try-001", task / "steps/02_plot/try-001"
    put(run / "RUN.md", "SCF 样本\n读取最小合成数据。")
    put(run / "input/params.json", {"groups": {"system": {"ecutwfc": 50}}})
    put(run / "input/scf.in", "&SYSTEM\n ecutwfc=55.0d0\n/\nK_POINTS automatic\n 4 4 4 0 0 0\n")
    put(run / "input/batch.pbs", "#PBS -l nodes=2:ppn=8\n#PBS -l walltime=02:00:00")
    put(run / "output/parsed.json", {"end_marker": True, "values": {"ecutwfc_Ry": 55}})
    put(run / "terminal.json", {"job": "987.example", "reported_exit": 0})
    put(
        run / "resources.txt",
        "resources_used.cput=06:00:00\nresources_used.walltime=01:30:00\n"
        "resources_used.mem=2048kb\nExit_status=0\n" * 2,
    )
    put(second / "RUN.md", "结果失败 · BUG-007\n[SCF](../../01_scf/try-001/RUN.md)")
    put(second / "output/work/engine.out", "ok\nError in routine some detail\nMPI_ABORT\n")
    put(root / "01_问题中心/1_故障/README.md", "- [BUG-007](BUG-007.md) · 标题 · 已记")
    put(root / "01_问题中心/1_故障/BUG-007.md", "证据")
    return task, run, second


class ProjectTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.task, self.run, self.second = dataset(self.root)

    def test_stage_and_exit_are_separate(self):
        before = {p: p.stat().st_mtime_ns for p in self.root.rglob("*")}
        d = build(self.root)
        self.assertEqual(before, {p: p.stat().st_mtime_ns for p in self.root.rglob("*")})
        self.assertFalse(d["release"])
        t = d["tasks"][0]
        a, b = t["runs"]
        self.assertEqual((a["state"], a["exit"], a["params"]["program_end"]), ("running", 0, True))
        self.assertEqual(a["params"]["mismatch"], ["ecutwfc"])
        self.assertEqual(a["params"]["input"]["mesh"], "4×4×4")
        self.assertTrue(any("终态" in x["text"] for x in t["alerts"]))
        self.assertTrue(any("总览" in x["text"] for x in t["alerts"]))
        self.assertEqual(b["links"], [a["key"]])
        self.assertEqual(b["issue_ids"], ["BUG-007"])
        self.assertEqual(d["problems"][0]["name"], "标题")
        self.assertEqual(b["error"]["line"], 2)
        self.assertNotIn("some detail", b["error"]["marker"])

    def test_accounting_is_per_job(self):
        r = build(self.root)["tasks"][0]["runs"][0]
        u = r["usage"]
        self.assertEqual(
            [u[k] for k in ["cpu_h", "wall_s", "mem_mib", "repeated", "allocated_h"]], [6, 5400, 2, 1, 24]
        )
        self.assertIn("problem", project.resources("walltime=1\nwalltime=2"))

    def test_analysis_requires_a_consistent_attempt(self):
        ledger = self.task / "03_计算/01_当前/README.md"
        text = ledger.read_text(encoding="utf-8")
        put(self.run / "input/params.json", {"groups": {"system": {"ecutwfc": 55}}})
        for state, exit_code, receipt, allowed in [
            ("technical", 0, 0, True),
            ("accepted", 0, 0, True),
            ("failed", 1, 1, False),
            ("rejected", 0, 0, False),
            ("running", 0, 0, False),
            ("scientific", 1, 1, False),
            ("accepted", 0, 1, False),
            ("invalidated", 0, 0, False),
        ]:
            with self.subTest(state=state, code=exit_code, receipt=receipt):
                put(ledger, text.replace("running", state))
                put(self.run / "terminal.json", {"job": "987.example", "reported_exit": exit_code})
                put(self.run / "resources.txt", f"Exit_status={receipt}\n")
                r = build(self.root)["tasks"][0]["runs"][0]
                self.assertEqual(not r["analysis_block"], allowed)
        self.assertIn("problem", project.resources("walltime=08:60:72"))
        self.assertIn("problem", project.resources("mem=1XB"))
        self.assertNotIn("allocated_h", project.resources("walltime=600"))
        self.assertIsNone(project.resources(""))
        put(self.run / "resources.txt", "Exit_status=10\nwalltime=60")
        r = build(self.root)["tasks"][0]["runs"][0]
        self.assertIsNone(r["exit"])
        self.assertIn("冲突", r["usage"]["problem"])

    def test_no_implicit_nodes_and_snapshot_timezones(self):
        put(self.run / "input/batch.pbs", "#PBS -l nodes=2:ppn=4+1:ppn=16\necho nodes=2:ppn=2")
        self.assertNotIn("allocated_h", build(self.root)["tasks"][0]["runs"][0]["usage"])
        put(self.run / "input/batch.pbs", "echo nodes=2:ppn=4\n")
        self.assertNotIn("allocated_h", build(self.root)["tasks"][0]["runs"][0]["usage"])
        self.assertEqual(
            project.snapshot_time("台账快照 · 2026-01-01T00:00:00Z"),
            project.snapshot_time("台账快照 · 2026-01-01T08:00:00+08:00"),
        )
        self.assertFalse(project.snapshot_time("台账快照 · 2026-15-01T03:00:00Z"))

    def test_shared_ledger_entry_and_job_conflict(self):
        put(self.run / "queued.json", {"job": "9876.example"})
        r = build(self.root)["tasks"][0]["runs"][0]
        self.assertEqual(r["job"], "")
        self.assertIn("problem", r["usage"])
        self.assertIsNone(r["exit"])

    def test_cross_task_duplicate(self):
        dataset(self.root / "archive")
        second = self.root / "X/other/job"
        put(second / "TASK.md", "task")
        put(second / "steps/01/try-001/RUN.md", "a")
        put(second / "steps/01/try-001/terminal.json", {"job": "987.example", "reported_exit": 0})
        put(second / "steps/01/try-001/resources.txt", "walltime=500")
        d = build(self.root)
        self.assertEqual(len(d["tasks"]), 2)
        self.assertTrue(all("跨任务" in t["runs"][0]["usage"]["problem"] for t in d["tasks"]))

    def test_changed_file_propagates(self):
        original = self.run / "input/scf.in"
        put(
            self.run / "inputs.tsv",
            f"scf.in\t{original.stat().st_size}\t{digest(original.read_bytes())}\n",
        )
        a, b = build(self.root)["tasks"][0]["runs"]
        self.assertEqual(a["checks"][0]["check"], "一致")
        self.assertFalse(a["stale"] or b["stale"])
        put(original, original.read_text(encoding="utf-8").replace("55", "66"))
        a, b = build(self.root)["tasks"][0]["runs"]
        self.assertEqual(a["checks"][0]["check"], "摘要变化")
        self.assertTrue(a["stale"] and b["stale"])

    def test_invalidated_propagates_and_does_not_reapprove(self):
        file = self.task / "03_计算/01_当前/README.md"
        put(file, file.read_text(encoding="utf-8").replace("running", "invalidated"))
        a, b = build(self.root)["tasks"][0]["runs"]
        self.assertEqual(a["state"], "invalidated")
        self.assertTrue(a["stale"] and b["stale"])

    def test_manifest_root_attempt_and_nested_result(self):
        files = [
            self.root / "Z/sources/x.dat",
            self.run / "results/pt2/output/scf.json",
            self.task / "results/a/try-002/README.md",
        ]
        for p in files:
            put(p, "ok")
        h = hashlib.sha256(b"ok").hexdigest()
        src = put(
            self.run / "outputs.tsv",
            "\n".join(
                s + "\t2\t" + h
                for s in [
                    "Z/sources/x.dat",
                    "results/pt2/output/scf.json",
                    "results/a/try-002/README.md",
                    "../outside",
                    "POTCAR",
                    "no.txt",
                ]
            ),
        )
        self.assertEqual(
            [r["check"] for r in manifest(Catalog(self.root), src, self.task, self.run)],
            ["一致"] * 3 + ["未定位"],
        )
        sums = put(
            self.run / "outputs/SHA256SUMS.txt",
            h + "  results/pt2/output/scf.json\n" + h + "  ../unsafe\n",
        )
        cat = Catalog(self.root)
        self.assertEqual([r["check"] for r in manifest(cat, sums, self.task, self.run)], ["一致"])
        self.assertTrue(cat.issues)

    def test_no_backup_secrets_or_symlinks(self):
        for name in [
            "../t",
            "abc/def",
            r"a\b",
            ".git",
            "POTCAR.any",
            "s.upf",
            "auth.json",
            "passwords.csv",
            "id_rsa",
        ]:
            self.assertFalse(is_allowed(name))
        for path in [
            self.run / "input/POTCAR",
            self.root / ".backup/X/Y/TASK.md",
            self.run / "output/secrets.log",
        ]:
            put(path, "sensitive-fixture")
        self.assertFalse(within(self.root, self.run / "input/POTCAR"))
        sensitive = "password=MASKFIXTURE user=MASKFIXTURE"
        self.assertNotIn("MASKFIXTURE", safe_text(sensitive))
        try:
            os.symlink(self.run / "input/scf.in", self.run / "input/alias.in")
        except OSError:
            pass
        cat = Catalog(self.root)
        self.assertFalse(cat.valid(self.run / "input/alias.in"))
        content = json.dumps(build(self.root))
        self.assertNotIn("sensitive-fixture", content)
        self.assertNotIn("alias.in", content)

    def test_strict_json_and_norm(self):
        for text in ['{"n":1,"n":2}', '{"v":NaN}']:
            with self.assertRaises(ValueError):
                json_data(text)
        p = parameters.parse_input(
            "&inputepw\n nkf1=20, nkf2=20, nkf3=15, ep_coupling=.true., degaussw=1D-2\n/\n"
        )
        self.assertEqual((p["nkf"], p["ep_coupling"], p["degaussw"]), ("20×20×15", True, 0.01))
        self.assertEqual(project.error_hint("Fatal: MPI_ABORT")["type"], "并行异常")
        self.assertEqual(project.seconds("01:00:05"), 3605)


if __name__ == "__main__":
    unittest.main()
