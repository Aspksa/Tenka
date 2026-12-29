"""Local accepted-scene suggestions, exact source decisions and no model calls."""
import os,sys,tempfile,threading
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import App,handler,ThreadingHTTPServer
from playwright.sync_api import sync_playwright,expect
BODY='Королева впервые услышала слово компьютер. Королева знала компьютер. Антон вошёл в сад.\n\nКоролева · хвосты: 31'
class LocalOnly:
    def __init__(self):self.calls=[]
    def complete(self,*args):self.calls.append(args);raise AssertionError('Local memory must not call model')
    def models(self,*args):raise AssertionError('Local memory must not call provider')
with tempfile.TemporaryDirectory() as d:
    provider=LocalOnly();app=App(Path(d)/'db',provider);n=app.create_novel('Обещание и канон','Новый мир');nid=n['novel']['id'];p=n['parts'][0]
    q=app.world_save(nid,'character',{'name':'Королева'})['characters'][0]['id'];app.realism_save(nid,'concept',{'name':'компьютер','origin':'earth','description':'Устройство для данных'});app.world_save(nid,'knowledge',{'character_id':q,'topic':'компьютер','known':False,'detail':'Не знает устройства'});n=app.novel_state(nid);app.save_novel(nid,n['novel']['revision'],'Обещание и канон','Новый мир','Королева · хвосты: 30');p=app.save_novel_part(nid,p['id'],p['revision'],'Встреча','',BODY,'Встреча и услышанное название.','')
    srv=ThreadingHTTPServer(('127.0.0.1',0),handler(app));threading.Thread(target=srv.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE') or None,headless=True,args=['--no-sandbox','--disable-dev-shm-usage']);page=browser.new_page(viewport={'width':1440,'height':920});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('dialog',lambda x:x.accept());page.goto(f'http://127.0.0.1:{srv.server_port}/');page.locator('[data-node=writer]').click();page.locator('#open-novel-chat').click();expect(page.locator('#part-body')).to_have_value(BODY);page.locator('#novel-accept').click();expect(page.locator('#part-state')).to_have_text('Принято')
            # Extraction is automatic on acceptance, including exact quote conflicts.
            expect(page.locator('#novel-memory-tab')).to_contain_text('Память · 5');page.locator('#novel-memory-tab').click();memory=page.locator('#auto-memory');expect(memory.locator('.auto-memory-section')).to_be_visible();expect(memory.locator('.auto-memory-index')).to_contain_text('1 из 1');expect(memory.locator('.auto-memory-conflict')).to_have_count(2)
            page.screenshot(path=str(Path(os.getenv('TENKA_SCREENSHOT_DIR',d))/'Tenka-1.5-memory.png'),full_page=True)
            conflict=memory.locator('.auto-memory-card').filter(has_text='Возможный факт: Королева · хвосты');expect(conflict).to_contain_text('31');expect(conflict).to_contain_text('30');conflict.scroll_into_view_if_needed();page.screenshot(path=str(Path(os.getenv('TENKA_SCREENSHOT_DIR',d))/'Tenka-1.5-memory-conflict.png'),full_page=True);conflict.get_by_label('Уточнение противоречия').fill('В этой сцене 31 — ошибка записи; канон остаётся 30.');conflict.get_by_role('button',name='Сохранить уточнение').click();expect(memory).to_contain_text('Уточнение сохранено в памяти');expect(page.locator('#novel-memory-tab')).to_contain_text('Память · 4')
            event=memory.locator('.auto-memory-card').filter(has_text='Антон вошёл в сад.');event.get_by_role('button',name='Подтвердить в памяти').click();expect(memory).to_contain_text('Источник подтверждён в памяти');expect(page.locator('#novel-memory-tab')).to_contain_text('Память · 3')
            # A different suggestion remains separate: rejecting one matching
            # quote is not a silent approval of every other source.
            contact=memory.locator('.auto-memory-card').filter(has_text='Первый контакт по тексту');contact.get_by_role('button',name='Отклонить').click();expect(memory).to_contain_text('Источник отклонён');expect(page.locator('#novel-memory-tab')).to_contain_text('Память · 2')
            state=app.auto_memory_state(nid);assert state['counts']['resolved']==1 and state['counts']['approved']==1 and state['counts']['dismissed']==1
            assert app.novel_state(nid)['canon'][0]['value']=='30';assert app.novel_part(nid,p['id'])['body']==BODY
            # Simulate the upgrade of a large existing manuscript whose local
            # acceptance index is absent. The visible Memory view continues
            # bounded local batches without a repeated manual button.
            old=app.create_novel('Старый роман','Большая история');oldid=old['novel']['id'];entry=old['parts'][0]
            for i in range(65):
                saved=app.save_novel_part(oldid,entry['id'],entry['revision'],'Часть '+str(i+1),'','Антон вошёл в сад.','Антон пришёл.','');app.accept_novel_part(oldid,saved['id'],saved['revision'])
                if i<64:entry=app.new_novel_part(oldid,False)
            with app.db() as c:c.execute('DELETE FROM novel_auto_index WHERE novel_id=?',(oldid,))
            page.locator('#novel-close').click();page.locator('#open-novel-chat').click();page.locator('.novel-book').filter(has_text='Старый роман').click();expect(page.locator('#novel-name')).to_have_text('Старый роман');page.locator('#novel-memory-tab').click();expect(memory.locator('.auto-memory-index')).to_contain_text('65 из 65',timeout=20000);expect(memory.get_by_role('button',name='Обработать следующие')).to_have_count(0)
            assert not provider.calls and not errors,(provider.calls,errors);browser.close()
        print('Auto memory browser: automatic extraction at acceptance, exact source/conflict, resolve/approve/dismiss, badge counts, canon and manuscript unchanged, automatic bounded backfill of 65 parts, zero provider calls; passed')
    finally:srv.shutdown();srv.server_close()
