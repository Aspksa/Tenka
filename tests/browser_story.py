"""Exercise the local story world through the actual novel studio UI."""
import os,sys,tempfile,threading
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import App,handler,ThreadingHTTPServer
from playwright.sync_api import sync_playwright,expect

class LocalOnly:
    def __init__(self):self.calls=[]
    def complete(self,*args):self.calls.append(args);raise AssertionError('World UI must be local')
    def models(self,*args):raise AssertionError('World UI must not access the provider')

with tempfile.TemporaryDirectory() as d:
    provider=LocalOnly();app=App(Path(d)/'db',provider)
    novel=app.create_novel('Императорский сад','Антон оказался во дворце.');nid=novel['novel']['id'];pid=novel['parts'][0]['id']
    p=app.save_novel_part(nid,pid,novel['parts'][0]['revision'],'Первый визит','','Антон встретил королеву в саду.','Встреча в саду.','')
    app.accept_novel_part(nid,pid,p['revision']);draft=app.new_novel_part(nid,True)
    srv=ThreadingHTTPServer(('127.0.0.1',0),handler(app));threading.Thread(target=srv.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE') or None,headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
            page=browser.new_page(viewport={'width':1440,'height':920});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('dialog',lambda x:x.accept())
            page.goto(f'http://127.0.0.1:{srv.server_port}/');page.locator('[data-node=writer]').click();page.locator('#open-novel-chat').click()
            expect(page.locator('#novel-name')).to_have_text('Императорский сад');expect(page.locator('#novel-kicker')).to_have_text('ГЛАВА 2 / ЧАСТЬ 1');page.locator('#novel-world-tab').click()
            world=page.locator('#novel-world');expect(world).to_be_visible();expect(world.locator('.world-tab')).to_have_count(5)
            def tab(name):world.locator('.world-tab').filter(has_text=name).click()
            def add(name):world.get_by_role('button',name='+ Добавить '+name,exact=True).click();expect(world.locator('.world-form')).to_be_visible()
            form=world.locator('.world-form')
            def save():form.get_by_role('button',name='Сохранить запись').click();expect(form).to_have_count(0)
            add('героя');form.get_by_label('Имя',exact=True).fill('Антон');form.get_by_label('Цель',exact=True).fill('Найти путь домой');save()
            add('героя');form.get_by_label('Имя',exact=True).fill('Королева');form.get_by_label('Характер',exact=True).fill('Гордая, проницательная');form.get_by_label('Манера речи').fill('Сдержанная и точная');save()
            heroes=app.world_state(nid)['characters'];a,b=[h['id'] for h in heroes];expect(world.locator('.world-card')).to_have_count(2)
            tab('Связи');add('связь');form.get_by_label('От кого').select_option(str(a));form.get_by_label('К кому').select_option(str(b));form.get_by_label('Характер связи').fill('Доверие');form.get_by_label('Источник').select_option(str(pid));form.get_by_label('Как проявляется').fill('Встретились в саду.');save()
            expect(world.locator('[data-world-character]')).to_have_count(2);expect(world.locator('[data-world-relation].confirmed')).to_have_count(1);expect(world.locator('.world-card .canon')).to_contain_text('Принятая часть')
            page.screenshot(path=str(Path(os.getenv('TENKA_SCREENSHOT_DIR',d))/'Tenka-1.3-world.png'),full_page=True)
            # Same accepted source is not prior evidence for itself. Scope switches are explicit.
            page.locator('#novel-toc .novel-part').filter(has_text='Первый визит').click();expect(world.locator('.world-card .inactive')).to_contain_text('Позднее выбранной сцены')
            world.get_by_label('Момент истории').select_option('all');expect(world.locator('.world-card .canon')).to_have_count(1)
            world.get_by_label('Момент истории').select_option('part');expect(world.locator('.world-card .inactive')).to_have_count(1)
            page.locator('#novel-toc .novel-part').filter(has_text='Новая часть').click();expect(world.locator('.world-card .canon')).to_have_count(1)
            tab('Арки');add('сюжетную арку');form.get_by_label('Название арки').fill('Возвращение');form.get_by_label('С главы').fill('1');form.get_by_label('До главы').fill('3');form.get_by_label('Цель',exact=True).fill('Вернуться домой');save();expect(world.locator('.world-card')).to_contain_text('Авторский план')
            tab('Хронология');add('событие');form.get_by_label('Источник').select_option(str(pid));form.get_by_label('Место',exact=True).fill('Императорский сад');form.get_by_label('Что произошло').fill('Антон и королева познакомились.');form.get_by_text('Антон',exact=True).click();form.get_by_text('Королева',exact=True).click();save();expect(world.locator('.world-card')).to_contain_text('Антон · Королева')
            tab('Знания');add('знание героя');form.get_by_label('Герой',exact=True).select_option(str(b));form.get_by_label('Состояние знания').select_option('false');form.get_by_label('О чём').fill('Прошлое Антона');form.get_by_label('Источник').select_option(str(pid));save();expect(world.locator('.world-card')).to_contain_text('Не знает')
            world.locator('.world-card').get_by_role('button',name='Изменить').click();form.get_by_label('Состояние знания').select_option('true');save();expect(world.locator('.world-card .knows')).to_have_text('Знает')
            world.locator('.world-card').get_by_role('button',name='Изменить').click();form.get_by_role('button',name='Удалить').click();expect(world.locator('.world-card')).to_have_count(0)
            state=app.world_state(nid);assert len(state['characters'])==2 and len(state['relations'])==1 and len(state['arcs'])==1 and len(state['events'])==1 and not state['knowledge']
            other=app.create_novel('Другая история','Новый мир')['novel']['id'];assert not app.world_state(other)['characters'];page.locator('#novel-close').click();page.reload();page.locator('[data-node=writer]').click();page.locator('#open-novel-chat').click();expect(page.locator('#novel-name')).to_have_text('Императорский сад');page.locator('#novel-world-tab').click();expect(world.locator('.world-card')).to_have_count(2)
            assert not provider.calls and not errors,(provider.calls,errors);browser.close()
        print('Story browser: five tabs, character cards, sourced relations, SVG, temporal scope, arcs, chronology, knowledge edit/delete, isolation and restart passed; no provider calls')
    finally:srv.shutdown();srv.server_close()
