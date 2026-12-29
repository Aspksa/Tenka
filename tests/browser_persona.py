"""Actual local persona/mode/report UI, deterministic mock provider."""
import os,sys,tempfile,threading,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import App,handler,ThreadingHTTPServer
from playwright.sync_api import sync_playwright,expect
class Mock:
    def __init__(self):self.calls=[]
    def models(self,key):return ["mock"]
    def complete(self,key,model,messages):
        self.calls.append(messages)
        if any('утренней библиотеке' in m.get('content','') for m in messages):
            return 'Свет незаметно полз по чёрному мрамору, касаясь корешков старых фолиантов. За высокими окнами сад ещё тонул в тумане. Мирай остановилась у стола и осторожно поставила чашку.\n\n— Доброе утро, хозяин. Сегодня я принесла не перечень поручений, а то, с чего стоит начать.\n\nОна улыбнулась, чуть склонив голову, и раскрыла книгу на заложенной странице. За дверью тихо звякнул колокольчик; дворец постепенно просыпался.'
        return "Тестовый ответ <script>не исполняется</script>.\n\nТолько художественное описание."
with tempfile.TemporaryDirectory() as d:
    provider=Mock();app=App(Path(d)/"db",provider)
    app.court_task_save("maid","Срок задачи",notes="Секретные заметки",due_at=int(time.time())-30)
    srv=ThreadingHTTPServer(("127.0.0.1",0),handler(app));threading.Thread(target=srv.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE") or None,headless=True,args=["--no-sandbox","--disable-dev-shm-usage"])
            page=browser.new_page(viewport={"width":1440,"height":920});errors=[];page.on("pageerror",lambda e: errors.append(str(e)))
            page.on("dialog",lambda x:x.accept())
            page.add_init_script("""window.testNotices=[];window.Notification=class {static permission='granted';static requestPermission(){return Promise.resolve('granted')}constructor(title,options){window.testNotices.push({title,body:options.body})}}""")
            page.goto(f"http://127.0.0.1:{srv.server_port}/")
            page.locator('[data-node=maid]').click(force=True);expect(page.locator('#name')).to_have_text('Мирай')
            expect(page.locator('#persona-voice')).not_to_have_text('')
            voice=page.locator('#persona-voice').inner_text()
            page.locator('[data-agent=empress]').click();expect(page.locator('#persona-voice')).not_to_have_text(voice)
            page.locator('[data-agent=maid]').click();expect(page.locator('#persona-voice')).to_have_text(voice)
            page.locator('#settings').click();page.locator('#key').fill('test-only');page.locator('#connect').click();expect(page.locator('#model option')).to_have_count(2)
            page.locator('#model').select_option('mock');page.locator('[data-close=settingsdialog]').click()
            page.locator('#question').fill('Напиши художественную сцену встречи героев.')
            page.locator('#prepare').click();expect(page.locator('#confirm')).to_be_enabled()
            page.locator('#persona-preview-settings summary').click();page.locator('#persona-mode').select_option('scene')
            expect(page.locator('#persona-mode-note')).to_contain_text('Художественная сцена')
            assert not provider.calls
            page.locator('#confirm').click();expect(page.locator('.persona-scene')).to_be_visible(timeout=10000)
            expect(page.locator('.persona-scene')).to_contain_text('<script>не исполняется</script>')
            assert page.locator('.persona-scene script').count()==0
            assert len(provider.calls)==1
            page.locator('.persona-message-lesson summary').click()
            page.locator('.persona-message-lesson').get_by_label('Урок характера',exact=True).fill('Разделяй описание и диалог.')
            page.locator('.persona-message-lesson').get_by_role('button',name='Сохранить урок').click()
            expect(page.locator('.persona-message-lesson')).to_contain_text('Урок сохранён локально')
            assert len(provider.calls)==1 and len(app.persona_state('maid')['lessons'])==1 and not app.persona_state('empress')['lessons']
            page.locator('#question').fill('Урок сцены: Избегай повторов.')
            page.locator('#prepare').click();expect(page.locator('#status')).to_contain_text('Урок характера сохранён локально')
            assert len(provider.calls)==1 and len(app.persona_state('maid')['lessons'])==2
            page.locator('#question').fill('Помогло: полезная сцена')
            page.locator('#prepare').click();expect(page.locator('#status')).to_contain_text('Урок сохранён локально')
            request_id=next(r['request_id'] for r in app.history('maid') if r['role']=='assistant')
            page.locator('#atlasnav').click()
            page.locator('[data-shortcut="maid:lessons"]').click(force=True)
            page.locator('#inspectbody').get_by_role('button',name='Показать',exact=True).first.click()
            page.locator('#inspectbody').get_by_role('button',name='Поделиться с двором').click()
            chooser=page.locator('dialog').filter(has_text='Передать подтверждённый урок')
            chooser.get_by_label('Кэйра',exact=True).check()
            chooser.get_by_role('button',name='Передать выбранным').click()
            expect(chooser).to_have_count(0)
            assert app.shared_library('guard') and not app.shared_library('empress')
            page.locator('#closeinspector').click()
            core=page.locator('[data-node=maid]')
            expect(core).to_be_visible(timeout=10000)
            core.click()
            expect(page.locator('#name')).to_have_text('Мирай')
            page.locator('#courttools').click()
            page.get_by_text('Календарь недели',exact=True).click()
            expect(page.locator('#toolcontent')).to_contain_text('Просрочено: Срок задачи')
            page.locator('[data-tool=guard]').click()
            page.get_by_text('Разрешения инструментов',exact=True).click()
            permission=page.locator('.toolentry').filter(has_text='Уведомления браузера')
            permission.get_by_role('button',name='Разрешить',exact=True).click()
            assert app.court_permission_state()['capabilities'][-1]['allowed']
            page.locator('[data-tool=operations]').click()
            page.get_by_text('Уведомления браузера',exact=True).click()
            page.get_by_label('Автоматически показывать заголовки наступивших задач').check()
            for _ in range(100):
                if page.evaluate("window.testNotices.length")==1:break
                page.wait_for_timeout(100)
            assert page.evaluate("window.testNotices.length")==1
            assert page.evaluate("window.testNotices[0].body")=='Срок задачи'
            page.get_by_label('Автоматически показывать заголовки наступивших задач').uncheck()
            page.locator('[data-tool=knowledge]').click();page.get_by_role('textbox',name='Что найти в памяти?').fill('несуществующее слово')
            page.get_by_role('button',name='Проверить пробелы знаний').click();expect(page.locator('#toolcontent')).to_contain_text('Не найдено')
            page.locator('[data-tool=growth]').click();expect(page.locator('#toolcontent')).to_contain_text('Стратегии и проверяемые навыки')
            page.get_by_text('Стратегии и проверяемые навыки',exact=True).click()
            page.get_by_text('Проверенные стратегии',exact=False).first.click()
            page.get_by_label('Название стратегии').fill('Проверенная стратегия')
            page.get_by_label('Метод',exact=True).fill('Разделяй описание и диалог.')
            page.get_by_label('ID запроса-источника').fill(request_id)
            page.get_by_role('button',name='Сохранить стратегию').click()
            expect(page.locator('#toolcontent')).to_contain_text('Проверенные стратегии · 1')
            page.get_by_text('Стратегии и проверяемые навыки',exact=True).click()
            page.get_by_text('Контрольные задачи с проверкой',exact=False).first.click()
            page.get_by_label('Название контрольной задачи').fill('Проверка точного ответа')
            page.get_by_label('Точный вопрос',exact=True).fill('Напиши художественную сцену встречи героев.')
            page.get_by_label('Ожидаемый результат').fill('Тестовый ответ <script>не исполняется</script>.\n\nТолько художественное описание.')
            page.get_by_role('button',name='Сохранить проверяемую задачу').click()
            expect(page.locator('#toolcontent')).to_contain_text('Контрольные задачи с проверкой · 1')
            page.get_by_text('Стратегии и проверяемые навыки',exact=True).click()
            page.get_by_text('Контрольные задачи с проверкой',exact=False).first.click()
            page.get_by_label('ID выполненного запроса').fill(request_id)
            page.get_by_role('button',name='Проверить существующий ответ').click()
            expect(page.locator('#toolcontent')).to_contain_text('Контрольные задачи с проверкой · 1')
            assert app.court_learning_state('maid')['controls'][0]['passed']==1
            page.get_by_text('Стратегии и проверяемые навыки',exact=True).click()
            page.get_by_text('Контрольные задачи с проверкой',exact=False).first.click()
            page.get_by_role('button',name='Выполнить в чате').click()
            expect(page.locator('#previewdialog')).to_be_visible()
            expect(page.locator('#confirm')).to_be_enabled()
            expect(page.locator('#previewtext')).to_contain_text('Напиши художественную сцену встречи героев.')
            assert len(provider.calls)==1
            page.locator('#confirm').click()
            expect(page.locator('#status')).to_contain_text('Ответ сохранён',timeout=15000)
            assert len(provider.calls)==2
            assert any(r.get('predeclared') and r.get('passed') for r in app.court_learning_state('maid')['controls'][0]['runs'])
            page.reload();page.locator('[data-node=maid]').click(force=True);expect(page.locator('.persona-scene')).to_be_visible()
            page.screenshot(path=str(Path(os.getenv('TENKA_SCREENSHOT_DIR',d))/'Tenka-3.0-scene.png'),full_page=True)
            page.locator('[data-agent=empress]').click();page.locator('#question').fill('Акира: найди источники; Кэйра: проверь безопасность')
            page.locator('#prepare').click();expect(page.locator('#confirm')).to_be_enabled()
            expect(page.locator('#court-suggestion')).to_be_visible()
            assert len(provider.calls)==2
            page.locator('#court-suggestion-button').click()
            expect(page.locator('#court-preview-plan')).to_be_visible()
            expect(page.locator('#confirm')).to_be_enabled()
            assert len(provider.calls)==2
            page.locator('#confirm').click();expect(page.locator('.message.assistant')).to_contain_text('Тестовый ответ',timeout=15000)
            page.locator('#court-transcripts').click();page.locator('#court-transcripts-list summary').first.click()
            expect(page.locator('#court-transcripts-list .court-dialogue-node[data-status=complete]').first).to_be_visible()
            expect(page.locator('#court-transcripts-list')).to_contain_text('Реальный доклад')
            assert page.locator('#court-transcripts-list .court-dialogue-node script').count()==0
            page.screenshot(path=str(Path(os.getenv('TENKA_SCREENSHOT_DIR',d))/'Tenka-3.0-reports.png'),full_page=True)
            page.locator('[data-close=court-transcripts-dialog]').click();page.locator('[data-agent=maid]').click();expect(page.locator('#court-transcripts')).to_be_hidden()
            page.locator('#question').fill('Представь художественную сцену: Мирай в утренней библиотеке.')
            page.locator('#prepare').click();expect(page.locator('#confirm')).to_be_enabled()
            page.locator('#persona-preview-settings summary').click();page.locator('#persona-mode').select_option('scene')
            expect(page.locator('#persona-mode-note')).to_contain_text('Художественная сцена')
            page.locator('#confirm').click();expect(page.locator('.persona-scene').last).to_contain_text('Свет незаметно',timeout=15000)
            page.screenshot(path=str(Path(os.getenv('TENKA_SCREENSHOT_DIR',d))/'Tenka-3.0-cinematic-demo.png'),full_page=True)
            assert not errors,errors
            browser.close()
        print('Persona browser: distinct voices, exact fiction mode, escaped scene, source-linked local lesson, calendar, mock browser reminders, local strategy/control tests, reload, actual court report cards, privacy passed')
    finally:srv.shutdown();srv.server_close()
