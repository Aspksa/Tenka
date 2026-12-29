"""Desktop click-through for the six new working cores; no external calls."""
import os,sys,tempfile,threading
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import App,handler,ThreadingHTTPServer
from playwright.sync_api import sync_playwright,expect
class Mock:
    def models(self,key):return ["mock"]
    def complete(self,*args):raise AssertionError("Unexpected cloud call")
with tempfile.TemporaryDirectory() as d:
    p=Mock();app=App(Path(d)/"db",p)
    app.save_memory("maid","Чужая закрытая история")
    with app.db() as conn:conn.execute("INSERT INTO requests(id,agent,model,question,status) VALUES('old','maid','m','Закрытое поручение','complete')")
    app.save_lesson("maid","old","helped","Сравни результаты проверок")
    app.share_lesson("maid",app.atlas()["agents"][1]["lessons"][0]["id"])
    srv=ThreadingHTTPServer(("127.0.0.1",0),handler(app));threading.Thread(target=srv.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE") or None,headless=True,args=["--no-sandbox","--disable-dev-shm-usage"])
            page=browser.new_page(viewport={"width":1440,"height":920});errors=[];page.on("pageerror",lambda e: errors.append(str(e)))
            page.on("dialog",lambda x:x.accept())
            page.goto(f"http://127.0.0.1:{srv.server_port}/")
            page.wait_for_selector('[data-node=empress]')
            page.screenshot(path=str(Path(os.getenv('TENKA_SCREENSHOT_DIR',d))/'Tenka-1.3-desktop.png'),full_page=True)
            cases=[("chronicler","Юкина","Летопись двора"),("writer","Аямэ","Литературная мастерская"),("mentor","Хикари","Академия навыков"),("tester","Каори","Проверка хранилища"),("chancellor","Сакура","Канцелярия двора"),("engineer","Хотару","Мастерская процессов")]
            for key,name,title in cases:
                page.locator(f'[data-node="{key}"]').click(force=True);expect(page.locator('#name')).to_have_text(name)
                page.locator('#courttools').click();expect(page.locator('#tooltitle')).to_have_text(title)
                assert 'Чужая закрытая история' not in page.locator('#toolcontent').inner_text()
                assert 'Закрытое поручение' not in page.locator('#toolcontent').inner_text()
                if key=='writer':
                    page.get_by_role('textbox',name='Вставь отрывок рукописи').fill('Лисичка вошла в сад. Антон улыбнулся.')
                    page.get_by_role('button',name='Разобрать объём текста').click()
                    expect(page.locator('#toolcontent')).to_contain_text('Слова')
                if key=='mentor':expect(page.locator('#toolcontent')).to_contain_text('Сравни результаты проверок')
                if key=='tester':expect(page.locator('#toolcontent')).to_contain_text('Проверок')
                if key=='chancellor':expect(page.locator('#toolcontent')).to_contain_text('Выполняются')
                if key=='engineer':
                    page.get_by_role('textbox',name='Название сценария').fill('Утренняя проверка')
                    page.get_by_label('Проверка хранилища',exact=True).check()
                    page.get_by_label('Сводка поручений',exact=True).check()
                    page.get_by_role('button',name='Сохранить сценарий').click()
                    expect(page.get_by_role('button',name='Выполнить локально')).to_be_visible()
                    page.get_by_role('button',name='Выполнить локально').click()
                    expect(page.locator('.recipe-result')).to_be_visible()
                    assert 'Проверка хранилища' in page.locator('.recipe-result').inner_text()
                    page.screenshot(path=str(Path(os.getenv('TENKA_SCREENSHOT_DIR',d))/'Tenka-1.3-tools.png'),full_page=True)
                    assert app.list_recipes('engineer')[0]['run_count']==1
                page.locator('[data-close=toolsdialog]').click();page.locator('#atlasnav').click()
                expect(page.locator(f'[data-node="{key}"]')).to_be_visible()
            assert not errors,errors
            browser.close()
        print('Roster browser: 12 cores; six working panels, private data isolation, writer metrics, published lesson, diagnostics and local recipe execution passed')
    finally:srv.shutdown();srv.server_close()
