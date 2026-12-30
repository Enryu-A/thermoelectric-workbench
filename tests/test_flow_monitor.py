"""Synthetic scheduler records and HTTP boundaries. No SSH, queue or solver required."""
import json
from http.client import HTTPConnection
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.teflow import config, monitor, server
from tools.teflow.diagnostics import hints


PBS = """Job Id: 7.domain
    Job_Name = relax
    Job_Owner = test@node
    job_state = R
    resources_used.walltime = 00:12:10
    resources_used.mem = 900mb
    qtime = Wed Dec 30 09:00:00 2026
    Variable_List = PBS_O_WORKDIR=/scratch/test,SECRET=omit
Job Id: 8.domain
    Job_Name = other
    Job_Owner = other@node
    job_state = C
    Exit_status = 0
"""


class Jobs(unittest.TestCase):
    def test_no_shortened_site_config(self):
        import contextlib
        import io
        from tools.flow import parser
        for action in ("snapshot", "serve"):
            tail = ["out.json"] if action == "snapshot" else []
            with self.subTest(action=action), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                parser().parse_args([action, "--conf", "station.json", *tail])

    def test_torque_owner_filter_and_conflicts(self):
        row, = monitor.parse_pbs(PBS, "test").values()
        self.assertEqual((row["state"], row["workdir"], row["resources"]), ("running", "/scratch/test", "mem=900mb"))
        self.assertNotIn("omit", json.dumps(row))
        for field, state in (("C", "unknown"), ("C\n    Exit_status = 0", "completed"),
                             ("F\n    Exit_status = 137", "failed"),
                             ("F\n    comment = deleted by user", "cancelled"), ("H", "queued")):
            record = monitor.parse_pbs(PBS.replace("job_state = R", "job_state = " + field), "test")
            self.assertEqual(record["7.domain"]["state"], state)
        with self.assertRaises(monitor.QueryError):
            monitor.parse_pbs(PBS.replace("job_state = R", "job_state = R\n    job_state = C"), "test")

    def test_pbs_alias_absent_is_not_success(self):
        for discovery, first in (("qselect", "7.domain\n"), ("qstat", "Job ID …\n7.domain test work\n")):
            p = config.validate({"scheduler":"pbs","pbs_discovery": discovery,
                                 "jobs":[{"id":"7","stage":"relax"},{"id":"22"}]})
            requests = []
            def ask(argv):
                requests.append(argv)
                return "test\n" if argv[0] == "id" else first if "-u" in argv else PBS
            rows = monitor.snapshot(p, ask)["jobs"]
            self.assertEqual([r["state"] for r in rows], ["running","unknown"])
            self.assertEqual(rows[0]["stage"], "relax")
            self.assertEqual(requests, [["id","-un"],[discovery,"-u","test"],["qstat","-f","7.domain"]])

    def test_slurm_live_precedence_and_accounting(self):
        p = config.validate({"scheduler":"slurm","history":True})
        answers = {
            "id": "researcher",
            "squeue": "3|a|RUNNING|1:00|now|path with spaces|2\n8|b|PENDING|0:00|now|b|1",
            "sacct": "3|a|COMPLETED|1:01|today|old|2||0:0\n"
                     "4|b|CANCELLED by 7|1:01|today|b|2||0:15\n"
                     "5|n|COMPLETED|5:20|today|n|4||0:0\n"
                     "5.batch|batch|COMPLETED|5:20|today|n|4|300M|0:0\n"
                     "6|t|TIMEOUT|1:00|today|t|1||1:0\n7|x|COMPLETED|2:00|today|x|1||1:0"}
        data = monitor.snapshot(p, lambda a: answers[a[0]])
        rows = {r["id"]:r for r in data["jobs"]}
        self.assertEqual([rows[str(i)]["state"] for i in range(3,9)],
                         ["running","cancelled","completed","failed","failed","queued"])
        self.assertIn("300M",rows["5"]["resources"])
        self.assertEqual(rows["3"]["workdir"],"path with spaces")
        self.assertNotIn("5.batch",rows)
        def down(a):
            if a[0]=="sacct":
                raise monitor.QueryError("unavailable")
            return answers[a[0]]
        self.assertEqual(monitor.snapshot(p, down)["notes"],["unavailable"])

    def test_read_only_ssh_quoting(self):
        with self.assertRaises(ValueError):
            config.validate({"scheduler":"pbs","ssh_host":"-bad"})
        with self.assertRaises(ValueError):
            config.validate({"commands":{"qstat":"other"}})
        p = config.validate({"scheduler":"slurm","ssh_host":"example"})
        with patch.object(subprocess,"run",return_value=subprocess.CompletedProcess([],0,b"ok")) as run:
            self.assertEqual(monitor.query(p,["tail","-c","100","--","/dir/a b"]), "ok")
            cmd, = run.call_args.args
            self.assertIn("StrictHostKeyChecking=yes", cmd)
            self.assertIn("BatchMode=yes", cmd)
            self.assertEqual(cmd[-1], "tail -c 100 -- '/dir/a b'")
            with self.assertRaises(ValueError):
                monitor.query(p, ["submit"])
            self.assertEqual(run.call_count, 1)

    def test_progress_markers_and_redaction(self):
        a = hints("Program EPW v.5.4.1\niteration # 8\nJOB DONE.\n", "epw-ibte")
        self.assertFalse(a["end_marker"])
        self.assertIsNone(a["progress"])
        b = hints("Program PWSCF v.7\nJOB DONE.\nProgram PWSCF v.7\n"
                  "Completed 3 of 5 steps\nError in routine test\nTOKEN=omit", "scf")
        self.assertEqual(b["progress"], {"completed":3,"total":5})
        self.assertFalse(b["end_marker"] or b["scientific_release"])
        self.assertIn("Error in routine test", b["errors"])
        self.assertNotIn("omit", json.dumps(b))
        self.assertTrue(hints("Total program execution\nEPW : 2s CPU 3s WALL", "epw-serta")["end_marker"])

    def test_local_profile_and_unknown_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            config.write_json(path/"x.json", {"jobs":[{"id":"one","stage":"scf","log":"out.txt"},{"id":"two","log":"missing"}]})
            (path/"out.txt").write_text("iteration # 12\n", encoding="utf-8")
            result = monitor.snapshot(config.load(path/"x.json"))
            self.assertIn("iteration",result["jobs"][0]["log"]["last_step"])
            self.assertEqual(result["jobs"][0]["state"], "unknown")
            self.assertEqual(result["notes"], ["two · log unavailable"])

    def test_localhost_bound_service_and_fixed_post(self):
        calls=[]
        def collect(p):
            calls.append(1)
            return monitor.snapshot(p)
        httpd, url = server.create(config.validate({"environment":{"EXAMPLE":"must-not-appear"}}), collect=collect)
        parsed=urlsplit(url)
        self.assertEqual(parsed.hostname,"127.0.0.1")
        thread=Thread(target=httpd.serve_forever,daemon=True)
        thread.start()
        try:
            def get(method,path,headers=None):
                client=HTTPConnection(parsed.hostname,parsed.port,timeout=5)
                client.request(method,path,headers=headers or {})
                response=client.getresponse()
                data=response.read()
                client.close()
                return response.status,data
            root=parsed.path
            status,body=get("GET",root)
            self.assertEqual(status,200)
            self.assertIn(b"connect-src 'self'",body)
            self.assertNotIn(b"must-not-appear",body)
            self.assertEqual(get("GET",root+"jobs")[0],404)
            self.assertEqual(get("GET",root,{"Host":"external.invalid"})[0],404)
            self.assertEqual(get("POST",root+"jobs")[0],403)
            h={"Origin":"http://"+parsed.netloc,"X-Workbench-Read":"jobs"}
            self.assertEqual(get("POST",root+"jobs?path=x",h)[0],403)
            status,body=get("POST",root+"jobs",h)
            self.assertEqual(status,200)
            self.assertEqual(json.loads(body)["jobs"],[])
            self.assertEqual(len(calls),1)
        finally:
            httpd.shutdown()
            httpd.server_close()
            thread.join()


if __name__ == "__main__":
    unittest.main()
