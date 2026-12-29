"""Private chat, local court panels, no provider calls before explicit approval."""
import os,sys,tempfile,threading,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import App,handler,ThreadingHTTPServer
from playwright.sync_api import sync_playwright,expect
class Mock:
    def __init__(self):self.calls=[];self.gate=threading.Event()
    def models(self,key):return ["mock"]
    def complete(self,key,model,messages):
        self.calls.append(messages)
        if not self.gate.wait(20):raise RuntimeError("timeout")
        return "Проверенный ответ"
with tempfile.TemporaryDirectory() as d:
    p=Mock();app=App(Path(d)/"db",p)
    app.save_memory("maid","Личная запись Мирай")
    with app.db() as conn:
        conn.execute("INSERT INTO messages(agent,role,text,model,created) VALUES(?,?,?,?,?)",("maid","user","Мирай, что сегодня в моих поручениях?","mock",int(time.time())))
        conn.execute("INSERT INTO messages(agent,role,text,model,created) VALUES(?,?,?,?,?)",("maid","assistant","Хозяин, сейчас всё спокойно. Я помогу разложить поручения по срокам и отмечу то, что действительно требует твоего внимания.\n\nЛичные записи останутся на этом компьютере.","mock",int(time.time())))
    srv=ThreadingHTTPServer(("127.0.0.1",0),handler(app));threading.Thread(target=srv.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE") or None,headless=True,args=["--no-sandbox","--disable-dev-shm-usage"])
            page=browser.new_page(viewport={"width":1440,"height":920});errors=[];page.on("pageerror",lambda e: errors.append(str(e)))
            page.on("dialog",lambda x:x.accept())
            page.goto(f"http://127.0.0.1:{srv.server_port}/")
            page.locator('[data-node=maid]').click(force=True);expect(page.locator('#name')).to_have_text('Мирай')
            expect(page.locator('#memtext')).to_be_hidden()
            page.locator('#question').fill('Личный черновик Мирай')
            page.locator('[data-agent=empress]').click();expect(page.locator('#question')).to_have_value('')
            page.reload()
            page.locator('[data-node=maid]').click(force=True);expect(page.locator('#question')).to_have_value('Личный черновик Мирай')
            page.locator('#rail-toggle').click();expect(page.locator('#rail-toggle')).to_have_attribute('aria-expanded','false')
            page.locator('#rail-toggle').click()
            page.locator('#memory-toggle').click();expect(page.locator('#memlist')).to_contain_text('Личная запись Мирай')
            page.locator('#memory-toggle').click()
            page.screenshot(path=str(Path(os.getenv('TENKA_SCREENSHOT_DIR',d))/'Tenka-2.0-chat.png'),full_page=True)
            page.locator('#question').fill('Предпочитаю: краткие ответы по делу')
            page.locator('#prepare').click();expect(page.locator('#status')).to_contain_text('Предпочтение сохранено локально')
            assert not p.calls
            assert app.user_preferences('maid') and not app.user_preferences('empress')
            page.locator('#courttools').click();expect(page.locator('#tooltitle')).to_have_text('Рабочие задачи')
            page.locator('details').filter(has_text='Новое поручение').locator('summary').click()
            page.get_by_role('textbox',name='Название поручения').fill('Локальное поручение')
            page.get_by_label('Срок',exact=True).fill('2025-01-01T10:00')
            page.get_by_role('button',name='Сохранить поручение').click()
            expect(page.locator('.toolresults')).to_contain_text('Локальное поручение')
            expect(page.locator('.toolresults')).to_contain_text('просрочено')
            expect(page.locator('#court-reminder')).to_be_visible()
            page.screenshot(path=str(Path(os.getenv('TENKA_SCREENSHOT_DIR',d))/'Tenka-2.0-tasks.png'),full_page=True)
            page.locator('[data-tool=profile]').click()
            page.get_by_role('textbox',name='Стиль общения').fill('Спокойно и понятно')
            page.get_by_role('button',name='Сохранить личность').click()
            expect(page.get_by_role('textbox',name='Стиль общения')).to_have_value('Спокойно и понятно')
            page.locator('[data-tool=archives]').click()
            page.get_by_text('Добавить знание',exact=True).click() if not page.locator('details').filter(has_text='Добавить знание').evaluate('(x)=>x.open') else None
            page.get_by_role('textbox',name='Название знания').fill('Проверено владельцем')
            page.get_by_role('textbox',name='Текст знания').fill('Общее знание с явной областью.')
            page.get_by_role('textbox',name='Источник или идентификатор').fill('Авторский документ')
            page.get_by_role('button',name='Сохранить знание').click()
            expect(page.locator('.toolresults')).to_contain_text('Проверено владельцем')
            page.get_by_text('Связи источников',exact=False).first.click()
            expect(page.locator('.court-fact-graph')).to_be_visible()
            assert page.locator('.court-fact-graph rect').count()>=3
            page.locator('[data-close=toolsdialog]').click()
            page.locator('[data-agent=engineer]').click();page.locator('#courttools').click();page.locator('[data-tool=operations]').click()
            page.get_by_label('Выбрать файлы проекта').set_input_files({'name':'test.py','mimeType':'text/plain','buffer':b'print("safe")\n'})
            page.get_by_role('button',name='Проверить выбранные файлы').click();expect(page.locator('#toolcontent')).to_contain_text('test.py')
            page.locator('[data-close=toolsdialog]').click()
            page.locator('[data-agent=tester]').click();page.locator('#courttools').click();page.locator('[data-tool=operations]').click()
            expect(page.locator('#toolcontent')).to_contain_text('PASS')
            page.screenshot(path=str(Path(os.getenv('TENKA_SCREENSHOT_DIR',d))/'Tenka-2.0-tools.png'),full_page=True)
            page.locator('[data-close=toolsdialog]').click();page.locator('[data-agent=empress]').click()
            page.locator('#settings').click();page.locator('#key').fill('test-only');page.locator('#connect').click();expect(page.locator('#model option')).to_have_count(2)
            page.locator('#model').select_option('mock');page.locator('[data-close=settingsdialog]').click()
            page.locator('#courtmode').check();page.locator('#question').fill('Акира: найди источники; Кэйра: проверь безопасность')
            page.locator('#prepare').click();expect(page.locator('#confirm')).to_be_enabled()
            page.locator('#court-dispatch-mode').select_option('parallel');expect(page.locator('#confirm')).to_be_enabled()
            expect(page.locator('#court-preview-plan')).to_be_visible()
            assert not p.calls
            page.locator('#confirm').click()
            expect(page.locator('#question')).to_have_value('')
            expect(page.locator('#active-council')).to_have_text('Совет · 1')
            page.locator('#question').fill('Мирай: изучи документы')
            page.locator('#prepare').click();expect(page.locator('#confirm')).to_be_enabled()
            page.locator('#confirm').click()
            expect(page.locator('#active-council')).to_have_text('Совет · 2')
            expect(page.locator('#prepare')).to_be_disabled()
            page.reload();page.locator('[data-node=empress]').click(force=True)
            expect(page.locator('#active-council')).to_have_text('Совет · 2')
            assert len(page.evaluate("JSON.parse(localStorage.getItem('tenka-pending'))"))==2
            page.locator('#active-council').click()
            cards=page.locator('#active-council-list article')
            expect(cards).to_have_count(2)
            cards.filter(has_text='Мирай: изучи документы').get_by_role('button',name='Остановить неотправленные этапы').click()
            expect(cards.filter(has_text='Мирай: изучи документы')).to_contain_text('Запрошена остановка')
            page.locator('[data-close=active-council-dialog]').click()
            p.gate.set()
            expect(page.locator('#active-council')).to_be_hidden(timeout=15000)
            assert page.evaluate("localStorage.getItem('tenka-pending')") is None
            assert len(app.court_tasks())==2
            assert sum(x['status']=='complete' for x in app.court_tasks())==1
            assert not errors,errors
            browser.close()
        print('Court UI: isolated persisted drafts, optional rail/memory, local planner/profile/knowledge/file analysis/diagnostics and exact preview, two independent confirmed runs, reload and cancellation passed; mock provider only')
    finally:p.gate.set();srv.shutdown();srv.server_close()
