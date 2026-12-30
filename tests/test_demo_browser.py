"""Exercise the synthetic web demo and the local file-to-chart round trip."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def exercise():
    from playwright.sync_api import sync_playwright

    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as api:
        folder = Path(tmp)
        browser = api.chromium.launch(headless=True)
        page = browser.new_page(offline=True, reduced_motion="reduce")
        page.set_default_timeout(8000)
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.on("request", lambda req: errors.append(req.url) if req.url.startswith(("https:", "http:")) else None)
        demo = (ROOT / "docs/index.html").as_uri()
        page.goto(demo + "#modes")
        page.wait_for_selector("#crystal")
        assert "合成双原子晶胞" in page.locator("main").inner_text()
        assert page.locator("input[type=file]").count() == 0
        assert page.locator("nav button").count() == 4
        page.locator("nav [data-id=scans]").click()
        page.locator("#tol").fill("2")
        page.locator("[data-act=assess]").click()
        pane = page.locator("#scan-details").inner_text()
        assert all(s in pane for s in ["0.36", "1.26", "达到阈值"])
        page.locator("#tol").fill("0.1")
        page.locator("[data-act=assess]").click()
        assert "达到阈值" not in page.locator("#scan-details").inner_text()
        page.locator("nav [data-id=transport]").click()
        data = page.evaluate("""state.tables.find(t=>t.T===500&&t.direction==='xx'&&
                                 t.method==='EPW-IBTE'&&t.n===1e19).values""")
        assert abs(data["PF"] - 4) < 1e-10 and abs(data["zt"] - 1) < 1e-10
        assert page.evaluate("state.tables.some(t=>t.reasons.length && t.values.zt==null)")
        page.locator("nav [data-id=charts]").click()
        assert "演示 DOS" in page.locator("main").inner_text()
        for width in (320, 390, 768, 1180):
            page.set_viewport_size(dict(width=width, height=820))
            page.locator("[data-act=help]").click()
            assert "Synthetic demo" in page.locator("dialog").inner_text()
            page.keyboard.press("Escape")
            if width == 320:
                page.locator("#nav-open").click()
                page.locator("nav [data-id=transport]").click()
                assert "输运分析" in page.locator("main h1").inner_text()
            for key in ("modes", "scans", "charts", "transport", "jobs"):
                page.goto(demo+"#"+key)
                expected = key if key != "jobs" else "transport"
                page.wait_for_selector("nav .chosen[data-id="+expected+"]", state="attached")
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (width, key)
        page.set_viewport_size(dict(width=1280, height=880))
        args = ["-B", "-I", "-S", "-X", "utf8"]

        def run(*cmd):
            subprocess.run([sys.executable, *args, *cmd], check=True, cwd=ROOT, timeout=30, capture_output=True)

        source = folder / "inputs"
        source.mkdir()
        run("tools/trace.py", "examples/trace.txt", source / "transport.csv", "--material", "Synthetic",
            "--model", "M1", "--volume-a3", "100", "--positive-means", "p", "--carrier", "n",
            "--temperature", "500", "--tau-fs", "10", "--kl-conv", "1.2", "--verified-scalar")
        for name, directory in (("normalized", source), ("fixtures", "examples")):
            target = folder / (name+".html")
            run("tools/research.py", "--standalone", "--data", directory, "--out", target)
            page.goto(target.as_uri()+"#transport")
            assert page.evaluate("!state.demo && !DB.publicDemo && state.tables.length === 3")
            item = page.evaluate("state.tables.find(t=>t.T===500&&t.n===1e19)")
            assert not item["reasons"] and abs(item["values"]["zt"] - 1) < 1e-10
            for key, label in (("jobs", "作业查询"), ("monitor", "历史作业")):
                link = page.locator("#rail [data-id=" + key + "]")
                assert label in link.inner_text()
                link.click()
                assert label in page.locator("main h1").inner_text()
                if key == "jobs":
                    assert page.locator("#queue-table").count() == 1
                else:
                    assert page.locator("#queue-table").count() == 0
        browser.close()
        assert not errors, errors
    print("Synthetic demo OK")


class DemoBrowser(unittest.TestCase):
    def test_synthetic_browser(self):
        runner = os.environ.get("RESEARCH_BROWSER_PY")
        if runner and Path(runner).resolve() != Path(sys.executable).resolve():
            child = subprocess.run([runner, "-B", "-X", "utf8", str(Path(__file__).resolve()), "--exercise"],
                                   cwd=ROOT, capture_output=True, encoding="utf-8", timeout=120)
            self.assertEqual(child.returncode, 0, child.stdout + child.stderr)
            self.assertIn("Synthetic demo OK", child.stdout)
        elif importlib.util.find_spec("playwright"):
            exercise()
        else:
            self.skipTest("Optional browser check needs Playwright and Chromium")


if __name__ == "__main__":
    if "--exercise" in sys.argv:
        exercise()
    else:
        unittest.main()
