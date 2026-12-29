"""Exercise the local narrative continuity view and historical spoiler cutoff."""
import os,sys,tempfile,threading
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import App,handler,ThreadingHTTPServer
from playwright.sync_api import sync_playwright,expect

class LocalOnly:
    def __init__(self):self.calls=[]
    def complete(self,*args):self.calls.append(args);raise AssertionError('Life view must be local')
    def models(self,*args):raise AssertionError('Life view must not access the provider')

with tempfile.TemporaryDirectory() as d:
    provider=LocalOnly();app=App(Path(d)/'db',provider)
    novel=app.create_novel('Обещание королевы','Антон оказался во дворце.');nid=novel['novel']['id'];p1=novel['parts'][0]['id']
    first=app.save_novel_part(nid,p1,novel['parts'][0]['revision'],'Встреча','','Королева пообещала помочь.','Первое обещание.','');app.accept_novel_part(nid,p1,first['revision'])
    second=app.new_novel_part(nid,True);p2=second['id'];second=app.save_novel_part(nid,p2,second['revision'],'Выполненное обещание','','Королева сдержала слово.','Слово сдержано.','');app.accept_novel_part(nid,p2,second['revision']);draft=app.new_novel_part(nid,True)
    a=app.world_save(nid,'character',{'name':'Антон'})['characters'][0]['id'];b=app.world_save(nid,'character',{'name':'Королева'})['characters'][1]['id']
    app.world_save(nid,'relation',{'from_id':b,'to_id':a,'kind':'Доверие','detail':'Подозревает'});app.world_save(nid,'relation',{'from_id':b,'to_id':a,'kind':'Доверие','detail':'Начала верить','part_id':p1})
    srv=ThreadingHTTPServer(('127.0.0.1',0),handler(app));threading.Thread(target=srv.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE') or None,headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
            page=browser.new_page(viewport={'width':1440,'height':920});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('dialog',lambda x:x.accept())
            page.goto(f'http://127.0.0.1:{srv.server_port}/');page.locator('[data-node=writer]').click();page.locator('#open-novel-chat').click()
            expect(page.locator('#novel-name')).to_have_text('Обещание королевы');expect(page.locator('#novel-kicker')).to_have_text('ГЛАВА 3 / ЧАСТЬ 1');page.locator('#novel-life-tab').click()
            life=page.locator('#novel-life');expect(life).to_be_visible();expect(life.locator('.world-tab')).to_have_count(4);form=life.locator('.life-form')
            def tab(label):life.locator('.world-tab').filter(has_text=label).click()
            def add(name,historical=False):life.get_by_role('button',name=('Весь роман · добавить ' if historical else '+ Добавить ')+name,exact=True).click();expect(form).to_be_visible()
            def save():form.get_by_role('button',name='Сохранить запись').click();expect(form).to_have_count(0)
            add('состояние',True);form.get_by_label('Герой',exact=True).select_option(str(a));form.get_by_label('Источник').select_option(str(p1));form.get_by_label('Здоровье').fill('Ранен');form.get_by_label('Настроение').fill('Тревожен');form.get_by_label('Место',exact=True).fill('Лечебница');save()
            add('состояние');form.get_by_label('Герой',exact=True).select_option(str(a));form.get_by_label('Источник').select_option(str(p2));form.get_by_label('Здоровье').fill('Выздоровел');form.get_by_label('Настроение').fill('Спокоен');save()
            expect(life.locator('.life-card')).to_have_count(2);expect(life.locator('.life-card').filter(has_text='Выздоровел')).to_contain_text('Актуальное состояние');expect(life.locator('.life-card').filter(has_text='Ранен')).to_contain_text('Предыдущее состояние')
            tab('Отношения');expect(life.locator('.life-card')).to_have_count(2);expect(life.locator('.life-card').filter(has_text='Начала верить')).to_contain_text('Актуальное отношение')
            tab('Нити');add('нить');form.get_by_label('Название',exact=True).fill('Сдержать слово');form.get_by_label('Тип нити').select_option('promise');form.get_by_label('Открылась в части').select_option(str(p1));form.get_by_label('Целевая глава').fill('1');form.get_by_label('Замысел или обещание').fill('Помочь Антону');save()
            expect(life.locator('.life-alerts')).to_contain_text('Сдержать слово');expect(life.locator('.life-card')).to_contain_text('Срок прошёл')
            page.screenshot(path=str(Path(os.getenv('TENKA_SCREENSHOT_DIR',d))/'Tenka-1.3-hooks.png'),full_page=True)
            life.locator('.life-card').get_by_role('button',name='Изменить').click();form.get_by_label('Развязка подтверждена частью').select_option(str(p2));save();expect(life.locator('.life-card')).to_contain_text('Разрешена');expect(life.locator('.life-card')).to_contain_text('Выполненное обещание');expect(life.locator('.life-alerts')).to_have_count(0)
            tab('Развитие');add('перемену');form.get_by_label('Герой',exact=True).select_option(str(b));form.get_by_label('Черта характера').fill('Доверие');form.get_by_label('Раньше').fill('Подозрительная');form.get_by_label('Теперь').fill('Доверяет Антону');form.get_by_label('Источник перемены').select_option(str(p2));form.get_by_label('Причина перемены').fill('Убедилась в его поступках');save();expect(life.locator('.life-change')).to_contain_text('Доверяет Антону')
            page.screenshot(path=str(Path(os.getenv('TENKA_SCREENSHOT_DIR',d))/'Tenka-1.3-life.png'),full_page=True)
            # Before chapter 2, the chapter 2 resolution and development are invisible.
            life.get_by_label('Период развития').select_option('part');page.locator('#novel-toc .novel-part').filter(has_text='Выполненное обещание').click();expect(life.locator('.life-card')).to_have_count(0)
            tab('Нити');expect(life.locator('.life-card')).to_contain_text('Открыта');expect(life.locator('.life-card')).not_to_contain_text('Выполненное обещание');expect(life.locator('.life-card')).not_to_contain_text('Разрешена');expect(life.locator('.life-alerts')).to_contain_text('Сдержать слово');expect(life.locator('.life-card').get_by_role('button',name='Изменить')).to_have_count(0)
            tab('Состояния');expect(life.locator('.life-card')).to_have_count(1);expect(life.locator('.life-card')).to_contain_text('Ранен');expect(life.locator('.life-card')).not_to_contain_text('Выздоровел')
            life.get_by_label('Период развития').select_option('all');expect(life.locator('.life-card')).to_have_count(2);tab('Развитие');life.locator('.life-card').get_by_role('button',name='Изменить').click();form.get_by_role('button',name='Удалить').click();expect(life.locator('.life-card')).to_have_count(0)
            other=app.create_novel('Отдельный роман','Другой мир')['novel']['id'];assert not app.life_state(other)['states'];assert len(app.life_state(nid)['hooks'])==1
            page.locator('#novel-close').click();page.reload();page.locator('[data-node=writer]').click();page.locator('#open-novel-chat').click();expect(page.locator('#novel-name')).to_have_text('Обещание королевы');page.locator('#novel-life-tab').click();expect(life.locator('.life-card')).to_have_count(2)
            assert not provider.calls and not errors,(provider.calls,errors);browser.close()
        print('Life browser: states, relation history, overdue and resolved hooks, development edit/delete, historical cutoff/hidden resolution, isolation and restart passed; no provider calls')
    finally:srv.shutdown();srv.server_close()
