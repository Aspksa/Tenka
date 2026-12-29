"""The author's familiar scenario: different characters know different things."""
import os,sys,tempfile,threading
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import App,handler,ThreadingHTTPServer
from playwright.sync_api import sync_playwright,expect

class LocalOnly:
    def complete(self,*args):raise AssertionError('No model request permitted')
    def models(self,*args):raise AssertionError('No model request permitted')

with tempfile.TemporaryDirectory() as d:
    app=App(Path(d)/'db',LocalOnly());s=app.create_novel('Завтрак в другом мире','Антон оказался во дворце. Местные жители узнают земные блюда.');n=s['novel']['id'];p=s['parts'][0]['id']
    mirai=app.world_save(n,'character',{'name':'Мирай'})['characters'][0]['id'];app.world_save(n,'character',{'name':'Королева'});app.world_save(n,'character',{'name':'Антон'})
    app.realism_save(n,'concept',{'name':'блины','origin':'earth','description':'Тонкие круглые изделия из теста.','equivalents':'Местные лепёшки — похожи, но название неизвестно.'})
    row=app.novel_part(n,p);row=app.save_novel_part(n,p,row['revision'],'Незнакомое слово','','— Приготовлю блины, — сказал Антон. Мирай удивилась: она слышала это слово впервые.','Мирай впервые услышала слово блины.','');app.accept_novel_part(n,p,row['revision'])
    app.realism_save(n,'exposure',{'character_id':mirai,'concept':'блины','mode':'heard','detail':'Услышала название от Антона; ещё не знает вкус.'},part_id=p)
    row=app.new_novel_part(n,True);p2=row['id'];row=app.save_novel_part(n,p2,row['revision'],'Первый завтрак','','Мирай впервые попробовала блины. Ей понравился вкус.','Мирай попробовала блины.','');app.accept_novel_part(n,p2,row['revision'])
    app.realism_save(n,'exposure',{'character_id':mirai,'concept':'блины','mode':'tried','detail':'Попробовала блины за завтраком.'},part_id=p2)
    row=app.new_novel_part(n,True);p3=row['id'];body='Мирай впервые попробовала блины.\nКоролева впервые попробовала блины.';app.save_novel_part(n,p3,row['revision'],'Второй завтрак','Герои завтракают',body,'','')
    findings=app.realism_review(n,p3)['findings'];contacts=[f for f in findings if f['kind']=='first-contact'];assert len(contacts)==1,contacts;assert 'Мирай' in contacts[0]['excerpt'] and contacts[0]['source']['part_id']==p2,contacts
    srv=ThreadingHTTPServer(('127.0.0.1',0),handler(app));threading.Thread(target=srv.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE') or None,headless=True,args=['--no-sandbox','--disable-dev-shm-usage']);page=browser.new_page(viewport={'width':1440,'height':920});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto(f'http://127.0.0.1:{srv.server_port}/');page.locator('[data-node=writer]').click();page.locator('#open-novel-chat').click();expect(page.locator('#novel-name')).to_have_text('Завтрак в другом мире');page.locator('#novel-realism-tab').click();root=page.locator('#novel-realism');root.locator('.world-tab').filter(has_text='Проверка сцены').click();root.get_by_role('button',name='Проверить локально').click();warning=root.locator('.realism-finding').filter(has_text='Первый контакт с неизвестной вещью');expect(warning).to_have_count(1);expect(warning).to_contain_text('Мирай впервые попробовала блины');expect(warning).not_to_contain_text('Королева впервые попробовала блины');expect(warning).to_contain_text('Первый завтрак');warning.scroll_into_view_if_needed();page.screenshot(path=str(Path(os.getenv('TENKA_SCREENSHOT_DIR',d))/'Tenka-1.4-blini.png'),full_page=True);assert not errors,errors;browser.close()
    finally:srv.shutdown();srv.server_close()
    print('First contact browser: heard then tried, repeat first-time warning only for Mirai, queen unaffected, no provider calls')
