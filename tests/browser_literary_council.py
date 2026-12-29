"""Desktop literary council: real local lifecycle, controlled mock model."""
import os,sys,tempfile,threading,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import App,handler,ThreadingHTTPServer
from playwright.sync_api import sync_playwright,expect
class Mock:
    def __init__(self):self.calls=[];self.gate=threading.Event()
    def models(self,key):return ["GigaChat/GigaChat-4-708B-A41"]
    def complete(self,key,model,messages):
        self.calls.append(messages);i=len(self.calls)
        if i==1:return "Антон присел у окна. Королева молча поставила две чашки."
        if i==2:self.gate.wait(20);return "Юкина: согласуется с указанным каноном; место сцены — сад."
        return "Рэйна: добавить мотив поступка и меньше объяснений."
with tempfile.TemporaryDirectory() as d:
    p=Mock();app=App(Path(d)/"db",p);n=app.create_novel("Утро без короны","Королева и Антон в саду");id=n["novel"]["id"];part=app.novel_part(id,n["parts"][0]["id"])
    app.save_novel(id,n["novel"]["revision"],n["novel"]["title"],n["novel"]["premise"],"Королева · хвосты: 30")
    app.save_memory("chronicler","Личная тайна Юкины")
    srv=ThreadingHTTPServer(("127.0.0.1",0),handler(app));threading.Thread(target=srv.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE") or None,headless=True,args=["--no-sandbox","--disable-dev-shm-usage"])
            page=browser.new_page(viewport={"width":1440,"height":920});errors=[];page.on("pageerror",lambda e: errors.append(str(e)));page.on("dialog",lambda x:x.accept())
            page.goto(f"http://127.0.0.1:{srv.server_port}/")
            page.locator('[data-node=writer]').click();page.locator('#settings').click();page.locator('#key').fill('mock-key');page.locator('#connect').click();expect(page.locator('#model option')).to_have_count(2)
            page.locator('#model').select_option('GigaChat/GigaChat-4-708B-A41');page.locator('[data-close=settingsdialog]').click()
            page.locator('#open-novel-chat').click();expect(page.locator('#novel-name')).to_have_text('Утро без короны')
            page.locator('#part-intent').fill('Канон и мотивация героев')
            page.locator('#literary-council').check()
            page.locator('#novel-generate').click();expect(page.locator('#novel-confirm')).to_be_enabled()
            expect(page.locator('#novel-preview-model')).to_contain_text('вызовов: 3')
            expect(page.locator('#novel-preview-text')).to_contain_text('Юкина');expect(page.locator('#novel-preview-text')).to_contain_text('Рэйна')
            assert 'Личная тайна' not in page.locator('#novel-preview-text').inner_text() and not p.calls
            page.locator('#novel-confirm').click();expect(page.locator('#literary-live')).to_be_visible(timeout=10000)
            expect(page.locator('#literary-live .literary-chip.pending')).to_contain_text('Юкина',timeout=10000)
            page.screenshot(path=str(Path(os.getenv('TENKA_SCREENSHOT_DIR',d))/'Tenka-1.3-literary-council.png'),full_page=True)
            page.locator('#novel-close').click();page.locator('#atlasnav').click()
            expect(page.locator('.graph-flow[data-route=literary][data-from=writer][data-to=chronicler]')).to_have_count(1,timeout=10000)
            page.screenshot(path=str(Path(os.getenv('TENKA_SCREENSHOT_DIR',d))/'Tenka-1.3-literary-map.png'),full_page=True)
            p.gate.set();expect(page.locator('.graph-flow[data-route=literary]')).to_have_count(0,timeout=15000)
            page.locator('[data-node=writer]').click();page.locator('#open-novel-chat').click();expect(page.locator('#result-list')).to_contain_text('Антон присел у окна',timeout=10000)
            assert len(p.calls)==3
            page.locator('.literary-report summary').first.click();expect(page.locator('.literary-report').first).to_contain_text('согласуется')
            page.locator('.literary-report summary').last.click();expect(page.locator('.literary-report').last).to_contain_text('мотив поступка')
            page.locator('#result-list').scroll_into_view_if_needed()
            page.screenshot(path=str(Path(os.getenv('TENKA_SCREENSHOT_DIR',d))/'Tenka-1.3-reports.png'),full_page=True)
            page.get_by_role('button',name='Добавить к рукописи').click();expect(page.locator('#part-body')).to_have_value('Антон присел у окна. Королева молча поставила две чашки.')
            page.get_by_role('button',name='Доработать по докладам').click();expect(page.locator('#novel-confirm')).to_be_enabled()
            expect(page.locator('#novel-preview-model')).to_contain_text('вызовов: 1')
            expect(page.locator('#novel-preview-text')).to_contain_text('мотив поступка')
            page.locator('[data-close=novel-preview-dialog]').click()
            page.get_by_text('Оценить и сохранить урок',exact=True).click();page.get_by_role('textbox',name='Литературный урок').fill('Мотив лучше показать поступком')
            page.get_by_role('button',name='Сохранить урок').click();expect(page.locator('#studio-status')).to_contain_text('Урок сохранён')
            page.locator('#novel-memory-tab').click();expect(page.locator('#literary-lessons')).to_contain_text('Мотив лучше показать поступком')
            assert not errors,errors
            assert len(p.calls)==3 and app.novel_state(id)["literary_lessons"]
            browser.close()
        print('Literary council browser: exact 3-call preview; live author/reviewer stages, real writer→reviewer map route, separate reports, single-call revision preview, local evaluated lesson passed')
    finally:p.gate.set();srv.shutdown();srv.server_close()
