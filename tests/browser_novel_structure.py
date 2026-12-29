"""Desktop volumes, scenes, draft-canon candidates and next chapter planning."""
import os,sys,tempfile,threading
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import App,handler,ThreadingHTTPServer
from playwright.sync_api import sync_playwright,expect
class Mock:
    def __init__(self):self.calls=[]
    def models(self,key):return ["mock"]
    def complete(self,*args):self.calls.append(args);raise AssertionError("Unexpected call")
with tempfile.TemporaryDirectory() as d:
    p=Mock();app=App(Path(d)/"db",p);n=app.create_novel("Империя лисиц","Антон попал в императорский дворец.")
    id=n["novel"]["id"];part=n["parts"][0]["id"]
    srv=ThreadingHTTPServer(("127.0.0.1",0),handler(app));threading.Thread(target=srv.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE") or None,headless=True,args=["--no-sandbox","--disable-dev-shm-usage"])
            page=browser.new_page(viewport={"width":1440,"height":920});errors=[];page.on("pageerror",lambda e: errors.append(str(e)));page.on("dialog",lambda x:x.accept())
            page.goto(f"http://127.0.0.1:{srv.server_port}/")
            page.locator('[data-node=writer]').click();page.locator('#open-novel-chat').click();expect(page.locator('#novel-name')).to_have_text('Империя лисиц')
            page.locator('#novel-volumes-wrap summary').click();page.locator('#novel-volume-new').click()
            page.locator('#volume-title').fill('Небесный двор');page.locator('#volume-start').fill('1');page.locator('#volume-end').fill('20');page.locator('#novel-volume-form button[type=submit]').click()
            expect(page.locator('.volume-label')).to_have_text('Том · Небесный двор')
            page.locator('#part-title').fill('Встреча в саду')
            page.locator('#part-body').fill('Антон открыл дверь. Мирай встретила его.\n\n***\n\nЮкина улыбнулась и подала письмо.')
            expect(page.locator('#scene-index-heading')).to_have_text('Сцены части · 2')
            page.locator('#scene-index-wrap summary').click();expect(page.locator('#scene-index .novel-scene')).to_have_count(2)
            page.locator('#scene-index .novel-scene').last.click()
            page.locator('#part-facts-settings summary').click();page.locator('#extract-candidates').click()
            expect(page.locator('#candidate-list')).to_contain_text('Антон')
            expect(page.get_by_role('button',name='В черновик канона').first).to_be_visible()
            page.get_by_role('button',name='В черновик канона').first.click()
            expect(page.locator('#part-facts')).to_have_value(__import__('re').compile('Цитата'))
            assert app.novel_state(id)["canon"]==[]
            page.screenshot(path=str(Path(os.getenv('TENKA_SCREENSHOT_DIR',d))/'Tenka-1.3-candidates.png'),full_page=True)
            page.locator('#part-summary').fill('Антон встретил Мирай и получил письмо Юкины.')
            expect(page.locator('#part-save-state')).to_have_text('Сохранено локально',timeout=8000)
            page.locator('#novel-accept').click();expect(page.locator('#part-state')).to_have_text('Принято')
            assert app.novel_state(id)["canon"]
            # Author adds an actual source-backed open hook and then creates a local plan.
            app.life_save(id,"hook",{"title":"Письмо Юкины","detail":"Неизвестно, что находится в письме","kind":"secret","opened_part_id":part,"target_chapter":2})
            page.locator('#chapter-plan-tools summary').click()
            page.locator('#chapter-plan-button').click();expect(page.locator('#chapter-plan-result')).to_contain_text('Письмо Юкины')
            page.screenshot(path=str(Path(os.getenv('TENKA_SCREENSHOT_DIR',d))/'Tenka-1.3-plan.png'),full_page=True)
            page.get_by_role('button',name='Внести план в черновик').click()
            expect(page.locator('#novel-kicker')).to_have_text('ГЛАВА 2 / ЧАСТЬ 1')
            expect(page.locator('#part-intent')).to_have_value(__import__('re').compile('Письмо Юкины'))
            expect(page.locator('.volume-label')).to_have_text('Том · Небесный двор')
            with page.expect_download() as downloaded:page.locator('#novel-export').click()
            txt=Path(downloaded.value.path()).read_text(encoding="utf-8")
            assert '## Том · Небесный двор' in txt and '***' in txt
            assert not p.calls and not errors,errors
            browser.close()
        print('Structure browser: volume ranges, scenes, candidate transfer only to draft, accepted canon, source-based hook plan, export passed')
    finally:srv.shutdown();srv.server_close()
