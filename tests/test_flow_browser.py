"""Browser smoke test for the loopback monitor and offline pages using synthetic data only."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Thread
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.research_lab.site import build, write_html
from tools.teflow import config, monitor, server


def exercise():
    from playwright.sync_api import sync_playwright, expect

    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as api:
        temp = Path(tmp)
        logfile = temp / "test.log"
        logfile.write_text("Program PWSCF v.7\nCompleted 2 of 5 steps\n"
                           "Error in routine synthetic\n<em>visible as text</em>\n", encoding="utf-8")
        profile = config.load(jobs=[{"id":"model-1","log":str(logfile),"stage":"scf","name":"<b>unsafe</b>"}])
        snap = monitor.snapshot(profile)
        data = build()
        write_html(temp/"original.html",data)
        config.write_json(temp/"current.jobs.json",snap)
        browser = api.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width":1280,"height":850})
        page.set_default_timeout(6000)
        errors, remote = [], []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on("request", lambda req: remote.append(req.url) if req.url.startswith(("https:","http:"))
                and not req.url.startswith("http://127.0.0.1:") else None)
        page.goto((temp/"original.html").as_uri()+"#jobs")
        expect(page.locator("#queue-table")).to_contain_text("连接本机查询服务")
        page.locator("#queue-file").set_input_files(str(temp/"current.jobs.json"))
        expect(page.locator("#queue-table")).to_contain_text("已完成 2 / 5")
        assert not page.locator("#queue-table b").count()
        page.locator("[data-act=queueDetail]").click()
        expect(page.locator("#dialog")).to_contain_text("Error in routine synthetic")
        assert not page.locator("#dialog em").count()
        page.keyboard.press("Escape")
        page.locator("#queue-search").fill("not-present")
        expect(page.locator("#queue-table")).to_contain_text("没有匹配")
        page.locator("#rail [data-id=workflow]").click()
        assert page.locator(".te-list button").count()==27
        page.locator(".te-list [data-id=epw-ibte]").click()
        expect(page.locator("#stage-detail")).to_contain_text("epw-coarse")
        with page.expect_download() as dl:
            page.locator("[data-act=flowDownload]").click()
        dl.value.save_as(temp/"card.json")
        assert config.read_json(temp/"card.json")["stage"]=="epw-ibte"
        page.set_viewport_size({"width":390,"height":820})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        calls = []
        def observed(p):
            calls.append(True)
            return monitor.snapshot(p)
        httpd,url=server.create(profile,collect=observed)
        thread=Thread(target=httpd.serve_forever,daemon=True)
        thread.start()
        try:
            page.goto(url+"#jobs")
            expect(page.locator("#queue-table")).to_contain_text("已完成 2 / 5")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            # Fast-forward browser timers, with the service rate limiter accounted for separately.
            page.wait_for_timeout(2050)
            logfile.write_text("Program PWSCF v.7\niteration # 8\nJOB DONE.\n",encoding="utf-8")
            page.locator("[data-act=queueRefresh]").click()
            expect(page.locator("#queue-table")).to_contain_text("有收尾标记")
            assert "2 / 5" not in page.locator("#queue-table").inner_text()
            page.clock.install()
            page.locator("#queue-rate").select_option("15")
            logfile.write_text("Error in routine synthetic\n",encoding="utf-8")
            page.wait_for_timeout(2050)
            page.clock.fast_forward(15100)
            expect(page.locator("#queue-table")).to_contain_text("有报错")
            assert len(calls)==3, calls
            page.locator("#queue-rate").select_option("0")
            page.clock.fast_forward(20000)
            assert len(calls)==3, calls
            assert not errors and not remote, (errors,remote)
        finally:
            browser.close()
            httpd.shutdown()
            httpd.server_close()
            thread.join()
        print("Workflow browser OK")


class BrowserTests(unittest.TestCase):
    def test_monitor_and_stage_browser(self):
        runner = os.getenv("RESEARCH_BROWSER_PY")
        if runner and Path(runner).resolve()!=Path(sys.executable).resolve():
            r = subprocess.run([runner,"-B","-X","utf8",str(Path(__file__).resolve()),"--exercise"],
                               capture_output=True,encoding="utf-8",timeout=60)
            self.assertEqual(r.returncode,0,r.stdout+r.stderr)
            self.assertIn("Workflow browser OK",r.stdout)
        elif importlib.util.find_spec("playwright"):
            exercise()
        else:
            self.skipTest("Optional Playwright test requires RESEARCH_BROWSER_PY")


if __name__ == "__main__":
    if "--exercise" in sys.argv:
        exercise()
    else:
        unittest.main()
