"""Exercise schema-driven realism records and explicit, read-only review."""
import os,sys,tempfile,threading
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import App,handler,ThreadingHTTPServer
from playwright.sync_api import sync_playwright,expect

BODY='Королева увидела компьютер. Она сразу поняла компьютер, компьютер, компьютер. Она быстро объяснила устройство компьютера Антону.'
class Mock:
    def __init__(self):self.calls=[]
    def models(self,key):return ['GigaChat/GigaChat-4-708B-A41']
    def complete(self,key,model,messages):
        self.calls.append(messages)
        return '[SRC:DRAFT] «Королева увидела компьютер.» — это наблюдение. [SRC:UNSENT] «неизвестная цитата» требует проверки.'
with tempfile.TemporaryDirectory() as d:
    provider=Mock();app=App(Path(d)/'db',provider)
    novel=app.create_novel('Земля и империя','Антон оказался во дворце.');nid=novel['novel']['id'];p1=novel['parts'][0]['id']
    first=app.save_novel_part(nid,p1,novel['parts'][0]['revision'],'Первый визит','','Антон пришёл во дворец.','Антон во дворце.','Королева · хвосты: 30');app.accept_novel_part(nid,p1,first['revision'])
    second=app.new_novel_part(nid,True);p2=second['id'];second=app.save_novel_part(nid,p2,second['revision'],'Первая встреча с устройством','','Королева услышала о компьютере.','Королева только услышала название.','');app.accept_novel_part(nid,p2,second['revision']);draft=app.new_novel_part(nid,True)
    draft=app.save_novel_part(nid,draft['id'],draft['revision'],'Новая сцена','Королева впервые видит компьютер.',BODY,'','Королева · хвосты: 31')
    app.world_save(nid,'character',{'name':'Антон'});q=app.world_save(nid,'character',{'name':'Королева'})['characters'][1]['id']
    srv=ThreadingHTTPServer(('127.0.0.1',0),handler(app));threading.Thread(target=srv.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE') or None,headless=True,args=['--no-sandbox','--disable-dev-shm-usage']);page=browser.new_page(viewport={'width':1440,'height':920});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('dialog',lambda x:x.accept())
            page.goto(f'http://127.0.0.1:{srv.server_port}/');page.locator('[data-node=writer]').click();page.locator('#settings').click();page.locator('#key').fill('mock-key');page.locator('#connect').click();expect(page.locator('#model option')).to_have_count(2);page.locator('#model').select_option('GigaChat/GigaChat-4-708B-A41');page.locator('[data-close=settingsdialog]').click()
            page.locator('#open-novel-chat').click();expect(page.locator('#novel-name')).to_have_text('Земля и империя');page.locator('#novel-realism-tab').click();real=page.locator('#novel-realism');expect(real).to_be_visible();form=real.locator('.realism-form')
            expect(real.get_by_label('Фильтр опор').locator('option')).to_have_count(22)
            def choose(kind):real.get_by_label('Фильтр опор').select_option(kind)
            def add(historical=False):real.get_by_role('button',name='Весь роман · добавить опору' if historical else '+ Добавить опору',exact=True).click();expect(form).to_be_visible()
            def save():form.get_by_role('button',name='Сохранить опору').click();expect(form).to_have_count(0)
            choose('magic');add(True);expect(form.get_by_label('Категория опоры')).to_have_value('magic');form.get_by_label('Название правила').fill('Порталы');form.get_by_label('Что делает магия').fill('Требует знакомой точки назначения.');form.get_by_label('Цена',exact=True).fill('Усталость');save();expect(real.locator('.realism-record')).to_contain_text('Авторская основа')
            choose('concept');add();form.get_by_label('Название понятия').fill('компьютер');form.get_by_label('Происхождение').select_option('earth');form.get_by_label('Определение').fill('Электронное устройство для обработки данных.');save()
            choose('exposure');add();form.get_by_label('Персонаж').select_option(str(q));form.get_by_label('Понятие',exact=True).fill('компьютер');form.get_by_label('Что произошло').select_option('heard');form.get_by_label('Источник').select_option(str(p2));form.get_by_label('Что именно увидел или услышал').fill('Только услышала название.');save();expect(real.locator('.realism-record')).to_contain_text('Принятая часть');expect(real.locator('.realism-record')).to_contain_text('Первая встреча с устройством')
            choose('scene_time');add();form.get_by_label('Источник').select_option(str(p1));form.get_by_label('Место',exact=True).fill('Дворец');form.get_by_label('Порядковый день истории').fill('0');form.get_by_label('Длительность сцены, минут').fill('12');save();real.locator('.realism-record summary').click();expect(real.locator('.realism-record')).to_contain_text('12')
            choose('theme');add();expect(form.get_by_label('Источник')).to_have_count(0);form.get_by_label('Тема',exact=True).fill('Доверие');save();expect(real.locator('.realism-record')).to_contain_text('Авторский план');real.locator('.realism-record').get_by_role('button',name='Изменить').click();form.get_by_role('button',name='Удалить').click();expect(real.locator('.realism-record')).to_have_count(0)
            choose('');expect(real.locator('.realism-record')).to_have_count(4);real.get_by_label('Поиск опор').fill('Порталы');expect(real.locator('.realism-record')).to_have_count(1);real.get_by_label('Поиск опор').fill('');expect(real.locator('.realism-record')).to_have_count(4)
            page.screenshot(path=str(Path(os.getenv('TENKA_SCREENSHOT_DIR',d))/'Tenka-1.4-realism.png'),full_page=True)
            real.get_by_label('Период опор').select_option('part');page.locator('#novel-toc .novel-part').filter(has_text='Первая встреча с устройством').click();choose('exposure');expect(real.locator('.realism-record')).to_have_count(0);page.locator('#novel-toc .novel-part').filter(has_text='Новая сцена').click();expect(real.locator('.realism-record')).to_have_count(1);expect(real.locator('.realism-record').get_by_role('button',name='Изменить')).to_have_count(0)
            real.locator('.world-tab').filter(has_text='Проверка сцены').click();expect(real.get_by_role('button',name='Проверить локально')).to_have_count(0);expect(real.locator('.realism-results')).to_be_visible();expect(real.locator('.realism-findings-head')).to_contain_text('Наблюдения');expect(real.locator('.realism-finding')).to_contain_text('До сцены: Королева · хвосты: 30');expect(real.locator('.realism-finding')).to_contain_text('В черновике: 31');assert not provider.calls
            page.screenshot(path=str(Path(os.getenv('TENKA_SCREENSHOT_DIR',d))/'Tenka-1.4-review.png'),full_page=True)
            real.get_by_role('button',name='Разбор через модель').click();expect(page.locator('#novel-preview-dialog')).to_be_visible();expect(page.locator('#novel-confirm')).to_be_enabled();expect(page.locator('#novel-preview-text')).to_contain_text('Проверка правдоподобия');expect(page.locator('#novel-preview-model')).to_contain_text('вызовов: 1');assert not provider.calls
            page.locator('#novel-confirm').click();expect(page.locator('#result-list')).to_contain_text('неизвестная цитата',timeout=12000);expect(page.locator('#part-body')).to_have_value(BODY);assert len(provider.calls)==1
            proof=page.locator('.realism-proof');expect(proof.locator('summary')).to_contain_text('1/2');proof.locator('summary').click();expect(proof).to_contain_text('Цитата совпала');expect(proof).to_contain_text('Не подтверждено')
            assert len(app.realism_state(nid)['records'])==4;other=app.create_novel('Отдельный роман','Другой мир')['novel']['id'];assert not app.realism_state(other)['records'];assert not errors,errors;browser.close()
        print('Realism browser: 21 schema kinds, dynamic fields/source/author plan, search, delete, temporal scope, local signals, explicit one-call review + matched/unmatched evidence, unchanged manuscript, isolated novel; passed')
    finally:srv.shutdown();srv.server_close()
