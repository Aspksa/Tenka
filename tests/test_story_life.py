import json,tempfile,time,unittest
from pathlib import Path
from server import App
from story_life import StoryLifeMixin,MAX_CONTEXT

if issubclass(App,StoryLifeMixin):LifeApp=App
else:
    class LifeApp(StoryLifeMixin,App):
        def __init__(self,path,provider=None):
            super().__init__(path,provider)
            with self.db() as c:self.init_story_life(c)


class Mock:
    def __init__(self):self.calls=[]
    def models(self,key):return ['mock']
    def complete(self,*args):self.calls.append(args);return 'Сцена.'


class StoryLifeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'db';self.provider=Mock();self.a=LifeApp(self.path,self.provider)
    def tearDown(self):self.tmp.cleanup()
    def novel(self,title='Роман'):
        out=self.a.create_novel(title,'Волшебный мир');n=out['novel']['id'];return n,self.a.novel_part(n,out['parts'][0]['id'])
    def accept(self,n,p,body='Сцена'):
        p=self.a.save_novel_part(n,p['id'],p['revision'],p['title'],'',body,'Краткое содержание','')
        self.a.accept_novel_part(n,p['id'],p['revision']);return self.a.novel_part(n,p['id'])
    def character(self,n,name,part_id=None):
        rows=self.a.world_save(n,'character',{'name':name,'part_id':part_id})['characters']
        return next(r['id'] for r in rows if r['name']==name)
    def context(self,n,p,q=''):
        with self.a.db() as c:return self.a.life_context(c,self.a._novel(c,n),self.a._part(c,n,p['id']),q)
    def test_isolation_validation_no_cascade(self):
        n,p=self.novel();n2,p2=self.novel('Чужая книга');hero=self.character(n,'Антон');other=self.character(n2,'СЕКРЕТ')
        with self.assertRaises(ValueError):self.a.life_save(n,'state',{'character_id':other,'health':'ранен'})
        with self.assertRaises(ValueError):self.a.life_save(n,'state',{'character_id':hero,'health':'ранен','part_id':p['id']})
        self.accept(n2,p2)
        with self.assertRaises(ValueError):self.a.life_save(n,'state',{'character_id':hero,'health':'ранен','part_id':p2['id']})
        with self.assertRaises(ValueError):self.a.life_save(n,'state',{'character_id':hero})
        with self.assertRaises(ValueError):self.a.life_save(n,'hook',{'title':'Тайна','kind':'unknown'})
        with self.assertRaises(ValueError):self.a.life_save(n,'development',{'character_id':hero,'trait':'Характер','before':'тихий','after':'тихий','part_id':p['id']})
        state=self.a.life_save(n,'state',{'character_id':hero,'health':'здоров'})['states'][0]
        self.assertTrue(state['effective'])
        with self.assertRaises(ValueError):self.a.life_delete(n2,'state',state['id'])
        with self.assertRaises(ValueError):self.a.world_delete(n,'character',hero)
        self.assertNotIn('СЕКРЕТ',json.dumps(self.context(n,p),ensure_ascii=False))
        self.a.life_delete(n,'state',state['id']);self.a.world_delete(n,'character',hero)
    def test_timeline_latest_partial_state_and_future_excluded(self):
        n,p=self.novel();hero=self.character(n,'Антон')
        base=self.a.life_save(n,'state',{'character_id':hero,'health':'здоров','clothes':'чёрная мантия'})['states'][0]
        p=self.accept(n,p)
        self.a.life_save(n,'state',{'character_id':hero,'health':'ранен','location':'лес','part_id':p['id']})
        p2=self.a.new_novel_part(n,True)
        ctx=self.context(n,p,'Антон');self.assertEqual(ctx['states'][0]['health'],'здоров')
        ctx=self.context(n,p2,'Антон');self.assertEqual(ctx['states'][0]['health'],'ранен');self.assertEqual(ctx['states'][0]['clothes'],'чёрная мантия');self.assertEqual(ctx['states'][0]['carried_sources']['clothes']['record_id'],base['id'])
        p2=self.accept(n,p2)
        self.a.life_save(n,'state',{'character_id':hero,'health':'Здоров будущий секрет','part_id':p2['id']})
        self.assertNotIn('будущий секрет',json.dumps(self.context(n,p2,'Антон'),ensure_ascii=False))
        self.assertNotIn('будущий секрет',json.dumps(self.a.life_state(n,p2['id']),ensure_ascii=False))
    def test_open_hook_future_resolution_mask_and_overdue(self):
        n,p=self.novel();p=self.accept(n,p)
        hook={'title':'Старинный ключ','detail':'Антон обещал вернуть ключ','kind':'promise','opened_part_id':p['id'],'target_chapter':1}
        row=self.a.life_save(n,'hook',hook)['hooks'][0];self.assertEqual(row['status'],'open')
        p2=self.a.new_novel_part(n,True);s=self.a.life_state(n);self.assertEqual(s['alerts'][0]['status'],'needs_review');self.assertTrue(s['hooks'][0]['overdue'])
        p2=self.accept(n,p2);hook['resolved_part_id']=p2['id'];self.a.life_save(n,'hook',hook,row['id'])
        self.assertEqual(self.a.life_state(n)['hooks'][0]['status'],'resolved')
        self.assertEqual(self.a.life_state(n)['alerts'],[])
        old=self.a.life_state(n,p2['id'])['hooks'][0];self.assertEqual(old['status'],'open');self.assertIsNone(old['resolved_part_id']);self.assertIsNone(old['resolution_source'])
        self.assertEqual(self.context(n,p2,'ключ')['hooks'][0]['status'],'open')
        self.assertNotIn('resolved_part_id',self.context(n,p2,'ключ')['hooks'][0]);self.assertNotIn('resolution_source',self.context(n,p2,'ключ')['hooks'][0])
        p3=self.a.new_novel_part(n,True);self.assertEqual(self.context(n,p3,'ключ')['hooks'],[])
        with self.assertRaises(ValueError):self.a.life_save(n,'hook',{**hook,'detail':'Спойлер закрытия'},row['id'])
    def test_resolved_hook_reopen_stale_and_reconfirm(self):
        n,p=self.novel();p=self.accept(n,p)
        hook={'title':'Ключ','kind':'clue','opened_part_id':p['id'],'target_chapter':2}
        entry=self.a.life_save(n,'hook',hook)['hooks'][0]
        close=self.a.new_novel_part(n,True);close=self.accept(n,close)
        hook['resolved_part_id']=close['id'];self.a.life_save(n,'hook',hook,entry['id'])
        self.a.reopen_novel_part(n,close['id'],close['revision']);state=self.a.life_state(n)['hooks'][0]
        self.assertEqual(state['status'],'open');self.assertEqual(state['resolution_source']['reason'],'source_reopened')
        with self.assertRaises(ValueError):self.a.life_save(n,'hook',hook,entry['id'])
        close=self.accept(n,self.a.novel_part(n,close['id']),'Новая развязка')
        state=self.a.life_state(n)['hooks'][0];self.assertEqual(state['status'],'open');self.assertEqual(state['resolution_source']['reason'],'source_changed')
        self.a.life_save(n,'hook',hook,entry['id']);self.assertEqual(self.a.life_state(n)['hooks'][0]['status'],'resolved')
    def test_development_and_relation_history_cutoff(self):
        n,p=self.novel();hero=self.character(n,'Антон');other=self.character(n,'Лиса')
        self.a.world_save(n,'relation',{'from_id':hero,'to_id':other,'kind':'доверие','detail':'Незнакомы'})
        p=self.accept(n,p)
        self.a.world_save(n,'relation',{'from_id':hero,'to_id':other,'kind':'доверие','detail':'Стали друзьями','part_id':p['id']})
        self.a.life_save(n,'development',{'character_id':hero,'trait':'Уверенность','before':'робкий','after':'решительный','detail':'Спас друга','part_id':p['id']})
        old=self.context(n,p,'Антон доверие');self.assertEqual(old['developments'],[]);self.assertEqual([x['detail'] for x in old['relations']],['Незнакомы'])
        nxt=self.a.new_novel_part(n,True);ctx=self.context(n,nxt,'Антон доверие уверенность');self.assertEqual(ctx['developments'][0]['after'],'решительный')
        self.assertEqual({x['detail'] for x in ctx['relations']},{'Незнакомы','Стали друзьями'})
        self.assertFalse(next(x for x in ctx['relations'] if x['detail']=='Незнакомы')['effective'])
        self.assertEqual([r['detail'] for r in self.a.life_state(n)['relations']],['Незнакомы','Стали друзьями'])
    def test_300_chapters_rank_and_plan_alert(self):
        n,p=self.novel();hero=self.character(n,'Антон');p=self.accept(n,p)
        data={'character_id':hero,'trait':'Тайный артефакт','before':'Не знал','after':'Знал лунный амулет','part_id':p['id']}
        entry=self.a.life_save(n,'development',data)['developments'][0]
        self.a.world_save(n,'arc',{'title':'Амулет','goal':'найти','status':'planned','from_chapter':1,'to_chapter':10})
        self.a.life_save(n,'hook',{'title':'Завязка без сцены','detail':'Авторский план','kind':'thread','target_chapter':2})
        now=int(time.time())
        with self.a.db() as c:c.executemany("INSERT INTO novel_parts(novel_id,chapter,part,title,body,summary,status,created,updated) VALUES(?,?,1,?,'Сцена','Обычная прогулка','accepted',?,?)",[(n,i,'Глава '+str(i),now,now) for i in range(2,301)])
        with self.a.db() as c:
            # Hundreds of later irrelevant records must not hide an old match.
            rows=[]
            for i,r in enumerate(c.execute('SELECT id,revision FROM novel_parts WHERE novel_id=? AND chapter>1 ORDER BY chapter',(n,))):
                value={'character_id':hero,'trait':'Повседневность '+str(i),'before':'утро','after':'вечер','detail':'Обычная прогулка','part_id':r['id']}
                rows.append((n,json.dumps(value,ensure_ascii=False),hero,r['id'],r['revision'],now,now))
            c.executemany("INSERT INTO story_life_records(novel_id,record_type,data,character_id,source_part_id,source_revision,created,updated) VALUES(?,'development',?,?,?,?,?,?)",rows)
        nxt=self.a.new_novel_part(n,True);self.assertEqual(nxt['chapter'],301)
        ctx=self.context(n,nxt,'Лунный амулет');self.assertTrue(any(x['id']==entry['id'] and x['source']['chapter']==1 for x in ctx['developments']));self.assertLessEqual(len(json.dumps(ctx,ensure_ascii=False)),MAX_CONTEXT)
        state=self.a.life_state(n);self.assertEqual({r['kind'] for r in state['alerts']},{'arc','hook'});self.assertEqual(state['hooks'][0]['provenance'],'author_plan')
    def test_reopened_state_and_development_sources(self):
        n,p=self.novel();hero=self.character(n,'Антон');p=self.accept(n,p)
        state={'character_id':hero,'health':'ранен','part_id':p['id']}
        development={'character_id':hero,'trait':'Характер','before':'робкий','after':'сильный','part_id':p['id']}
        sid=self.a.life_save(n,'state',state)['states'][0]['id'];did=self.a.life_save(n,'development',development)['developments'][0]['id']
        self.a.reopen_novel_part(n,p['id'],p['revision']);overview=self.a.life_state(n)
        self.assertFalse(overview['states'][0]['active']);self.assertFalse(overview['developments'][0]['active'])
        p=self.accept(n,self.a.novel_part(n,p['id']),'Новая сцена');draft=self.a.new_novel_part(n)
        self.assertEqual(self.context(n,draft,'Антон')['states'],[]);self.assertEqual(self.context(n,draft,'Антон')['developments'],[])
        self.a.life_save(n,'state',state,sid);self.a.life_save(n,'development',development,did)
        ctx=self.context(n,draft,'Антон');self.assertEqual(ctx['states'][0]['source']['revision'],p['revision']);self.assertEqual(ctx['developments'][0]['source']['revision'],p['revision'])

    def test_revision_and_restart(self):
        n,p=self.novel();hero=self.character(n,'Антон');self.a.connect('test');self.a.select('mock')
        v=self.a.novel_preview(n,p['id'],'continue','Герой');before=self.a.life_state(n)['revision']
        saved=self.a.life_save(n,'state',{'character_id':hero,'health':'здоров'})['states'][0]
        self.assertGreater(self.a.life_state(n)['revision'],before)
        with self.assertRaises(ValueError):self.a.novel_send(v['id'])
        self.assertFalse(self.provider.calls)
        r=self.a.life_state(n)['revision'];self.a.life_save(n,'state',{'character_id':hero,'health':'здоров'},saved['id']);self.assertEqual(r,self.a.life_state(n)['revision'])
        app=LifeApp(self.path,self.provider);self.assertEqual(app.life_state(n)['states'][0]['health'],'здоров')
        app.life_delete(n,'state',saved['id']);self.assertGreater(app.life_state(n)['revision'],r)

if __name__=='__main__':unittest.main()
