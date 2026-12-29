"""Long-chapter UI: one explicit scene at a time; no automatic Cloud generation."""
import os,sys,tempfile,threading
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import App,handler,ThreadingHTTPServer
from playwright.sync_api import sync_playwright,expect
class Mock:
    def __init__(self):self.calls=[]
    def models(self,key):return ['GigaChat/GigaChat-4-708B-A41']
    def complete(self,key,model,messages):self.calls.append(messages);return 'Королева остановилась у окна.'
with tempfile.TemporaryDirectory() as d:
    provider=Mock();app=App(Path(d)/'db',provider);n=app.create_novel('Длинная глава','Антон оказался во дворце.');nid=n['novel']['id'];pid=n['parts'][0]['id']
    srv=ThreadingHTTPServer(('127.0.0.1',0),handler(app));threading.Thread(target=srv.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE') or None,headless=True,args=['--no-sandbox','--disable-dev-shm-usage']);page=browser.new_page(viewport={'width':1440,'height':920});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('dialog',lambda x:x.accept());page.goto(f'http://127.0.0.1:{srv.server_port}/');page.locator('[data-node=writer]').click();page.locator('#settings').click();page.locator('#key').fill('mock-key');page.locator('#connect').click();expect(page.locator('#model option')).to_have_count(2);page.locator('#model').select_option('GigaChat/GigaChat-4-708B-A41');page.locator('[data-close=settingsdialog]').click();page.locator('#open-novel-chat').click();expect(page.locator('#novel-name')).to_have_text('Длинная глава')
            page.locator('#chapter-plan-tools>summary').click();form=page.locator('.chapter-create-form');expect(form).to_be_visible();form.get_by_label('Цель, слов').fill('9000');form.get_by_label('Количество сцен').fill('15');form.get_by_label('Замысел длинной главы').fill('Антон знакомится с императорским двором.');form.get_by_role('button',name='Создать план главы').click();expect(page.locator('#long-chapter-progress')).to_be_visible();expect(page.locator('#long-chapter-progress')).to_contain_text('0 / 15 сцен принято');assert not provider.calls
            plan=app.long_chapter_state(nid,pid);assert plan['plan']['target_words']==9000 and len(plan['scenes'])==15 and plan['scenes'][0]['part_id']==pid
            # Optional future scene editing stays inside a collapsed plan.
            planview=page.locator('#long-chapter-plan');expect(planview.locator('.chapter-scene-row')).to_have_count(15);planview.locator('.chapter-scene-list>summary').click();row=planview.locator('.chapter-scene-row').nth(1);row.locator('summary').click();row.get_by_role('button',name='Изменить задание').click();edit=planview.locator('.chapter-scene-edit');edit.get_by_label('Название будущей сцены').fill('Знакомство в саду');edit.get_by_label('Задание будущей сцены').fill('Антон встречает горничную у входа.');edit.get_by_role('button',name='Сохранить сцену').click();expect(edit).to_have_count(0);assert app.long_chapter_state(nid,pid)['scenes'][1]['title']=='Знакомство в саду'
            page.locator('#chapter-plan-tools>summary').click();page.locator('#part-body').fill('Антон вошёл в сад.');page.locator('#part-facts-settings summary').click();page.locator('#part-summary').fill('Антон пришёл.');expect(page.locator('#part-save-state')).to_have_text('Сохранено локально',timeout=8000);page.locator('#novel-accept').click();expect(page.locator('#part-state')).to_have_text('Принято');expect(page.locator('#long-chapter-progress')).to_contain_text('1 / 15 сцен принято');expect(page.locator('#long-chapter-progress')).to_contain_text('4 / 9');expect(page.locator('#novel-next-part')).to_have_text('Продолжить роман ✦');expect(page.locator('#novel-next-chapter')).to_be_hidden()
            page.locator('#long-chapter-progress').scroll_into_view_if_needed();page.screenshot(path=str(Path(os.getenv('TENKA_SCREENSHOT_DIR',d))/'Tenka-1.5-chapter.png'),full_page=True)
            page.locator('#novel-next-part').click();expect(page.locator('#novel-preview-dialog')).to_be_visible();expect(page.locator('#novel-confirm')).to_be_enabled();expect(page.locator('#novel-preview-note')).to_contain_text('сцена: Знакомство в саду');assert not provider.calls
            expect(page.locator('#part-title')).to_have_value('Знакомство в саду');expect(page.locator('#part-body')).to_have_value('');page.locator('#novel-confirm').click();expect(page.locator('#result-list')).to_contain_text('Королева остановилась у окна.',timeout=12000);assert len(provider.calls)==1;expect(page.locator('#part-body')).to_have_value('');assert len(app.novel_state(nid)['parts'])==2 and app.novel_state(nid)['parts'][-1]['status']=='draft'
            # Complete the remaining planned scenes locally, then verify the
            # main action cannot append an extra scene to a finished chapter.
            page.locator('#novel-close').click();last=app.novel_state(nid)['parts'][-1]
            for i in range(2,16):
                p=app.novel_part(nid,last['id']);p=app.save_novel_part(nid,p['id'],p['revision'],p['title'],p['intent'],'Антон продолжил путь.','Продолжение пути.','');app.accept_novel_part(nid,p['id'],p['revision']);last=app.novel_state(nid)['parts'][-1]
                if i<15:
                    app.long_chapter_next(nid,last['id'],last['revision']);last=app.novel_state(nid)['parts'][-1]
            assert app.long_chapter_state(nid,last['id'])['plan']['status']=='complete'
            page.reload();page.locator('[data-node=writer]').click();page.locator('#open-novel-chat').click();expect(page.locator('#long-chapter-progress')).to_contain_text('15 / 15 сцен принято');expect(page.locator('#long-chapter-progress')).to_contain_text('Ниже ориентира');expect(page.locator('#novel-next-part')).to_be_hidden();expect(page.locator('#novel-next-chapter')).to_have_text('Продолжить роман ✦')
            page.locator('#novel-next-chapter').click();expect(page.locator('#novel-preview-dialog')).to_be_visible();expect(page.locator('#novel-confirm')).to_be_enabled();expect(page.locator('#novel-kicker')).to_have_text('ГЛАВА 2 / ЧАСТЬ 1');assert len(provider.calls)==1;assert len(app.novel_state(nid)['parts'])==16
            page.locator('[data-close=novel-preview-dialog]').click();expect(page.locator('#part-body')).to_have_value('')
            assert not errors,errors;browser.close()
        print('Long chapter browser: 9000/15 targets, 15 linked plan scenes, future edit, actual progress, explicit one-next-scene preview and one mock call, completed-plan next chapter, no automatic accept/apply; passed')
    finally:srv.shutdown();srv.server_close()
