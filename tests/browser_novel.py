"""Desktop studio: local manuscript and exact mock-Cloud.ru generation."""
import os,sys,tempfile,threading
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import App,handler,ThreadingHTTPServer
from playwright.sync_api import sync_playwright,expect
class Mock:
    def __init__(self):self.calls=[]
    def models(self,key):return ["GigaChat/GigaChat-4-708B-A41"]
    def complete(self,key,model,messages):
        self.calls.append(messages)
        return "Антон поставил чашку на подоконник.\n\n— Доброе утро, лисичка, — тихо сказал он."
with tempfile.TemporaryDirectory() as d:
    p=Mock();app=App(Path(d)/"db",p);srv=ThreadingHTTPServer(("127.0.0.1",0),handler(app));threading.Thread(target=srv.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE") or None,headless=True,args=["--no-sandbox","--disable-dev-shm-usage"])
            page=browser.new_page(viewport={"width":1440,"height":920});errors=[];page.on("pageerror",lambda e: errors.append(str(e)))
            page.on("dialog",lambda x:x.accept())
            page.goto(f"http://127.0.0.1:{srv.server_port}/")
            page.locator('[data-node=writer]').click();expect(page.locator('#name')).to_have_text('Аямэ')
            page.locator('#settings').click();page.locator('#key').fill('mock-key');page.locator('#connect').click();expect(page.locator('#model option')).to_have_count(2)
            page.locator('#model').select_option('GigaChat/GigaChat-4-708B-A41');page.locator('[data-close=settingsdialog]').click()
            page.locator('#open-novel-chat').click();expect(page.locator('#novelstudio')).to_be_visible()
            page.locator('#novel-first').click();page.locator('#novel-title').fill('Королева-мать');page.locator('#novel-premise').fill('Антон оказался во дворце. Его встретила гордая тридцатихвостая королева.')
            page.locator('#novel-create button[type=submit]').click();expect(page.locator('#novel-name')).to_have_text('Королева-мать')
            page.locator('#novel-settings').click();page.locator('#settings-novel-canon').fill('Королева · хвосты: 30\nАнтон · профессия: хирург')
            page.locator('#save-novel-settings').click();expect(page.locator('#novel-settings-dialog')).to_be_hidden()
            page.locator('#part-title').fill('Первый визит')
            page.locator('#part-intent').fill('Антон входит в сад')
            page.locator('#part-body').fill('Антон медленно вошёл в сад.\n\nКоролева обернулась и улыбнулась.\n\nЗа окнами дворца поднималось солнце.')
            page.locator('#part-facts-settings summary').click();page.locator('#part-summary').fill('Антон встретил королеву в саду.');page.locator('#part-facts').fill('Королева · место: сад')
            expect(page.locator('#part-save-state')).to_have_text('Сохранено локально',timeout=8000)
            page.locator('#novel-accept').click();expect(page.locator('#part-state')).to_have_text('Принято')
            page.locator('#novel-next-chapter').click();expect(page.locator('#novel-kicker')).to_have_text('ГЛАВА 2 / ЧАСТЬ 1')
            page.locator('#part-title').fill('Утро без короны');page.locator('#part-intent').fill('Антон и королева разговаривают за утренним кофе')
            expect(page.locator('#part-save-state')).to_have_text('Сохранено локально',timeout=8000)
            page.locator('#novel-generate').click();expect(page.locator('#novel-confirm')).to_be_enabled()
            expect(page.locator('#novel-preview-text')).to_contain_text('Антон встретил королеву в саду')
            expect(page.locator('#novel-preview-text')).to_contain_text('30')
            assert len(p.calls)==0
            page.locator('#novel-confirm').click();expect(page.locator('#result-list')).to_contain_text('Доброе утро, лисичка',timeout=10000)
            expect(page.locator('#part-body')).to_have_value('')
            page.get_by_role('button',name='Добавить к рукописи').click();expect(page.locator('#part-body')).to_have_value(__import__('re').compile('Антон поставил чашку'))
            assert len(p.calls)==1
            page.locator("#novel-write-tab").click();page.screenshot(path=str(Path(os.getenv('TENKA_SCREENSHOT_DIR',d))/'Tenka-1.3-studio.png'),full_page=True)
            page.locator('#novel-memory-tab').click();page.locator('#novel-find-memory').click();expect(page.locator('#novel-memory-results')).to_contain_text('Антон встретил королеву')
            expect(page.locator('#novel-canon')).to_contain_text('Королева · хвосты: 30')
            page.locator('#novel-read-tab').click();expect(page.locator('#reader-page')).to_contain_text('Доброе утро')
            page.locator('#reader-theme').select_option('sepia');page.locator('#reader-size').select_option('large')
            expect(page.locator('#reader-page')).to_have_attribute('data-theme','sepia')
            page.screenshot(path=str(Path(os.getenv('TENKA_SCREENSHOT_DIR',d))/'Tenka-1.3-reader.png'),full_page=True)
            with page.expect_download() as downloaded:page.locator('#novel-export').click()
            assert 'Первый визит' in Path(downloaded.value.path()).read_text(encoding="utf-8")
            assert 'Утро без короны' not in Path(downloaded.value.path()).read_text(encoding="utf-8")
            page.locator('#novel-close').click();page.reload();page.locator('[data-node=writer]').click();page.locator('#open-novel-chat').click()
            expect(page.locator('#novel-name')).to_have_text('Королева-мать');expect(page.locator('#part-body')).to_have_value(__import__('re').compile('Антон поставил чашку'))
            assert not errors,errors
            browser.close()
        print('Novel browser: local novel, accepted canon & timeline, next chapter, exact preview, one mock generation, separate result/apply, reader/export/restart passed')
    finally:srv.shutdown();srv.server_close()
