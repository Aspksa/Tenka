"""Desktop integrated scene plan, source checks, review evidence, edit learning."""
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
        if len(self.calls)==1:return "Антон подал лисичке чашку."
        return 'Канон [SRC:C1] «Королева · хвосты: 30». Неверная ссылка [SRC:C1] «Королева · хвосты: 40».'
with tempfile.TemporaryDirectory() as d:
    p=Mock();app=App(Path(d)/"db",p);n=app.create_novel("Утро без короны","Антон встретил королеву")
    id=n["novel"]["id"];part=app.novel_part(id,n["parts"][0]["id"])
    app.save_novel(id,n["novel"]["revision"],n["novel"]["title"],n["novel"]["premise"],"Королева · хвосты: 30")
    app.world_save(id,"character",{"name":"Антон","appearance":"Бесхвостый","personality":"Спокойный хирург","voice":"Короткие фразы","goal":"Вернуться домой","conflict":"Не доверяет магии"})
    app.save_novel_part(id,part["id"],part["revision"],"Первая встреча","Антон и романтика","Антон медленно открыл дверь.\n\nАнтон медленно открыл дверь.","","Королева · хвосты: 40")
    srv=ThreadingHTTPServer(("127.0.0.1",0),handler(app));threading.Thread(target=srv.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE") or None,headless=True,args=["--no-sandbox","--disable-dev-shm-usage"])
            page=browser.new_page(viewport={"width":1440,"height":920});errors=[];page.on("pageerror",lambda e: errors.append(str(e)));page.on("dialog",lambda x:x.accept())
            page.goto(f"http://127.0.0.1:{srv.server_port}/")
            page.locator('[data-node=writer]').click();page.locator('#settings').click();page.locator('#key').fill('mock-key');page.locator('#connect').click();expect(page.locator('#model option')).to_have_count(2)
            page.locator('#model').select_option('GigaChat/GigaChat-4-708B-A41');page.locator('[data-close=settingsdialog]').click()
            page.locator('#open-novel-chat').click();expect(page.locator('#novel-name')).to_have_text('Утро без короны')
            page.locator('#scene-tools summary').click();page.locator('#scene-approach').select_option('romance')
            page.locator('#scene-plan-button').click();expect(page.locator('#scene-analysis')).to_contain_text('Романтика')
            page.screenshot(path=str(Path(os.getenv('TENKA_SCREENSHOT_DIR',d))/'Tenka-1.3-scene-plan.png'),full_page=True)
            page.locator('#scene-check-button').click();expect(page.locator('#scene-analysis')).to_contain_text('Предложенный факт отличается')
            expect(page.locator('#scene-analysis')).to_contain_text('Королева · хвосты: 40')
            expect(page.locator('#scene-analysis')).to_contain_text('Антон медленно открыл дверь')
            page.screenshot(path=str(Path(os.getenv('TENKA_SCREENSHOT_DIR',d))/'Tenka-1.3-check.png'),full_page=True)
            page.locator('#scene-tools summary').click()
            page.locator('#literary-council').check();page.locator('#literary-reviewer').select_option('chronicler')
            page.locator('#novel-generate').click();expect(page.locator('#novel-confirm')).to_be_enabled()
            expect(page.locator('#novel-preview-text')).to_contain_text('Короткие фразы')
            expect(page.locator('#novel-preview-text')).to_contain_text('Романтика')
            expect(page.locator('#novel-preview-model')).to_contain_text('вызовов: 2')
            assert not p.calls
            page.locator('#novel-confirm').click();expect(page.locator('#result-list')).to_contain_text('Антон подал лисичке чашку',timeout=10000)
            page.get_by_role('button',name='Общий редакторский доклад и источники').click()
            expect(page.locator('.review-evidence')).to_contain_text('проверенные цитаты: 1/2')
            expect(page.locator('.review-evidence')).to_contain_text('Не подтверждено')
            page.locator('.review-evidence').scroll_into_view_if_needed()
            page.screenshot(path=str(Path(os.getenv('TENKA_SCREENSHOT_DIR',d))/'Tenka-1.3-evidence.png'),full_page=True)
            page.get_by_text('Сравнение версий',exact=True).click()
            page.get_by_role('button',name='Исходный → предложенный').click()
            expect(page.locator('.scene-diff')).to_contain_text('Антон подал лисичке чашку')
            page.get_by_role('button',name='Добавить к рукописи').click();expect(page.locator('#part-body')).to_have_value(__import__('re').compile('Антон подал лисичке чашку'))
            page.locator('#part-body').fill('Антон подал королеве горячий чай. Она улыбнулась.')
            expect(page.locator('#part-save-state')).to_have_text('Сохранено локально',timeout=8000)
            # renderPart re-renders the details after application.
            page.get_by_text('Сравнение версий',exact=True).click()
            page.get_by_role('button',name='Предложенный → мои правки').click()
            expect(page.locator('.scene-diff')).to_contain_text('горячий чай')
            page.get_by_role('textbox',name='Урок из правки').fill('Показывать внимание через конкретный поступок.')
            page.get_by_role('button',name='Сохранить урок из правки').click()
            expect(page.locator('#studio-status')).to_contain_text('Подтверждённая правка сохранена')
            page.locator('#novel-memory-tab').click();expect(page.locator('#literary-lessons')).to_contain_text('горячий чай')
            assert not errors,errors
            assert len(p.calls)==2
            browser.close()
        print('Literary intelligence browser: scene approach, sourced canon check, real world in exact preview, verified vs unverified quotes, diff and confirmed edit lesson passed')
    finally:srv.shutdown();srv.server_close()
