"""Optional local Chromium smoke tests. No server, outbound requests or scientific data."""

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from research_lab.site import build, write_html
from test_research_phonon import xml, flvec
from test_research_project import dataset, put


def exercise():
    from playwright.sync_api import sync_playwright

    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        root = Path(tmp)
        task, run, other = dataset(root / "project")
        put(other / "terminal.json", {"job": "991.example", "reported_exit": 1})
        put(
            other / "output/transport.csv",
            "material,model,series,T_K,carrier,direction,basis,n_cm3,method,kL_method,S_uVK,sigma_Sm,ke_open_WmK,kL_WmK,status,evidence\n"
            "Si,m1,a,300,n,xx,cart,1e19,EPW,CONV,-100,100000,1,2,ok,row1\n",
        )
        put(run / "output/work/x.dyn1.xml", xml(q="0 0 0"))
        put(run / "output/work/x.dyn2.xml", xml())
        extra = root / "extra"
        put(extra / "v.dyn1.xml", xml())
        put(extra / "test.modes", flvec() + flvec("0 0 0"))
        put(extra / "b.gnu", "0 -1\n1 -2\n1 0\n2 -1\n\n0 1\n1 3\n1 4\n2 2\n")
        put(
            extra / "plots.json",
            {
                "plots": [
                    {
                        "kind": "bands",
                        "file": "b.gnu",
                        "zero_eV": 0,
                        "reference": "VBM",
                        "break_before": [3],
                        "ticks": [[1, "Γ"], [2, "X"], [3, "M"], [4, "R"]],
                    },
                    {
                        "kind": "flvec",
                        "file": "test.modes",
                        "structure": "v.dyn1.xml",
                        "same_structure_confirmed": True,
                    },
                ]
            },
        )
        dest = root / "index.html"
        write_html(dest, build(root / "project", extra))
        browser = pw.chromium.launch(headless=True)
        page = browser.new_page(
            viewport={"width": 1366, "height": 910}, accept_downloads=True, reduced_motion="reduce"
        )
        page.set_default_timeout(6000)
        errors = []
        remote = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
        page.on(
            "request", lambda r: remote.append(r.url) if r.url.startswith(("http:", "https:")) else None
        )
        page.goto(dest.as_uri())
        loc = page.locator

        def click(act, idx=None):
            query = f'[data-act="{act}"]' + (f'[data-id="{idx}"]' if idx is not None else "")
            loc(query).first.click()

        def go(key):
            click("go", key)
            page.wait_for_function("(s)=>state.page===s", arg=key)
            assert loc("h1").count(), (key, errors)

        def save(action, key, timeout=7000):
            with page.expect_download(timeout=timeout) as d:
                click(action, key)
            target = root / d.value.suggested_filename
            d.value.save_as(target)
            assert target.stat().st_size > 0
            return target

        def upload(file):
            loc("#files").set_input_files(str(file))
            loc("#dialog[open]").wait_for()
            assert "已读取" in loc("#dialog").inner_text(), loc("#dialog").inner_text()
            click("lastBatch")
            loc("#dialog[open]").wait_for(state="detached")

        for key in [
            "runs",
            "diff",
            "monitor",
            "modes",
            "charts",
            "scans",
            "transport",
            "cost",
            "sources",
            "home",
        ]:
            go(key)
        assert "2" in loc(".metric").nth(1).inner_text()
        go("transport")
        assert page.evaluate("state.tables.length===1 && state.tables[0].values.sigma===100000")
        assert page.evaluate(
            "state.tables[0].reasons.some(r=>r.includes('退出')) && !Physics.optima(state.tables).length"
        )
        click("trTab", "opt")
        assert "无可比的 ZT" in loc("#tr-content").inner_text()
        # A failed linked run cannot be promoted by a CSV containing a successful row.
        guarded = page.evaluate("""() => {
           const t=DB.tasks[0],r=t.runs.find(s=>s.state==='failed')
           const evidence=[]
           for (const name of ['scans','mass','valleys']){
             try{
                loadTabular({name:name+'.csv',body:sample(name).map(row=>row.join(',')).join('\\n'),
                    task:t.key,run:r.key,manual:true,refs:[]})
                evidence.push(name==='scans'&&DB.scans.every(s=>s.partial&&Physics.assess(s,'mu',100).stable==null))
             }catch(e){evidence.push(name!=='scans'&&e.message.includes('退出'))}
           }
           actions.clearImported()
           return evidence
        }""")
        assert guarded == [True, True, True]
        go("runs")
        loc("#runList-search").fill("987.example")
        assert loc("tbody tr").count() == 1
        click("run")
        assert "终态" in loc("#dialog").inner_text()
        click("close")
        go("diff")
        assert loc("#diffList-table tbody tr").count() > 0
        click("swap")
        go("cost")
        click("costTab", "fault")
        assert "Error in routine" in loc("#content").inner_text()
        go("sources")
        loc("#fileList-search").fill("scf.in")
        click("source")
        assert loc("#dialog a").get_attribute("href").startswith("file:")
        click("close")

        go("charts")
        assert "X | M" in loc("#main-plot").inner_text()
        assert page.evaluate("rendered.get('main-plot').c.breaks[0]") == 2
        svg = save("plotExport", "main-plot|SVG")
        meta = ET.parse(svg).getroot().find("{http://www.w3.org/2000/svg}metadata")
        assert json.loads(meta.text)["break_before"] == [3]
        png = save("plotExport", "main-plot|PNG")
        assert png.read_bytes().startswith(b"\x89PNG")
        assert "break_before" in save("plotExport", "main-plot|CSV").read_text(encoding="utf-8-sig")
        assert (
            len(json.loads(save("plotExport", "main-plot|来源").read_text(encoding="utf8"))["sources"])
            == 2
        )
        loc("#figure-select").select_option(label="插值 flvec · test.modes")
        point = page.evaluate("""() => {
           const p=rendered.get('main-plot').plot,b=document.querySelector('#main-plot svg').getBoundingClientRect()
           return [b.x+p.X(0)*b.width/p.width,b.y+p.Y(1)*b.height/p.height]
        }""")
        page.mouse.click(*point)
        loc("#crystal").wait_for()
        assert page.evaluate("state.branch===2 && state.q===0 && getMode().m.kind==='插值 flvec'")
        loc("#mode-set").select_option("0")
        loc("#q-select").select_option("1")
        assert page.evaluate("getMode().model.atoms.length") == 1
        click("matchQ")
        assert page.evaluate("getMode().model.atoms.length") == 8
        canvas = loc("#crystal")
        canvas.hover()
        before = page.evaluate("motion.zoom")
        page.mouse.wheel(0, -180)
        page.wait_for_function("(z)=>motion.zoom>z", arg=before)
        camera = page.evaluate("motion.yaw")
        b = canvas.bounding_box()
        page.mouse.down()
        page.mouse.move(b["x"] + b["width"] * 0.8, b["y"] + 125)
        page.mouse.up()
        assert page.evaluate("motion.yaw") != camera
        click("weight", "m")
        assert "考虑" in loc("#content").inner_text()
        click("compareMode")
        assert loc("canvas").count() == 2
        click("compareMode")
        click("play")
        page.wait_for_function("()=>motion.phase>0.2")
        click("play")
        assert not page.evaluate("motion.playing")
        loc("#phase").fill("0")
        assert save("saveMode", "png").read_bytes().startswith(b"\x89PNG")
        xyz = save("saveMode", "plus").read_text(encoding="utf8")
        assert xyz.startswith("8\nLattice=") and "diagnostic=T" in xyz
        assert json.loads(save("saveMode", "json").read_text(encoding="utf8"))["mode"] == 1
        if page.evaluate("!!window.MediaRecorder && MediaRecorder.isTypeSupported('video/webm')"):
            assert save("saveMode", "clip", 14000).read_bytes()[:4] == bytes.fromhex("1a45dfa3")
            print("WebM OK")

        go("scans")
        click("sample")
        loc("#tol").fill("2")
        click("assess")
        assert "达到阈值" in loc("#scan-details").inner_text()
        go("transport")
        for tab in ["opt", "compare", "scatter", "fits", "valleys", "values"]:
            click("trTab", tab)
            if tab == "valleys":
                loc("#valley-window").fill("20")
                click("valleys")
                assert "总重数 4" in loc("#content").inner_text()
            if tab == "fits":
                assert "斜率标准误" in loc("#content").inner_text()
        click("import")
        click("clearImported")
        assert page.evaluate(
            "state.tables.length===1 && state.tables[0].reasons.length && !state.demo && !state.batches.some(b=>b.manual)"
        )
        # Direct links to two different imports must show the selected file, not a previous table.
        channel_header = "T_K,tau_e_fs,tau_h_fs\n"
        for name, value in [("first.csv", 12), ("second.csv", 34)]:
            upload(put(root / name, channel_header + f"300,{value},25\n"))
            assert page.evaluate("state.filteredRows.map(r=>r.file)") == [name, name]
            assert page.evaluate("state.filteredRows[0].values.tau") == value
        click("import")
        click("clearImported")
        blocked = page.evaluate("""() => {
          const t=DB.tasks[0], r=t.runs[0], old=r.stale
          try {
            r.stale=true
            loadTabular({name:'mass.csv',body:sample('mass').map(row=>row.join(',')).join('\\n'),
              task:t.key,run:r.key,refs:[]})
            return false
          } catch(e) {return e.message.includes('关联来源已变化')}
          finally {r.stale=old}
        }""")
        assert blocked and page.evaluate("state.fits.length===0")
        header = "scan,axis,level,planned,metric,unit,value,T_K,carrier,method,direction,n_cm3,model,status,evidence\n"

        def row(n):
            return f"run,q,{n},1|2|3,mu,cm2/Vs,{100 + n * 0.01},300,n,IBTE,xx,1e18,m,ok,f{n}\n"

        upload(put(root / "t1.csv", header + row(1) + row(2)))
        loc("#tol").fill(".1")
        click("assess")
        assert "缺档" in loc("#content").inner_text()
        upload(put(root / "t2.csv", header + row(3)))
        assert "达到阈值" in loc("#content").inner_text()
        assert page.evaluate("DB.scans.length===1 && DB.scans[0].refs.length===2")
        upload(
            put(
                root / "monitor.json",
                {
                    "source": "local-log",
                    "checked_at": "2025-01-01T00:00:00Z",
                    "action": "review",
                    "message": "<em>安全展示</em>",
                    "qe": {"stage": "ibte", "errors": [0.3, 0.2]},
                    "scientific_release": False,
                },
            )
        )
        assert "<em>安全展示</em>" in loc("#content").inner_text()
        assert not loc("#content em").count()

        page.set_viewport_size({"width": 390, "height": 844})
        for key in [
            "home",
            "runs",
            "diff",
            "monitor",
            "modes",
            "charts",
            "scans",
            "transport",
            "cost",
            "sources",
        ]:
            click("menu")
            go(key)
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), key
        assert not errors, errors
        assert not remote, remote
        browser.close()
        print("Browser cases OK")


class BrowserTests(unittest.TestCase):
    def test_offline_interaction(self):
        """The portable plugin itself has no browser automation dependency."""
        runner = os.environ.get("RESEARCH_BROWSER_PY")
        if runner and Path(runner).resolve() != Path(sys.executable).resolve():
            p = subprocess.run(
                [runner, "-B", "-X", "utf8", str(Path(__file__).resolve()), "--exercise"],
                cwd=ROOT,
                encoding="utf8",
                errors="replace",
                capture_output=True,
                timeout=160,
            )
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertIn("Browser cases OK", p.stdout)
        elif importlib.util.find_spec("playwright"):
            exercise()
        else:
            self.skipTest("可选界面测试需本机 Playwright 与 Chromium，或指定 RESEARCH_BROWSER_PY")


if __name__ == "__main__":
    if "--exercise" in sys.argv:
        exercise()
    else:
        unittest.main()
