import os, sys, tempfile, threading, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import App, handler, ThreadingHTTPServer
from playwright.sync_api import sync_playwright, expect
class Mock:
    def __init__(self):self.calls=[];self.gate=threading.Event()
    def models(self,key):return ["GigaChat/GigaChat-4-708B-A41"]
    def complete(self,key,model,messages):
        self.calls.append(messages);self.gate.wait(15);return "Ответ тестового провайдера. Это проверка раздельных чатов."
with tempfile.TemporaryDirectory() as d:
    p=Mock();app=App(Path(d)/"db",p);srv=ThreadingHTTPServer(("127.0.0.1",0),handler(app));threading.Thread(target=srv.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_EXECUTABLE") or None,headless=True,args=["--no-sandbox","--disable-dev-shm-usage"])
            page=browser.new_page(viewport={"width":1440,"height":920});errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
            page.goto(f"http://127.0.0.1:{srv.server_port}/")
            page.wait_for_selector('[data-node=empress]');expect(page.locator('body > header')).to_be_hidden();page.locator('[data-node=empress]').click(force=True);page.wait_for_selector('[data-agent=empress]')
            page.locator("#memory-toggle").click()
            page.locator("#memtext").fill("Личная запись императрицы")
            page.locator("#memsave").click();page.wait_for_selector(".memorycard")
            page.locator("[data-agent=maid]").click();expect(page.locator('#memlist')).to_contain_text('Память пока пуста')
            page.locator("#memtext").fill("Личная запись Мирай");page.locator("#memsave").click();page.wait_for_selector(".memorycard")
            page.locator("#settings").click();page.locator("#key").fill("test-key");page.locator("#connect").click();expect(page.locator('#model option')).to_have_count(2)
            page.locator("#model").select_option("GigaChat/GigaChat-4-708B-A41");expect(page.locator('#modelhint')).to_contain_text('Выбрано')
            page.locator('[data-close=settingsdialog]').click()
            page.locator("#question").fill("Привет, Мирай");page.locator("#prepare").click();expect(page.locator('#confirm')).to_be_enabled()
            page.locator("#includememory").check();expect(page.locator('#previewtext')).to_contain_text('Личная запись Мирай')
            assert "Личная запись императрицы" not in page.locator("#previewtext").inner_text()
            page.locator("#confirm").click()
            expect(page.locator('#status')).to_contain_text('готовит ответ')
            page.locator("#atlasnav").click()
            page.wait_for_selector(".graph-flow")
            assert "1 в работе" in page.locator("#graphstats").inner_text()
            p.gate.set()
            expect(page.locator('.graph-flow')).to_have_count(0)
            page.locator("[data-node=maid]").click(force=True);page.wait_for_selector(".message.assistant");assert len(p.calls)==1
            page.locator("[data-agent=empress]").click();expect(page.locator('#history')).to_contain_text('Начни разговор');assert page.locator(".message").count()==0
            page.locator("[data-agent=maid]").click();page.wait_for_selector(".message.assistant")
            page.locator('#atlasnav').click()
            expect(page.locator('[data-node="maid:work"]')).to_be_visible()
            page.locator('[data-node="maid:work"]').click(force=True);page.wait_for_selector('#inspectbody .inspectentry button')
            page.locator('#inspectbody .inspectentry button').first.click()
            page.wait_for_selector(".lessonform textarea")
            page.locator(".lessonform textarea").fill("Проверенный урок Мирай")
            page.locator(".lessonform button").click()
            expect(page.locator('#inspectbody')).to_contain_text('Проверенный урок Мирай')
            old_box=page.locator('#map').get_attribute('viewBox')
            page.locator("#map").focus();page.keyboard.press("+");assert page.locator('#map').get_attribute('viewBox')!=old_box
            page.keyboard.press("0");assert page.locator('#map').get_attribute('viewBox')==old_box
            page.screenshot(path=str(Path(os.getenv("TENKA_SCREENSHOT_DIR",d))/"Tenka-1.3-detail.png"),full_page=True)
            page.locator("#closeinspector").click()
            expect(page.locator("#inspector")).to_be_hidden()
            page.screenshot(path=str(Path(os.getenv("TENKA_SCREENSHOT_DIR",d))/"Tenka-1.3-desktop.png"),full_page=True)
            page.locator('[data-shortcut="maid:lessons"]').click(force=True)
            expect(page.locator('#inspectbody')).to_contain_text('Проверенный урок Мирай')
            page.locator("#closeinspector").click()
            page.locator('[data-node=maid]').click(force=True)
            expect(page.locator('#name')).to_have_text('Мирай')
            page.screenshot(path=str(Path(os.getenv("TENKA_SCREENSHOT_DIR",d))/"Tenka-1.3-chat.png"),full_page=True)
            page.locator("#atlasnav").click()
            expect(page.locator("body > header")).to_be_hidden();expect(page.locator(".atlasrail")).to_be_hidden();expect(page.locator("footer")).to_be_hidden();expect(page.locator("#inspector")).to_be_hidden()
            # Right-click empty space opens hidden, real preference controls.
            page.locator("#map").click(button="right",position={"x":30,"y":30})
            expect(page.locator("#ringdialog")).to_be_visible()
            page.locator('[data-palette="ruby"]').click()
            expect(page.locator('body')).to_have_attribute("data-map-palette","ruby")
            original=page.locator('[data-node]').count()
            assert page.locator('.empty-slot').count()>0
            assert page.locator('.empty-slot[data-node]').count()==0
            assert page.locator('[data-shortcut]').count()>=8
            assert page.locator('[data-shortcut][data-node]').count()==0
            page.locator('#ring-slots').uncheck()
            expect(page.locator('.empty-slot')).to_have_count(0)
            assert page.locator('[data-node]').count()==original
            page.locator('#ring-slots').check()
            for layout in ['circles','hex','network','grid','classic','sectors']:
                page.locator('[data-layout='+layout+']').click()
                assert page.locator('[data-node]').count()==original
            page.locator('#ringcollapse').click()
            assert page.locator('[data-node]').count()<original
            page.locator('#ringexpand').click()
            assert page.locator('[data-node]').count()==original
            page.locator('#ringsearch').fill('Проверенный урок')
            expect(page.locator('#ringmatches .match')).to_have_count(1)
            page.locator('#ringsearch').fill('')
            with page.expect_download() as downloaded:page.locator('#ringexport').click()
            export=downloaded.value; assert export.suggested_filename=='Tenka-map.png'; assert Path(export.path()).read_bytes().startswith(b'\x89PNG')
            page.locator('#ring-labels').uncheck()
            expect(page.locator('.queen-label')).to_have_count(0)
            page.locator('#ringclose').click()
            expect(page.locator("#ringdialog")).to_be_hidden()
            expect(page.locator('body')).to_have_attribute("data-map-palette","ocean")
            page.locator("#map").click(button="right",position={"x":30,"y":30})
            page.locator('[data-palette="ruby"]').click()
            page.locator('#ring-spacing').fill("110")
            page.locator('#ring-motion').fill("0")
            page.locator('#ringsave').click()
            expect(page.locator("#ringdialog")).to_be_hidden()
            assert app.map_settings()["palette"]=="ruby"
            assert app.map_settings()["spacing"]==110
            assert app.map_settings()["motion"]==0
            page.reload();expect(page.locator('body')).to_have_attribute("data-map-palette","ruby")
            expect(page.locator("body > header")).to_be_hidden()
            page.locator("#map").click(button="right",position={"x":30,"y":30})
            expect(page.locator('#ring-spacing')).to_have_value("110")
            page.screenshot(path=str(Path(os.getenv("TENKA_SCREENSHOT_DIR",d))/"Tenka-1.3-settings.png"),full_page=True)
            page.locator('#ringreset').click();page.screenshot(path=str(Path(os.getenv("TENKA_SCREENSHOT_DIR",d))/'Tenka-1.3-settings.png'),full_page=True);page.locator('#ringsave').click()
            expect(page.locator("#ringdialog")).to_be_hidden();assert app.map_settings()["palette"]=="ocean"
            page.set_viewport_size({"width":1920,"height":1080})
            page.screenshot(path=str(Path(os.getenv("TENKA_SCREENSHOT_DIR",d))/"Tenka-1.3-desktop.png"),full_page=True)
            page.set_viewport_size({"width":1024,"height":768})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not errors,errors
            browser.close()
        print("Browser: independent chats, local memories, preview, mock reply, atlas and learned result, settings persisted, desktop 1440/1920/1024 passed")
    finally:p.gate.set();srv.shutdown();srv.server_close()
