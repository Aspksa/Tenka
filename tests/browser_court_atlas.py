"""Desktop atlas regression using actual persisted task metadata; no live cloud."""
import os,sys,tempfile,threading,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import App,handler,ThreadingHTTPServer
from playwright.sync_api import sync_playwright,expect

with tempfile.TemporaryDirectory() as d:
    app=App(Path(d)/"db")
    app.save_memory("maid","Личная тайна: секретное содержание")
    srv=ThreadingHTTPServer(("127.0.0.1",0),handler(app))
    threading.Thread(target=srv.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE") or None,headless=True,args=["--no-sandbox","--disable-dev-shm-usage"])
            page=browser.new_page(viewport={"width":1440,"height":920},reduced_motion="reduce")
            errors=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.goto(f"http://127.0.0.1:{srv.server_port}/")
            expect(page.locator('[data-node="empress"]')).to_be_visible()
            # Capture only stable core geometry, not dynamic record nodes.
            geometry=lambda:page.locator('[data-node]').evaluate_all("(nodes)=>nodes.filter(n=>!n.dataset.node.includes(':')).map(n=>[n.dataset.node,n.querySelector('circle')?.outerHTML])")
            before=geometry()
            # Simulate records persisted by two independently running workers.
            now=int(time.time())
            with app.db() as conn:
                for id in ["route-A-private","route-B-private"]:
                    conn.execute("INSERT INTO court_runs(id,model,question,status,created) VALUES(?, 'mock','Секретное поручение','pending',?)",(id,now))
                    conn.execute("INSERT INTO requests(id,agent,model,question,status) VALUES(?,'empress','mock','Секретное поручение','pending')",(id,))
                    conn.execute("INSERT INTO requests(id,agent,model,question,status) VALUES(?,'maid','mock','Секретное поручение','pending')",(id+":maid",))
                    conn.execute("INSERT INTO court_steps(run_id,ordinal,agent,request_id,status) VALUES(?,1,'maid',?,'pending')",(id,id+":maid"))
            paths=page.locator(".graph-link[data-route=court][data-task-id]")
            expect(paths).to_have_count(2,timeout=10000)
            attrs=paths.evaluate_all("(p)=>p.map(n=>[n.dataset.taskId,n.getAttribute('d'),n.getAttribute('stroke'),n.getAttribute('opacity')])")
            assert len({x[0] for x in attrs})==2 and len({x[1] for x in attrs})==2
            assert len({x[2] for x in attrs})==2 and all(float(x[3])>0 for x in attrs)
            assert before==geometry(),"core geometry changed"
            assert "Секретное поручение" not in page.locator("#map").evaluate("n=>n.outerHTML")
            assert "секретное содержание" not in page.locator("#map").evaluate("n=>n.outerHTML")
            expect(page.locator('#graphstats')).to_contain_text("2 в работе")
            assert page.locator('.graph-flow[data-task-id]').evaluate_all("(p)=>p.every(n=>getComputedStyle(n).animationName==='none')")
            page.screenshot(path=str(Path(os.getenv("TENKA_SCREENSHOT_DIR",d))/"Tenka-2.0-atlas.png"))
            page.locator('[data-node="maid"]').click(button='right',force=True)
            expect(page.locator("#inspectbody")).to_contain_text("Поручение №")
            assert "Секретное поручение" not in page.locator("#inspectbody").inner_text()
            # Mark real results finished, then verify routes disappear as state changes.
            with app.db() as conn:
                conn.execute("UPDATE court_runs SET status='complete'")
                conn.execute("UPDATE court_steps SET status='complete'")
                conn.execute("UPDATE requests SET status='complete'")
            expect(paths).to_have_count(0,timeout=10000)
            app.save_lesson("maid","route-A-private:maid","helped","Подтверждённый результат")
            expect(page.locator(".atlas-growth-summary")).to_contain_text("2 завершено · 1 оценено",timeout=10000)
            expect(page.locator(".atlas-outcome-summary")).to_have_text("1 помогло · 0 не помогло")
            assert page.locator("progress.atlas-growth-completed").evaluate("(p)=>p.value===2&&p.max===2")
            assert page.locator("progress.atlas-growth-evaluated").evaluate("(p)=>p.value===1&&p.max===2")
            app.save_court_knowledge("Тестовый факт","Согласовано","owner","Автор проверил",["maid"])
            page.locator("details.atlas-growth-details").filter(has_text="Связи с источниками").locator("summary").click()
            expect(page.locator(".atlas-evidence-list")).to_contain_text("Подтверждение хозяина → Тестовый факт")
            expect(page.locator(".atlas-evidence-list")).to_contain_text("Тестовый факт →")
            page.screenshot(path=str(Path(os.getenv("TENKA_SCREENSHOT_DIR",d))/"Tenka-2.0-growth.png"))
            assert not errors,errors
            browser.close()
        print("Court atlas: independent persisted routes, distinct curves/colors, unchanged core geometry, private labels, reduced-motion and real status disappearance passed")
    finally:
        srv.shutdown();srv.server_close()
