"""Desktop UI integration: mock model and public research, no real network."""
import os,sys,tempfile,threading,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import App,handler,ThreadingHTTPServer
from playwright.sync_api import sync_playwright,expect
class Mock:
    def __init__(self): self.calls=[]; self.gate=threading.Event()
    def models(self,key): return ["GigaChat/GigaChat-4-708B-A41"]
    def complete(self,key,model,messages):
        self.calls.append(messages)
        if not self.gate.wait(15):raise ValueError("timeout")
        return "Тестовый проверенный доклад"
with tempfile.TemporaryDirectory() as d:
    p=Mock();app=App(Path(d)/"db",p);app._research_fetch=lambda url:{"query":{"search":[{"title":"Владивосток","snippet":"Публичная выдержка","timestamp":"2026-01-01T00:00:00Z"}]}}
    app.save_memory("maid","чужая тайна")
    with app.db() as conn:conn.execute("INSERT INTO requests(id,agent,model,question,status) VALUES('old','maid','m','Тест','complete')")
    app.save_lesson("maid","old","helped","Сравни безопасность источников")
    shared=app.share_lesson("maid",app.atlas()["agents"][1]["lessons"][0]["id"])[0]
    srv=ThreadingHTTPServer(("127.0.0.1",0),handler(app));threading.Thread(target=srv.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE") or None,headless=True,args=["--no-sandbox","--disable-dev-shm-usage"])
            page=browser.new_page(viewport={"width":1440,"height":920});errors=[];page.on("pageerror",lambda e: errors.append(str(e)))
            page.on("dialog",lambda x:x.accept())
            page.goto(f"http://127.0.0.1:{srv.server_port}/")
            for key in ["empress","maid","guard","librarian","scout","advisor","chronicler","writer","mentor","tester","chancellor","engineer"]:expect(page.locator(f'[data-node="{key}"]')).to_be_visible()
            # Right-click independent card and its tool.
            page.locator('[data-node="librarian"]').click(button='right',force=True)
            expect(page.locator('#inspecttitle')).to_have_text('Сэйра')
            page.get_by_role('button',name='Знания и инструменты').click()
            expect(page.locator('#tooltitle')).to_have_text('Документы')
            page.get_by_role('textbox',name='Название документа').fill('Локальный протокол')
            page.get_by_role('textbox',name='Текст документа').fill('Сейф хранит записку о ремонте двигателя.')
            page.get_by_role('button',name='Сохранить документ').click()
            expect(page.locator('#toolcontent')).to_contain_text('Локальный протокол')
            page.locator('[data-tool=knowledge]').click()
            page.get_by_role('textbox',name='Что найти в памяти?').fill('ремонт двигателя')
            page.get_by_role('button',name='Найти',exact=True).click()
            expect(page.locator('#toolcontent')).to_contain_text('Сейф хранит')
            page.locator('[data-close=toolsdialog]').click()
            page.locator('#closeinspector').click()
            page.locator('[data-node="scout"]').click(force=True);expect(page.locator('#name')).to_have_text('Акира')
            page.locator('#courttools').click();expect(page.locator('#tooltitle')).to_have_text('Публичный поиск')
            page.get_by_role('textbox',name='Публичный поисковый запрос').fill('Владивосток')
            page.get_by_role('button',name='Искать в интернете').click()
            expect(page.get_by_role('link',name='Открыть источник ↗')).to_have_attribute('href','https://ru.wikipedia.org/wiki/%D0%92%D0%BB%D0%B0%D0%B4%D0%B8%D0%B2%D0%BE%D1%81%D1%82%D0%BE%D0%BA')
            page.get_by_role('button',name='Сохранить выдержку в личные документы').click();expect(page.locator('#toolstatus')).to_have_text('Сохранено локально')
            page.locator('[data-close=toolsdialog]').click()
            page.locator('[data-agent=advisor]').click();page.locator('#courttools').click();page.locator('[data-tool=shared]').click()
            expect(page.locator('#toolcontent')).to_contain_text('Сравни безопасность источников')
            page.get_by_role('button',name='Принять в навыки').click();expect(page.locator('#toolstatus')).to_have_text('Навык принят')
            page.locator('[data-tool=growth]').click();expect(page.locator('#toolcontent')).to_contain_text('Принято навыков')
            assert app.growth_summary('advisor')['received']==1
            page.locator('[data-close=toolsdialog]').click()
            page.locator('[data-agent=empress]').click()
            page.locator('#settings').click();page.locator('#key').fill('test-only');page.locator('#connect').click();expect(page.locator('#model option')).to_have_count(2)
            page.locator('#model').select_option('GigaChat/GigaChat-4-708B-A41');page.locator('[data-close=settingsdialog]').click()
            page.locator('#courtmode').check();page.locator('#question').fill('Акира и Кэйра: сравни безопасность источников')
            page.locator('#prepare').click();expect(page.locator('#confirm')).to_be_enabled()
            page.locator('#includeknowledge').check();expect(page.locator('#previewtext')).to_contain_text('Сравни безопасность источников')
            expect(page.locator('#previewmodel')).to_contain_text('вызовов: 3')
            assert 'чужая тайна' not in page.locator('#previewtext').inner_text() and not p.calls
            page.locator('#confirm').click()
            page.locator('#atlasnav').click()
            expect(page.locator('.graph-flow[data-route=court]')).to_have_count(1,timeout=10000)
            expect(page.locator('#graphstats')).to_contain_text('1 в работе')
            page.screenshot(path=str(Path(os.getenv('TENKA_SCREENSHOT_DIR',d))/'Tenka-1.0-active.png'),full_page=True)
            p.gate.set()
            expect(page.locator('.graph-flow[data-route=court]')).to_have_count(0,timeout=15000)
            page.locator('[data-node=empress]').click(force=True);expect(page.locator('.message.assistant')).to_contain_text('Тестовый проверенный доклад')
            assert len(p.calls)==3
            page.locator('#question').fill('Помогло: источники сравнивать вместе');page.locator('#prepare').click()
            expect(page.locator('#status')).to_contain_text('Урок сохранён локально')
            assert len(p.calls)==3 and app.growth_summary('empress')['helped']==1
            page.locator('#atlasnav').click()
            page.screenshot(path=str(Path(os.getenv('TENKA_SCREENSHOT_DIR',d))/'Tenka-1.0-court.png'),full_page=True)
            assert not errors,errors
            browser.close()
        print('Court browser: 12 nodes, librarian import, local RAG, scout mock search, adoption, 3 confirmed model calls, animated route, local explicit feedback passed')
    finally:p.gate.set();srv.shutdown();srv.server_close()
