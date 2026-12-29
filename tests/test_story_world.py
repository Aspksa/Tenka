import json,tempfile,time,unittest
from pathlib import Path
from server import App
from story_world import StoryWorldMixin,MAX_CONTEXT

if issubclass(App,StoryWorldMixin):
    StoryApp=App
else:
    class StoryApp(StoryWorldMixin,App):
        def __init__(self,path,provider=None):
            super().__init__(path,provider)
            with self.db() as c:self.init_story_world(c)


class Mock:
    def __init__(self):self.calls=[]
    def models(self,key):return ['mock']
    def complete(self,*args):self.calls.append(args);return 'Сцена.'


class StoryWorldTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'db';self.provider=Mock();self.a=StoryApp(self.path,self.provider)
    def tearDown(self):self.tmp.cleanup()
    def novel(self,title='Роман'):
        out=self.a.create_novel(title,'Волшебный мир');n=out['novel']['id'];return n,self.a.novel_part(n,out['parts'][0]['id'])
    def accept(self,n,p,body='Сцена'):
        p=self.a.save_novel_part(n,p['id'],p['revision'],p['title'],'',body,'Краткое содержание','')
        self.a.accept_novel_part(n,p['id'],p['revision']);return self.a.novel_part(n,p['id'])
    def character(self,n,name,part_id=None,**extra):
        rows=self.a.world_save(n,'character',{'name':name,'part_id':part_id,**extra})['characters']
        return next(r['id'] for r in rows if r['name']==name)
    def context(self,n,p,q=''):
        with self.a.db() as c:return self.a.world_context(c,self.a._novel(c,n),self.a._part(c,n,p['id']),q)
    def test_isolation_validation_and_reference_protection(self):
        n,p=self.novel();n2,p2=self.novel('Чужой роман')
        hero=self.character(n,'Антон',voice='Спокойный');queen=self.character(n,'Лиса');foreign=self.character(n2,'Чужой секрет')
        with self.assertRaises(ValueError):self.a.world_save(n,'relation',{'from_id':hero,'to_id':foreign,'kind':'семья'})
        with self.assertRaises(ValueError):self.a.world_save(n,'knowledge',{'character_id':foreign,'topic':'Секрет','known':True})
        with self.assertRaises(ValueError):self.a.world_save(n,'event',{'part_id':p['id'],'characters':[hero],'detail':'Сцена ещё черновик'})
        self.accept(n2,p2)
        with self.assertRaises(ValueError):self.a.world_save(n,'event',{'part_id':p2['id'],'characters':[hero],'detail':'Чужая часть'})
        out=self.a.world_save(n,'relation',{'from_id':hero,'to_id':queen,'kind':'доверие','detail':'Доверяет'})
        relation=out['relations'][0]['id']
        with self.assertRaises(ValueError):self.a.world_delete(n2,'relation',relation)
        with self.assertRaises(ValueError):self.a.world_delete(n,'character',hero)
        with self.assertRaises(ValueError):self.a.world_save(n,'character',{'name':' антон '})
        with self.assertRaises(ValueError):self.a.world_save(n,'knowledge',{'character_id':hero,'topic':'Тайна','known':1})
        with self.assertRaises(ValueError):self.a.world_save(n,'arc',{'title':'Линия','status':'planned','from_chapter':3,'to_chapter':2})
        self.assertNotIn('Чужой секрет',json.dumps(self.context(n,p),ensure_ascii=False))
        self.a.world_delete(n,'relation',relation);self.a.world_delete(n,'character',hero)
        self.assertEqual(len(self.a.world_state(n)['characters']),1)
    def test_temporal_knowledge_latest_and_relations(self):
        n,p1=self.novel();hero=self.character(n,'Антон');other=self.character(n,'Лиса')
        self.a.world_save(n,'knowledge',{'character_id':hero,'topic':'Ключ','known':False,'detail':'Не знает владельца'})
        self.a.world_save(n,'relation',{'from_id':hero,'to_id':other,'kind':'доверие','detail':'Незнакомы'})
        p1=self.accept(n,p1)
        self.a.world_save(n,'knowledge',{'character_id':hero,'topic':'КЛЮЧ','known':True,'detail':'Узнал о владельце','part_id':p1['id']})
        self.a.world_save(n,'relation',{'from_id':hero,'to_id':other,'kind':'доверие','detail':'Стали друзьями','part_id':p1['id']})
        p2=self.a.new_novel_part(n,True)
        past=self.context(n,p1,'Антон ключ доверие')
        self.assertEqual([x['known'] for x in past['knowledge']],[False]);self.assertEqual(past['relations'][0]['detail'],'Незнакомы')
        after=self.context(n,p2,'Антон ключ доверие')
        self.assertEqual([x['known'] for x in after['knowledge']],[True]);self.assertEqual(after['relations'][0]['detail'],'Стали друзьями')
        p2=self.accept(n,p2)
        self.a.world_save(n,'knowledge',{'character_id':hero,'topic':'Ключ','known':False,'detail':'Забыл владельца','part_id':p2['id']})
        p3=self.a.new_novel_part(n,True)
        final=self.context(n,p3,'Антон ключ')
        self.assertEqual([x['known'] for x in final['knowledge']],[False]);self.assertEqual(final['knowledge'][0]['source']['part_id'],p2['id'])
        s=self.a.world_state(n,p2['id']);self.assertEqual(sum(r['effective'] for r in s['knowledge']),1)
        self.assertFalse(s['knowledge'][-1]['active'])
    def test_reopened_source_excluded_until_explicit_revalidation(self):
        n,p=self.novel();hero=self.character(n,'Антон');p=self.accept(n,p)
        data={'part_id':p['id'],'characters':[hero],'location':'Лес','detail':'Нашёл редкий камень'}
        row=self.a.world_save(n,'event',data)['events'][0];self.assertTrue(row['active'])
        self.a.reopen_novel_part(n,p['id'],p['revision']);self.assertFalse(self.a.world_state(n)['events'][0]['active'])
        self.assertEqual(self.context(n,p,'камень')['events'],[])
        p=self.a.novel_part(n,p['id']);p=self.accept(n,p,'Изменённая сцена')
        row2=self.a.world_state(n)['events'][0];self.assertFalse(row2['active']);self.assertEqual(row2['reason'],'source_changed')
        draft=self.a.new_novel_part(n);self.assertEqual(self.context(n,draft,'камень')['events'],[])
        self.a.world_save(n,'event',data,row['id']);ctx=self.context(n,draft,'камень')
        self.assertEqual(ctx['events'][0]['source']['revision'],p['revision'])
        self.assertEqual(ctx['events'][0]['id'],row['id'])
    def test_dated_character_cannot_leak_into_previous_scene(self):
        n,p=self.novel();hero=self.character(n,'Антон');p=self.accept(n,p);future=self.character(n,'Тайный герой',p['id'])
        with self.assertRaises(ValueError):self.a.world_save(n,'relation',{'from_id':hero,'to_id':future,'kind':'знакомство'})
        self.a.world_save(n,'relation',{'from_id':hero,'to_id':future,'kind':'знакомство','part_id':p['id']})
        self.assertNotIn('Тайный герой',json.dumps(self.context(n,p,'Тайный герой'),ensure_ascii=False))
        self.a.reopen_novel_part(n,p['id'],p['revision']);s=self.a.world_state(n)
        self.assertFalse(s['characters'][-1]['active']);self.assertFalse(s['relations'][0]['active'])
    def test_three_hundred_chapters_retrieval_and_plans(self):
        n,p=self.novel();hero=self.character(n,'Антон',goal='Лунное хранилище');p=self.accept(n,p)
        first=self.a.world_save(n,'event',{'part_id':p['id'],'characters':[hero],'location':'Лунное хранилище','detail':'Нашёл старинный ключ'})['events'][0]
        now=int(time.time())
        with self.a.db() as c:
            c.executemany("INSERT INTO novel_parts(novel_id,chapter,part,title,body,summary,status,created,updated) VALUES(?,?,1,?,'Сцена','Обычная прогулка','accepted',?,?)",[(n,i,'Глава '+str(i),now,now) for i in range(2,301)])
            future=c.execute('SELECT id FROM novel_parts WHERE novel_id=? AND chapter=300',(n,)).fetchone()[0]
            between=c.execute('SELECT id FROM novel_parts WHERE novel_id=? AND chapter=100',(n,)).fetchone()[0]
        self.a.world_save(n,'event',{'part_id':future,'characters':[hero],'location':'Поздняя сцена','detail':'БУДУЩИЙ СЕКРЕТ'})
        self.a.world_save(n,'knowledge',{'character_id':hero,'topic':'БУДУЩИЙ СЕКРЕТ','known':True,'part_id':future})
        self.a.world_save(n,'arc',{'title':'Лунное хранилище','goal':'найти ключ','obstacle':'опасность','payoff':'открыть дверь','status':'planned','from_chapter':280,'to_chapter':320})
        historical=self.context(n,{'id':between},'Лунное хранилище')
        self.assertNotIn('БУДУЩИЙ СЕКРЕТ',json.dumps(historical,ensure_ascii=False));self.assertEqual(historical['arcs'],[])
        draft=self.a.new_novel_part(n,True);self.assertEqual(draft['chapter'],301)
        ctx=self.context(n,draft,'Старинный ключ Лунного хранилища')
        self.assertTrue(any(r['id']==first['id'] and r['source']['chapter']==1 for r in ctx['events']))
        self.assertEqual(ctx['arcs'][0]['provenance'],'author_plan');self.assertEqual(ctx['arcs'][0]['status'],'planned')
        self.assertLessEqual(len(json.dumps(ctx,ensure_ascii=False)),MAX_CONTEXT)
    def test_revision_and_preview_stale_no_cloud(self):
        n,p=self.novel();before=self.a.novel_state(n)['novel']['revision'];self.a.connect('test');self.a.select('mock')
        preview=self.a.novel_preview(n,p['id'],'continue','Герой')
        hero=self.character(n,'Герой');self.assertGreater(self.a.world_state(n)['revision'],before)
        with self.assertRaises(ValueError):self.a.novel_send(preview['id'])
        self.assertEqual(self.provider.calls,[])
        v=self.a.world_state(n)['revision'];self.a.world_save(n,'character',{'name':'Герой'},hero);self.assertEqual(self.a.world_state(n)['revision'],v)
        self.a.world_delete(n,'character',hero);self.assertGreater(self.a.world_state(n)['revision'],v)
    def test_graph_integrity_and_restart(self):
        n,p=self.novel();a=self.character(n,'Антон');b=self.character(n,'Лиса');p=self.accept(n,p)
        self.a.world_save(n,'relation',{'from_id':a,'to_id':b,'kind':'союз','part_id':p['id']})
        self.a.world_save(n,'event',{'part_id':p['id'],'characters':[a,b],'detail':'Встреча'})
        self.a.world_save(n,'knowledge',{'character_id':a,'topic':'Тайна','known':True,'part_id':p['id']})
        q=StoryApp(self.path,self.provider);s=q.world_state(n);ids={r['id'] for r in s['graph']['nodes']}
        self.assertTrue(all(l['source'] in ids and l['target'] in ids for l in s['graph']['links']))
        self.assertEqual({l['kind'] for l in s['graph']['links']},{'relation','event','knowledge'})
        self.assertEqual(s['counts']['events']['total'],1)
        self.assertEqual(self.provider.calls,[])

if __name__=='__main__':unittest.main()
