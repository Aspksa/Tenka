import os, sys, tempfile, threading, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import App, handler, ThreadingHTTPServer
from playwright.sync_api import sync_playwright
class Mock:
    def __init__(self):self.calls=[]
    def models(self,key):return ["GigaChat/GigaChat-4-708B-A41"]
    def complete(self,key,model,messages):
        self.calls.append(messages);return "Ответ тестового провайдера. Это проверка раздельных чатов."
with tempfile.TemporaryDirectory() as d:
    p=Mock();app=App(Path(d)/"db",p);srv=ThreadingHTTPServer(("127.0.0.1",0),handler(app));threading.Thread(target=srv.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_EXECUTABLE") or None,headless=True,args=["--no-sandbox","--disable-dev-shm-usage"])
            page=browser.new_page(viewport={"width":1440,"height":920});errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
            page.goto(f"http://127.0.0.1:{srv.server_port}/")
            page.wait_for_selector('[data-agent=empress]')
            page.locator("#memtext").fill("Личная запись императрицы")
            page.locator("#memsave").click();page.wait_for_selector(".memorycard")
            page.locator("[data-agent=maid]").click();page.wait_for_function("document.querySelector('#memlist').textContent.includes('Память пока пуста')")
            page.locator("#memtext").fill("Личная запись Мирай");page.locator("#memsave").click();page.wait_for_selector(".memorycard")
            page.locator("#settings").click();page.locator("#key").fill("test-key");page.locator("#connect").click();page.wait_for_function("document.querySelector('#model').options.length===2")
            page.locator("#model").select_option("GigaChat/GigaChat-4-708B-A41");page.wait_for_function("document.querySelector('#modelhint').textContent.includes('Выбрано')")
            page.locator('[data-close=settingsdialog]').click()
            page.locator("#question").fill("Привет, Мирай");page.locator("#prepare").click();page.wait_for_function("!document.querySelector('#confirm').disabled")
            page.locator("#includememory").check();page.wait_for_function("document.querySelector('#previewtext').textContent.includes('Личная запись Мирай')")
            assert "Личная запись императрицы" not in page.locator("#previewtext").inner_text()
            page.locator("#confirm").click();page.wait_for_selector(".message.assistant");assert len(p.calls)==1
            page.locator("[data-agent=empress]").click();page.wait_for_function("document.querySelector('#history').textContent.includes('Начни разговор')");assert page.locator(".message").count()==0
            page.locator("[data-agent=maid]").click();page.wait_for_selector(".message.assistant")
            page.screenshot(path=str(Path(os.getenv("TENKA_SCREENSHOT_DIR",d))/"Tenka-0.1-desktop.png"),full_page=True)
            for width in (390,320):
                page.set_viewport_size({"width":width,"height":844});page.wait_for_timeout(100)
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"),width
            page.screenshot(path=str(Path(os.getenv("TENKA_SCREENSHOT_DIR",d))/"Tenka-0.1-mobile.png"),full_page=True)
            assert not errors,errors
            browser.close()
        print("Browser: independent chats, local memories, preview, mock reply, 1440/390/320 passed")
    finally:srv.shutdown();srv.server_close()
