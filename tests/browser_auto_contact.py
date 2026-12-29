"""A first-contact clue requires neither a character nor a concept card."""
import os,sys,tempfile,threading
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import App,handler,ThreadingHTTPServer
from playwright.sync_api import sync_playwright,expect

class LocalOnly:
    def complete(self,*args):raise AssertionError('No model request permitted')
    def models(self,*args):raise AssertionError('No model request permitted')

with tempfile.TemporaryDirectory() as d:
    app=App(Path(d)/'db',LocalOnly());s=app.create_novel('Завтрак в другом мире','Антон оказался во дворце.');n=s['novel']['id'];p=s['parts'][0]['id']
    row=app.novel_part(n,p);row=app.save_novel_part(n,p,row['revision'],'Первый завтрак','','Мирай впервые попробовала блины.','Мирай попробовала новое блюдо.','');app.accept_novel_part(n,p,row['revision'])
    assert not app.world_state(n)['characters'];assert not app.realism_state(n)['records']
    row=app.new_novel_part(n,True);p2=row['id'];body='Мирай впервые попробовала блины.\nКоролева впервые попробовала блины.';app.save_novel_part(n,p2,row['revision'],'Второй завтрак','Герои завтракают',body,'','')
    srv=ThreadingHTTPServer(('127.0.0.1',0),handler(app));threading.Thread(target=srv.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE') or None,headless=True,args=['--no-sandbox','--disable-dev-shm-usage']);page=browser.new_page(viewport={'width':1440,'height':920});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto(f'http://127.0.0.1:{srv.server_port}/');page.locator('[data-node=writer]').click();page.locator('#open-novel-chat').click();expect(page.locator('#novel-name')).to_have_text('Завтрак в другом мире');badge=page.locator('#realism-auto-summary');expect(badge).to_contain_text('1',timeout=12000);badge.click();root=page.locator('#novel-realism');finding=root.locator('.realism-finding').filter(has_text='Автопамять · Глава 1');expect(finding).to_have_count(1);expect(finding).to_contain_text('Мирай впервые попробовала блины');expect(finding).to_contain_text('подсказкой памяти');expect(finding).not_to_contain_text('Королева впервые попробовала блины');finding.scroll_into_view_if_needed();page.screenshot(path=str(Path(os.getenv('TENKA_SCREENSHOT_DIR',d))/'Tenka-1.5-auto-contact.png'),full_page=True);assert not errors,errors;browser.close()
    finally:srv.shutdown();srv.server_close()
    print('Automatic first-contact browser: no cards, accepted quote supplies local hint and visible warning badge, no model calls')
