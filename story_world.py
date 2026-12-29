"""Author-maintained, novel-isolated structured story world and temporal RAG.

A dated entry is evidence only while its exact source revision remains accepted.
The current scene and future scenes are never eligible as prior world evidence.
Character cards and untimed relations/knowledge are explicitly author baselines;
plot arcs are planning notes, never established narrative facts. No network.
"""
from __future__ import annotations

import json
import time
from knowledge import _words, _score

KINDS = ('character','relation','arc','event','knowledge')
PLURALS = {'character':'characters','relation':'relations','arc':'arcs','event':'events','knowledge':'knowledge'}
MAX_WORLD = 2500
MAX_CONTEXT = 4700


def _id(x):
    if type(x) is not int or not 1<=x<=2**63-1:raise ValueError('Неверный номер записи мира')
    return x


def _text(x,label,limit,empty=False):
    if not isinstance(x,str) or len(x)>limit or '\0' in x or (not empty and not x.strip()):
        raise ValueError(f"{label}: {'до' if empty else 'от 1 до'} {limit} символов")
    return x.strip()


def _norm(x):return ' '.join(x.casefold().replace('ё','е').split())


def _dump(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'),sort_keys=True)


def _optional_source(x):return None if x is None else _id(x)


def _sanitize(kind,raw):
    if kind not in KINDS or not isinstance(raw,dict):raise ValueError('Неверный тип записи мира')
    allowed={
        'character':{'name','appearance','personality','voice','goal','conflict','part_id'},
        'relation':{'from_id','to_id','kind','detail','part_id'},
        'arc':{'title','goal','obstacle','payoff','status','from_chapter','to_chapter'},
        'event':{'part_id','characters','location','detail'},
        'knowledge':{'character_id','topic','known','detail','part_id'},
    }[kind]
    if set(raw)-allowed:raise ValueError('Неизвестное поле записи мира')
    if kind=='character':
        return {'name':_text(raw.get('name'),'Имя персонажа',120),**{field:_text(raw.get(field,''),label,500,True) for field,label in (('appearance','Внешность'),('personality','Характер'),('voice','Голос'),('goal','Цель'),('conflict','Конфликт'))},'part_id':_optional_source(raw.get('part_id'))}
    if kind=='relation':
        a,b=_id(raw.get('from_id')),_id(raw.get('to_id'))
        if a==b:raise ValueError('Связь требует двух разных персонажей')
        return {'from_id':a,'to_id':b,'kind':_text(raw.get('kind'),'Тип связи',100),'detail':_text(raw.get('detail',''),'Описание связи',700,True),'part_id':_optional_source(raw.get('part_id'))}
    if kind=='arc':
        status=raw.get('status')
        if status not in ('planned','active','resolved'):raise ValueError('Неверный статус сюжетной линии')
        first,last=_id(raw.get('from_chapter')),_id(raw.get('to_chapter'))
        if not 1<=first<=last<=2000:raise ValueError('Диапазон глав: 1–2000, начало не позже конца')
        return {'title':_text(raw.get('title'),'Название линии',150),'goal':_text(raw.get('goal',''),'Цель',500,True),'obstacle':_text(raw.get('obstacle',''),'Препятствие',500,True),'payoff':_text(raw.get('payoff',''),'Развязка',500,True),'status':status,'from_chapter':first,'to_chapter':last}
    if kind=='event':
        chars=raw.get('characters',[])
        if not isinstance(chars,list) or len(chars)>20:raise ValueError('Событие: до 20 персонажей')
        chars=[_id(x) for x in chars]
        if len(set(chars))!=len(chars):raise ValueError('Не повторяйте персонажей в событии')
        return {'part_id':_id(raw.get('part_id')),'characters':chars,'location':_text(raw.get('location',''),'Место',200,True),'detail':_text(raw.get('detail'),'Событие',1000)}
    if type(raw.get('known')) is not bool:raise ValueError('Укажите, знает ли персонаж этот факт')
    return {'character_id':_id(raw.get('character_id')),'topic':_text(raw.get('topic'),'Что известно',200),'known':raw['known'],'detail':_text(raw.get('detail',''),'Содержание знания',700,True),'part_id':_optional_source(raw.get('part_id'))}


def _references(kind,value):
    if kind=='relation':return [value['from_id'],value['to_id']]
    if kind=='event':return value['characters']
    if kind=='knowledge':return [value['character_id']]
    return []


def _same_key(kind,value):
    if kind=='character':return _norm(value['name'])
    if kind=='relation':return value['from_id'],value['to_id'],_norm(value['kind'])
    if kind=='knowledge':return value['character_id'],_norm(value['topic'])
    if kind=='arc':return _norm(value['title'])
    return None


class StoryWorldMixin:
    def init_story_world(self,c):
        c.executescript('''
        CREATE TABLE IF NOT EXISTS story_world_records(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            novel_id INTEGER NOT NULL REFERENCES novels(id),
            record_type TEXT NOT NULL CHECK(record_type IN ('character','relation','arc','event','knowledge')),
            data TEXT NOT NULL,
            part_id INTEGER REFERENCES novel_parts(id),part_revision INTEGER,
            created INTEGER NOT NULL,updated INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS story_world_novel ON story_world_records(novel_id,record_type,id);
        CREATE INDEX IF NOT EXISTS story_world_source ON story_world_records(novel_id,part_id);
        ''')

    def _world_novel(self,c,novel_id):
        n=c.execute('SELECT id,revision FROM novels WHERE id=?',(_id(novel_id),)).fetchone()
        if not n:raise ValueError('Роман не найден')
        return n

    def _world_part(self,c,novel_id,part_id):
        p=c.execute('SELECT id,chapter,part,title,status,revision FROM novel_parts WHERE novel_id=? AND id=?',(_id(novel_id),_id(part_id))).fetchone()
        if not p:raise ValueError('Часть не найдена в этом романе')
        return p

    def _world_records(self,c,novel_id):
        return list(c.execute('''SELECT w.*,p.chapter AS source_chapter,p.part AS source_part,p.title AS source_title,p.status AS source_status,p.revision AS source_current_revision
             FROM story_world_records w LEFT JOIN novel_parts p ON p.id=w.part_id AND p.novel_id=w.novel_id
             WHERE w.novel_id=? ORDER BY w.id''',(novel_id,)))

    def _world_rows(self,c,novel_id,before=None):
        data={kind:[] for kind in KINDS};chars={}
        for r in self._world_records(c,novel_id):
            kind=r['record_type'];value=json.loads(r['data']);source=None;active=True;reason=None
            if r['part_id'] is not None:
                current=r['source_current_revision']
                if current is None:reason='missing_source'
                elif r['source_status']!='accepted':reason='source_reopened'
                elif r['part_revision']!=current:reason='source_changed'
                elif before is not None and (r['source_chapter'],r['source_part'])>=before:reason='not_before_scene'
                active=reason is None
                source={'part_id':r['part_id'],'chapter':r['source_chapter'],'part':r['source_part'],'title':r['source_title'],'revision':r['part_revision'],'current_revision':current,'active':active,'reason':reason,
                        'label':f"Глава {r['source_chapter']}, часть {r['source_part']} · {r['source_title']}" if current is not None else 'Источник недоступен'}
            entry={**value,'id':r['id'],'record_type':kind,'source':source,'active':active,'reason':reason,'effective':active,
                   'provenance':'author_plan' if kind=='arc' else 'author_baseline' if source is None else 'accepted_scene'}
            data[kind].append(entry)
            if kind=='character':chars[entry['id']]=entry
        # A dated/source-less dependency cannot introduce a character from a
        # future or reopened scene. Invalid dependencies stay visible, not facts.
        for kind in ('relation','event','knowledge'):
            for entry in data[kind]:
                if entry['active'] and any(not chars.get(id,{}).get('active') for id in _references(kind,entry)):
                    entry.update(active=False,effective=False,reason='character_inactive')
        # Effective state is the newest applicable source per directional
        # relationship/type or character/topic. The timeline is still inspectable.
        for kind in ('relation','knowledge'):
            latest={}
            for entry in sorted(data[kind],key=self._world_order):
                if entry['active']:
                    key=_same_key(kind,entry)
                    if key in latest:latest[key]['effective']=False
                    latest[key]=entry
        return data

    @staticmethod
    def _world_order(entry):
        s=entry['source'];return ((s['chapter'],s['part']) if s and s['chapter'] is not None else (0,0))+(entry['id'],)

    def _world_graph(self,data):
        nodes=[];links=[];seen=set();omitted=0
        def node(entry,label):
            nonlocal omitted
            id=entry['record_type']+':'+str(entry['id'])
            if id in seen:return id
            if len(nodes)>=160:omitted+=1;return None
            seen.add(id);nodes.append({'id':id,'kind':entry['record_type'],'record_id':entry['id'],'label':label[:100],'active':entry['active']})
            return id
        def link(source,target,kind,entry,label=''):
            nonlocal omitted
            if source not in seen or target not in seen or len(links)>=250:omitted+=1;return
            links.append({'source':source,'target':target,'kind':kind,'record_id':entry['id'],'label':label[:100]})
        for r in data['character']:node(r,r['name'])
        for r in data['relation']:
            if r['effective']:link('character:'+str(r['from_id']),'character:'+str(r['to_id']),'relation',r,r['kind'])
        for r in sorted(data['event'],key=self._world_order,reverse=True):
            if not r['active']:continue
            event=node(r,r['location'] or r['detail'])
            if event:
                for id in r['characters']:link('character:'+str(id),event,'event',r,'участник')
        for r in data['arc']:node(r,r['title'])
        for r in data['knowledge']:
            if not r['effective']:continue
            k=node(r,r['topic'])
            if k:link('character:'+str(r['character_id']),k,'knowledge',r,'знает' if r['known'] else 'не знает')
        return {'nodes':nodes,'links':links,'omitted':omitted,'truncated':omitted>0}

    def world_state(self,novel_id,part_id=None):
        with self.db() as c:
            n=self._world_novel(c,novel_id)
            p=self._world_part(c,novel_id,part_id) if part_id is not None else None
            data=self._world_rows(c,novel_id,(p['chapter'],p['part']) if p else None)
            parts=[{**dict(r),'label':f"Глава {r['chapter']}, часть {r['part']} · {r['title']}"} for r in c.execute("SELECT id,chapter,part,title,status,revision FROM novel_parts WHERE novel_id=? AND status='accepted' ORDER BY chapter,part",(novel_id,))]
        return {'novel_id':novel_id,'revision':n['revision'],'part_id':part_id,**{PLURALS[k]:v for k,v in data.items()},
                'counts':{PLURALS[k]:{'total':len(v),'active':sum(r['active'] for r in v),'effective':sum(r['effective'] for r in v)} for k,v in data.items()},'parts':parts,'graph':self._world_graph(data)}

    def world_save(self,novel_id,kind,record,id=None):
        value=_sanitize(kind,record);id=_id(id) if id is not None else None
        with self.lock,self.db() as c:
            c.execute('BEGIN IMMEDIATE');self._world_novel(c,novel_id)
            rows=self._world_records(c,novel_id);old=next((r for r in rows if r['id']==id and r['record_type']==kind),None)
            if id is not None and old is None:raise ValueError('Запись не найдена в этом романе')
            if id is None and len(rows)>=MAX_WORLD:raise ValueError(f'Лимит записей мира — {MAX_WORLD}')
            part_id=value.get('part_id');source=None
            if part_id is not None:
                source=self._world_part(c,novel_id,part_id)
                if source['status']!='accepted':raise ValueError('Источник должен быть принятой частью романа')
            revision=source['revision'] if source else None
            # Enforce isolation and prove every reference existed at the declared
            # source moment. A baseline can reference only baseline characters.
            chars={r['id']:r for r in rows if r['record_type']=='character'}
            for char_id in _references(kind,value):
                ch=chars.get(char_id)
                if ch is None:raise ValueError('Персонаж не найден в этом романе')
                if ch['part_id'] is not None:
                    if ch['source_status']!='accepted' or ch['part_revision']!=ch['source_current_revision']:
                        raise ValueError('Сначала подтвердите источник персонажа заново')
                    if source is None or (ch['source_chapter'],ch['source_part'])>(source['chapter'],source['part']):
                        raise ValueError('Персонаж ещё не появился в этот момент истории')
            if kind=='character' and old and old['part_id']!=part_id:
                if hasattr(self,'_life_ref_exists') and self._life_ref_exists(c,novel_id,id):raise ValueError('Нельзя перенести появление: на героя ссылается история развития')
                if self._realism_ref_exists(c,novel_id,id):raise ValueError('Нельзя перенести появление: на героя ссылаются записи правдоподобия')
                for r in rows:
                    if id in _references(r['record_type'],json.loads(r['data'])):
                        raise ValueError('Нельзя изменить момент появления персонажа, пока на него ссылаются записи')
            key=_same_key(kind,value)
            if key is not None:
                for r in rows:
                    if r['id']==id or r['record_type']!=kind:continue
                    same_source=kind in ('character','arc') or r['part_id']==part_id
                    if same_source and _same_key(kind,json.loads(r['data']))==key:
                        raise ValueError('Такая запись уже существует; откройте её для изменения')
            now=int(time.time());serial=_dump(value)
            if old:
                if serial==old['data'] and revision==old['part_revision']:pass
                else:
                    c.execute('UPDATE story_world_records SET data=?,part_id=?,part_revision=?,updated=? WHERE id=? AND novel_id=?',(serial,part_id,revision,now,id,novel_id))
                    c.execute('UPDATE novels SET revision=revision+1,updated=? WHERE id=?',(now,novel_id))
            else:
                c.execute('INSERT INTO story_world_records(novel_id,record_type,data,part_id,part_revision,created,updated) VALUES(?,?,?,?,?,?,?)',(novel_id,kind,serial,part_id,revision,now,now))
                c.execute('UPDATE novels SET revision=revision+1,updated=? WHERE id=?',(now,novel_id))
        return self.world_state(novel_id)

    def world_delete(self,novel_id,kind,id):
        if kind not in KINDS:raise ValueError('Неверный тип записи мира')
        _id(id)
        with self.lock,self.db() as c:
            c.execute('BEGIN IMMEDIATE');self._world_novel(c,novel_id)
            rows=self._world_records(c,novel_id)
            if not any(r['id']==id and r['record_type']==kind for r in rows):raise ValueError('Запись не найдена в этом романе')
            if kind=='character' and hasattr(self,'_life_ref_exists') and self._life_ref_exists(c,novel_id,id):raise ValueError('На героя ссылаются состояния и развитие')
            if kind=='character' and self._realism_ref_exists(c,novel_id,id):raise ValueError('На героя ссылаются записи правдоподобия')
            if kind=='character' and any(id in _references(r['record_type'],json.loads(r['data'])) for r in rows):
                raise ValueError('На персонажа ссылаются связи, события или знания. Сначала измените эти записи.')
            c.execute('DELETE FROM story_world_records WHERE novel_id=? AND record_type=? AND id=?',(novel_id,kind,id))
            c.execute('UPDATE novels SET revision=revision+1,updated=? WHERE id=?',(int(time.time()),novel_id))
        return self.world_state(novel_id)

    @staticmethod
    def _world_compact(entry,names):
        result={k:v for k,v in entry.items() if k not in ('active','effective','reason','record_type','source')}
        source=entry['source']
        result['source']=None if source is None else {k:source[k] for k in ('part_id','chapter','part','revision')}
        # References remain intelligible even when the corresponding character
        # card is outside the retrieval budget; names come only from eligible cards.
        kind=entry['record_type']
        if kind=='event':result['character_names']=[names[id] for id in entry['characters'] if id in names]
        if kind=='relation':result.update(from_name=names.get(entry['from_id'],''),to_name=names.get(entry['to_id'],''))
        if kind=='knowledge':result['character_name']=names.get(entry['character_id'],'')
        shortened=False
        for k,v in list(result.items()):
            if isinstance(v,str) and len(v)>240:
                result[k]=v[:240];shortened=True
        if shortened:result['truncated']=True
        return result

    def world_context(self,c,n,p,question):
        """Exact scene cutoff; bounded, ranked excerpts for optional cloud preview."""
        if p['novel_id']!=n['id']:raise ValueError('Часть не принадлежит роману')
        question=_text(question,'Задание',4000,True)
        data=self._world_rows(c,n['id'],(p['chapter'],p['part']))
        query=set(sorted(set(_words(question+' '+p['intent']+' '+p['body'][-1000:])))[:100])
        chars={r['id']:r['name'] for r in data['character'] if r['active']}
        eligible={kind:[r for r in rows if r['active'] and r['effective'] and (kind!='arc' or r['from_chapter']<=p['chapter']<=r['to_chapter'])] for kind,rows in data.items()}
        def rank(entry):
            fields=' '.join(v for k,v in entry.items() if isinstance(v,str) and k not in ('record_type','provenance','status','reason'))
            fields+=' '+' '.join(chars.get(id,'') for id in _references(entry['record_type'],entry))
            return _score(query,fields)
        def ranked(kind):return sorted(eligible[kind],key=lambda r:(rank(r),*self._world_order(r)),reverse=True)
        # An older matching event outranks recent but irrelevant ones; recent
        # accepted events also carry physical continuity into generic questions.
        events=ranked('event')
        event_top=[r for r in events if rank(r)>0][:4]
        for r in sorted(events,key=self._world_order,reverse=True)[:2]:
            if r not in event_top:event_top.append(r)
        involved={x for r in event_top for x in r['characters']}
        character_top=sorted(eligible['character'],key=lambda r:(rank(r),r['id'] in involved,*self._world_order(r)),reverse=True)
        queues={'character':character_top[:5],'relation':ranked('relation')[:5],'arc':ranked('arc')[:3],
                'event':event_top[:5],'knowledge':ranked('knowledge')[:6]}
        result={**{PLURALS[k]:[] for k in KINDS},'counts':{PLURALS[k]:len(v) for k,v in eligible.items()},
                'selected':dict.fromkeys(PLURALS.values(),0),
                'notice':'Только авторские исходные записи и принятые источники строго до текущей сцены. Сюжетные линии — планы автора, а не произошедшие факты. Знания и связи отражают последние доступные состояния; выдержки могут быть сокращены.'}
        # Interleave categories so no single large card can suppress another.
        # Re-evaluate the serialized size with exact source IDs included each time.
        order=('event','knowledge','character','relation','arc')
        for i in range(max((len(v) for v in queues.values()),default=0)):
            for kind in order:
                if i>=len(queues[kind]):continue
                plural=PLURALS[kind];row=self._world_compact(queues[kind][i],chars);result[plural].append(row);result['selected'][plural]+=1
                if len(json.dumps(result,ensure_ascii=False))>MAX_CONTEXT:
                    result[plural].pop();result['selected'][plural]-=1
        return result
