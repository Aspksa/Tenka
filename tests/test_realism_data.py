import json,tempfile,time,unittest
from pathlib import Path
from server import App
from realism_data import RealismDataMixin,MAX_CONTEXT,SCHEMA

if issubclass(App,RealismDataMixin):RealismApp=App
else:
    class RealismApp(RealismDataMixin,App):
        def __init__(self,path,provider=None):
            super().__init__(path,provider)
            with self.db() as c:self.init_realism(c)


class Mock:
    def __init__(self):self.calls=[]
    def models(self,key):return ['mock']
    def complete(self,*args):self.calls.append(args);return 'Сцена.'


class RealismDataTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'db';self.provider=Mock();self.a=RealismApp(self.path,self.provider)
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
        with self.a.db() as c:return self.a.realism_context(c,self.a._novel(c,n),self.a._part(c,n,p['id']),q)
    def one(self,n,kind,values,part_id=None,id=None):
        out=self.a.realism_save(n,kind,values,part_id,id)
        return next(r for r in reversed(out['records']) if r['kind']==kind and (id is None or r['id']==id))
    def test_schema_all_kinds_and_validation(self):
        n,p=self.novel();a=self.character(n,'Антон');b=self.character(n,'Лиса');p=self.accept(n,p)
        schema=self.a.realism_state(n)['schema'];self.assertEqual(len(schema),21)
        self.assertEqual(len({r['kind'] for r in schema}),21)
        for row in schema:
            vals={}
            for f in row['fields']:
                if f['required']:
                    if f['type']=='character':vals[f['key']]=b if f['key'] in ('recipient_id','to_id') else a
                    elif f['type']=='select':vals[f['key']]=f['options'][0]['value']
                    elif f['type']=='number':vals[f['key']]=f['min']
                    else:vals[f['key']]=f['label']
            if row['kind']=='psychology':vals['fear']='Темнота'
            result=self.one(n,row['kind'],vals,p['id'] if row['source']=='required' else None)
            self.assertTrue(result['active']);self.assertEqual(result['label'],row['label'])
        out=self.a.realism_state(n);self.assertEqual(len(out['records']),21)
        self.assertTrue(all(out['counts'][r['kind']]['active']==1 for r in schema))
        # Do not let a caller mutate the schema returned to the next client.
        schema[0]['label']='evil';self.assertNotEqual(self.a.realism_state(n)['schema'][0]['label'],'evil')
        for k,v,source in [('concept',{'name':'x','origin':'other','description':'x'},None),('scene_time',{'place':'x','duration_minutes':True},p['id']),('scene_time',{'place':'x','duration_minutes':-1},p['id']),('theme',{'theme':'x'},p['id']),('exposure',{'character_id':a,'concept':'x','mode':'heard'},None),('magic',{'name':'x','rule':'x','unknown':'x'},None)]:
            with self.assertRaises(ValueError):self.a.realism_save(n,k,v,source)
    def test_cross_novel_refs_and_character_deletion(self):
        n,p=self.novel();n2,p2=self.novel('Чужая книга');a=self.character(n,'Антон');b=self.character(n2,'ЧУЖОЙ ГЕРОЙ');p=self.accept(n,p);p2=self.accept(n2,p2)
        with self.assertRaises(ValueError):self.a.realism_save(n,'exposure',{'character_id':b,'concept':'x','mode':'heard'},p['id'])
        with self.assertRaises(ValueError):self.a.realism_save(n,'exposure',{'character_id':a,'concept':'x','mode':'heard'},p2['id'])
        note=self.one(n,'psychology',{'character_id':a,'focus':'Страх','fear':'Темнота'})
        self.one(n2,'concept',{'name':'ЧУЖОЙ СЕКРЕТ','origin':'earth','description':'ЧУЖОЙ СЕКРЕТ'})
        with self.assertRaises(ValueError):self.a.realism_delete(n2,note['id'])
        with self.assertRaises(ValueError):self.a.world_delete(n,'character',a)
        self.assertNotIn('ЧУЖОЙ',json.dumps(self.context(n,p),ensure_ascii=False))
        self.a.realism_delete(n,note['id']);self.a.world_delete(n,'character',a)
    def test_concept_origin_no_automatic_knowledge_and_future_exposure(self):
        n,p=self.novel();a=self.character(n,'Антон');b=self.character(n,'Лиса')
        self.one(n,'concept',{'name':'Кофе','origin':'earth','description':'Напиток Земли','limitations':'В мире неизвестен'})
        self.assertEqual(self.a.world_state(n)['knowledge'],[])
        self.assertFalse(any(r['kind']=='exposure' for r in self.context(n,p,'Кофе')['records']))
        p=self.accept(n,p)
        self.one(n,'exposure',{'character_id':b,'concept':'кофе','mode':'heard','detail':'Услышала название','limits':'Не знает, как приготовить'},p['id'])
        with self.assertRaises(ValueError):self.a.realism_save(n,'exposure',{'character_id':b,'concept':'КОФЕ','mode':'heard'},p['id'])
        nxt=self.a.new_novel_part(n,True)
        now=self.context(n,nxt,'Лиса кофе');exposure=next(r for r in now['records'] if r['kind']=='exposure')
        self.assertEqual(exposure['values']['mode'],'heard');self.assertEqual(exposure['character_names']['character_id'],'Лиса')
        self.assertEqual(exposure['source']['part_id'],p['id']);self.assertEqual(self.a.world_state(n)['knowledge'],[])
        nxt=self.accept(n,nxt)
        self.one(n,'transfer',{'giver_id':a,'recipient_id':b,'concept':'Кофе','method':'Объяснение','result':'partial','detail':'БУДУЩЕЕ ОБЪЯСНЕНИЕ'},nxt['id'])
        self.assertNotIn('БУДУЩЕЕ ОБЪЯСНЕНИЕ',json.dumps(self.context(n,nxt,'кофе'),ensure_ascii=False))
        self.assertNotIn('БУДУЩЕЕ ОБЪЯСНЕНИЕ',json.dumps(self.a.realism_state(n,nxt['id']),ensure_ascii=False))
        latest=self.a.new_novel_part(n,True)
        self.assertEqual(next(r for r in self.context(n,latest,'кофе')['records'] if r['kind']=='transfer')['values']['result'],'partial')
        self.assertEqual(self.a.world_state(n)['knowledge'],[])
    def test_progressive_first_encounter_sources_per_mode(self):
        n,p=self.novel();a=self.character(n,'Антон');self.one(n,'concept',{'name':'Кофе','origin':'earth','description':'Напиток'})
        scenes=[]
        for mode,detail in [('heard','Услышал о кофе'),('witnessed','Увидел чашку'),('tried','Попробовал вкус'),('learned','Получил объяснение'),('mastered','Научился варить кофе')]:
            p=self.accept(n,p)
            row=self.one(n,'exposure',{'character_id':a,'concept':'Кофе','mode':mode,'detail':detail},p['id'])
            scenes.append((mode,p['id'],row['id']))
            p=self.a.new_novel_part(n,True)
        overview=self.a.realism_state(n)
        stages=[r for r in overview['records'] if r['kind']=='exposure']
        self.assertEqual([(r['values']['mode'],r['part_id'],r['id']) for r in stages],scenes)
        # Same modality cannot silently replace the first source with a later event.
        last=self.accept(n,p)
        with self.assertRaises(ValueError):self.a.realism_save(n,'exposure',{'character_id':a,'concept':'КОФЕ','mode':'tried'},last['id'])
        early=self.a.realism_state(n,scenes[2][1]);self.assertEqual({r['values']['mode'] for r in early['records'] if r['kind']=='exposure'},{'heard','witnessed'})
        final=self.context(n,last,'Антон кофе');self.assertEqual({r['values']['mode'] for r in final['records'] if r['kind']=='exposure'},set(x[0] for x in scenes))
        self.assertEqual(self.a.world_state(n)['knowledge'],[])
        app=RealismApp(self.path,self.provider);self.assertEqual(len([r for r in app.realism_state(n)['records'] if r['kind']=='exposure']),5)

    def test_reopened_source_requires_revalidation(self):
        n,p=self.novel();a=self.character(n,'Антон');p=self.accept(n,p)
        values={'character_id':a,'cause':'Рана','limitation':'Не двигает рукой'}
        rec=self.one(n,'physical_continuity',values,p['id'])
        self.a.reopen_novel_part(n,p['id'],p['revision']);row=self.a.realism_state(n)['records'][0]
        self.assertFalse(row['active']);self.assertEqual(row['reason'],'source_reopened')
        with self.assertRaises(ValueError):self.a.realism_save(n,'physical_continuity',values,p['id'],rec['id'])
        p=self.accept(n,self.a.novel_part(n,p['id']),'Новая сцена');draft=self.a.new_novel_part(n)
        self.assertEqual(self.context(n,draft,'Рана')['records'],[])
        self.assertEqual(self.a.realism_state(n)['records'][0]['reason'],'source_changed')
        self.one(n,'physical_continuity',values,p['id'],rec['id'])
        found=self.context(n,draft,'Рана')['records'][0];self.assertEqual(found['source']['revision'],p['revision'])
    def test_stale_character_source_excludes_valid_annotation_source(self):
        n,p=self.novel();p=self.accept(n,p);a=self.character(n,'Герой',p['id'])
        with self.assertRaises(ValueError):self.a.realism_save(n,'psychology',{'character_id':a,'focus':'страх','fear':'вода'})
        nxt=self.a.new_novel_part(n,True);nxt=self.accept(n,nxt)
        self.one(n,'exposure',{'character_id':a,'concept':'СЕКРЕТ','mode':'heard'},nxt['id'])
        draft=self.a.new_novel_part(n,True)
        self.assertTrue(self.context(n,draft,'СЕКРЕТ')['records'])
        # Simulate an out-of-band edit of an old accepted character source:
        # the annotation's own accepted scene is still current, but its character isn't.
        with self.a.db() as c:c.execute('UPDATE novel_parts SET revision=revision+1 WHERE id=?',(p['id'],))
        row=self.a.realism_state(n)['records'][0];self.assertTrue(row['source']['active']);self.assertFalse(row['active']);self.assertEqual(row['reason'],'character_inactive')
        self.assertEqual(self.context(n,draft,'СЕКРЕТ')['records'],[])
    def test_definition_temporal_versions_and_author_plan_evidence(self):
        n,p=self.novel();baseline=self.one(n,'magic',{'name':'Огонь','rule':'Цена: усталость'})
        self.one(n,'theme',{'theme':'Цена силы'})
        with self.assertRaises(ValueError):self.a.realism_save(n,'causality',{'cause':'Усталость','effect':'Падение','certainty':'evidenced'})
        plan=self.one(n,'offstage',{'event':'Скрытый план'})
        self.assertEqual(plan['provenance'],'author_plan')
        p=self.accept(n,p);updated=self.one(n,'magic',{'name':'огонь','rule':'Цена: здоровье'},p['id'])
        old=self.context(n,p,'Огонь');self.assertTrue(any(r['id']==baseline['id'] for r in old['records']));self.assertFalse(any(r['id']==updated['id'] for r in old['records']))
        nxt=self.a.new_novel_part(n,True);new=self.context(n,nxt,'Огонь')
        self.assertTrue(any(r['id']==updated['id'] and r['provenance']=='accepted_annotation' for r in new['records']));self.assertFalse(any(r['id']==baseline['id'] for r in new['records']))
        self.assertFalse(next(r for r in self.a.realism_state(n)['records'] if r['id']==baseline['id'])['effective'])
    def test_300_chapters_realism_retrieval_and_bounds(self):
        n,p=self.novel();a=self.character(n,'Антон');p=self.accept(n,p)
        rec=self.one(n,'exposure',{'character_id':a,'concept':'Лунный амулет','mode':'witnessed','detail':'Увидел старинную надпись'},p['id'])
        now=int(time.time())
        with self.a.db() as c:
            c.executemany("INSERT INTO novel_parts(novel_id,chapter,part,title,body,summary,status,created,updated) VALUES(?,?,1,?,'Сцена','Обычная прогулка','accepted',?,?)",[(n,i,'Глава '+str(i),now,now) for i in range(2,301)])
            rows=[]
            for i,r in enumerate(c.execute('SELECT id,revision FROM novel_parts WHERE novel_id=? AND chapter>1 ORDER BY chapter',(n,))):
                values={'date':'День '+str(i),'day_index':i,'place':'Двор','time_of_day':'утро','duration_minutes':15,'travel_minutes':0,'transition':'обычная прогулка'}
                rows.append((n,json.dumps(values,ensure_ascii=False),r['id'],r['revision'],now,now))
            c.executemany("INSERT INTO realism_records(novel_id,kind,values_json,part_id,part_revision,created,updated) VALUES(?,'scene_time',?,?,?,?,?)",rows)
        draft=self.a.new_novel_part(n,True);ctx=self.context(n,draft,'Старинная надпись и лунный амулет')
        self.assertTrue(any(r['id']==rec['id'] and r['source']['chapter']==1 for r in ctx['records']))
        self.assertEqual(ctx['counts']['scene_time'],299)
        self.assertLessEqual(len(json.dumps(ctx,ensure_ascii=False)),MAX_CONTEXT)
        self.assertEqual(sum(ctx['selected'].values()),len(ctx['records']))
    def test_preview_invalidation_and_restart(self):
        n,p=self.novel();self.a.connect('test');self.a.select('mock')
        v=self.a.novel_preview(n,p['id'],'continue','Герой');before=self.a.realism_state(n)['revision']
        values={'theme':'Цена победы'};row=self.one(n,'theme',values);self.assertGreater(self.a.realism_state(n)['revision'],before)
        with self.assertRaises(ValueError):self.a.novel_send(v['id'])
        self.assertFalse(self.provider.calls)
        before=self.a.realism_state(n)['revision'];self.one(n,'theme',values,None,row['id']);self.assertEqual(before,self.a.realism_state(n)['revision'])
        app=RealismApp(self.path,self.provider);self.assertEqual(app.realism_state(n)['records'][0]['values']['theme'],'Цена победы')
        app.realism_delete(n,row['id']);self.assertGreater(app.realism_state(n)['revision'],before)

if __name__=='__main__':unittest.main()
