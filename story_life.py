"""Local story continuity, unresolved hooks and dated character development.

Every scene-backed record is pinned to the accepted revision of that scene.
Historical views and retrieved context cannot disclose a future resolution. An
unresolved target date merely requires author review; it proves no plot error.
"""
from __future__ import annotations

import json
import time
from knowledge import _words,_score

KINDS=('state','hook','development')
HOOK_KINDS=('promise','secret','clue','thread')
PLURALS={'state':'states','hook':'hooks','development':'developments'}
MAX_LIFE=2500
MAX_CONTEXT=4000


def _id(x):
    if type(x) is not int or not 1<=x<=2**63-1:raise ValueError('Неверный номер записи истории')
    return x


def _text(x,label,limit,empty=False):
    if not isinstance(x,str) or len(x)>limit or '\0' in x or (not empty and not x.strip()):
        raise ValueError(f"{label}: {'до' if empty else 'от 1 до'} {limit} символов")
    return x.strip()


def _norm(x):return ' '.join(x.casefold().replace('ё','е').split())


def _opt(x):return None if x is None else _id(x)


def _dump(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))


def _sanitize(kind,raw):
    if kind not in KINDS or not isinstance(raw,dict):raise ValueError('Неверный тип записи истории')
    allowed={
        'state':{'character_id','health','clothes','mood','location','detail','part_id'},
        'hook':{'title','detail','kind','opened_part_id','target_chapter','resolved_part_id'},
        'development':{'character_id','trait','before','after','detail','part_id'},
    }[kind]
    if set(raw)-allowed:raise ValueError('Неизвестное поле записи истории')
    if kind=='state':
        values={field:_text(raw.get(field,''),label,500,True) for field,label in (('health','Здоровье'),('clothes','Одежда'),('mood','Настроение'),('location','Местонахождение'),('detail','Детали'))}
        if not any(values.values()):raise ValueError('Укажите хотя бы одну деталь состояния')
        return {'character_id':_id(raw.get('character_id')),'part_id':_opt(raw.get('part_id')),**values}
    if kind=='hook':
        hook_kind=raw.get('kind')
        if hook_kind not in HOOK_KINDS:raise ValueError('Неверный тип сюжетного обещания')
        target=_opt(raw.get('target_chapter'))
        if target is not None and target>2000:raise ValueError('Целевая глава от 1 до 2000')
        opening=_opt(raw.get('opened_part_id'));resolution=_opt(raw.get('resolved_part_id'))
        if resolution is not None and opening is None:raise ValueError('Сначала подтвердите появление сюжетного крючка')
        return {'title':_text(raw.get('title'),'Название крючка',150),'detail':_text(raw.get('detail',''),'Завязка без раскрытия',1000,True),
                'kind':hook_kind,'opened_part_id':opening,'target_chapter':target,'resolved_part_id':resolution}
    before=_text(raw.get('before'),'До изменения',500);after=_text(raw.get('after'),'После изменения',500)
    if _norm(before)==_norm(after):raise ValueError('До и после должны различаться')
    return {'character_id':_id(raw.get('character_id')),'trait':_text(raw.get('trait'),'Черта или навык',150),
            'before':before,'after':after,'detail':_text(raw.get('detail',''),'Причина перемены',700,True),'part_id':_id(raw.get('part_id'))}


class StoryLifeMixin:
    def init_story_life(self,c):
        c.executescript('''
        CREATE TABLE IF NOT EXISTS story_life_records(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            novel_id INTEGER NOT NULL REFERENCES novels(id),
            record_type TEXT NOT NULL CHECK(record_type IN ('state','hook','development')),
            data TEXT NOT NULL,
            character_id INTEGER REFERENCES story_world_records(id),
            source_part_id INTEGER REFERENCES novel_parts(id),source_revision INTEGER,
            resolution_part_id INTEGER REFERENCES novel_parts(id),resolution_revision INTEGER,
            created INTEGER NOT NULL,updated INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS story_life_novel ON story_life_records(novel_id,record_type,id);
        CREATE INDEX IF NOT EXISTS story_life_refs ON story_life_records(novel_id,character_id);
        ''')

    def _life_ref_exists(self,c,novel_id,id):
        """Called by the world editor before changing/deleting a character."""
        return bool(c.execute('SELECT 1 FROM story_life_records WHERE novel_id=? AND character_id=? LIMIT 1',(novel_id,id)).fetchone())

    def _life_records(self,c,novel_id):
        return list(c.execute('''SELECT l.*,
            p.chapter AS opening_chapter,p.part AS opening_part,p.title AS opening_title,p.status AS opening_status,p.revision AS opening_current_revision,
            r.chapter AS closing_chapter,r.part AS closing_part,r.title AS closing_title,r.status AS closing_status,r.revision AS closing_current_revision
            FROM story_life_records l LEFT JOIN novel_parts p ON p.id=l.source_part_id AND p.novel_id=l.novel_id
            LEFT JOIN novel_parts r ON r.id=l.resolution_part_id AND r.novel_id=l.novel_id
            WHERE l.novel_id=? ORDER BY l.id''',(novel_id,)))

    @staticmethod
    def _life_source(row,before,resolution=False):
        prefix='closing' if resolution else 'opening'
        id=row['resolution_part_id' if resolution else 'source_part_id']
        revision=row['resolution_revision' if resolution else 'source_revision']
        if id is None:return None
        current=row[prefix+'_current_revision'];chapter=row[prefix+'_chapter'];part=row[prefix+'_part'];title=row[prefix+'_title']
        if current is None:reason='missing_source'
        elif row[prefix+'_status']!='accepted':reason='source_reopened'
        elif current!=revision:reason='source_changed'
        elif before is not None and (chapter,part)>=before:reason='not_before_scene'
        else:reason=None
        return {'part_id':id,'chapter':chapter,'part':part,'title':title,'revision':revision,
                'current_revision':current,'active':reason is None,'reason':reason,
                'label':f'Глава {chapter}, часть {part} · {title}' if current is not None else 'Источник недоступен'}

    @staticmethod
    def _life_order(row):
        source=row.get('source',row.get('opening_source'))
        return ((source['chapter'],source['part']) if source and source['chapter'] is not None else (0,0))+(row['id'],)

    def _life_project(self,c,novel_id,before=None):
        world=self._world_rows(c,novel_id,before)
        chars={r['id']:r for r in world['character']}
        data={kind:[] for kind in KINDS}
        for row in self._life_records(c,novel_id):
            kind=row['record_type'];value=json.loads(row['data']);source=self._life_source(row,before)
            active=source is None or source['active'];reason=None if active else source['reason']
            if kind=='hook':
                resolution=self._life_source(row,before,True)
                if source is not None and not active:status='inactive'
                elif source is None:status='planned'
                elif resolution is not None and resolution['active']:status='resolved'
                else:status='open'
                # A historically unavailable closing scene is indistinguishable
                # from an unresolved hook: no resolution id, date, title or status.
                if before is not None and (resolution is None or not resolution['active'] or not active):
                    value['resolved_part_id']=None;resolution=None
                entry={**value,'id':row['id'],'record_type':kind,'opening_source':source,'resolution_source':resolution,
                       'status':status,'active':active,'effective':active,'reason':reason,
                       'provenance':'author_plan' if source is None else 'accepted_scene'}
            else:
                char=chars.get(value['character_id'])
                if active and not (char and char['active']):active=False;reason='character_inactive'
                entry={**value,'id':row['id'],'record_type':kind,'source':source,'active':active,'effective':active,'reason':reason,
                       'character_name':char['name'] if char else 'Персонаж недоступен',
                       'provenance':'author_baseline' if source is None else 'accepted_scene'}
            data[kind].append(entry)
        # Latest applicable state per character; old snapshots remain inspectable.
        latest={}
        for entry in sorted(data['state'],key=self._life_order):
            if entry['active']:
                key=entry['character_id']
                if key in latest:latest[key]['effective']=False
                latest[key]=entry
        relations=[]
        for r in sorted(world['relation'],key=self._world_order):
            relations.append({**r,'from_name':chars.get(r['from_id'],{}).get('name','Персонаж недоступен'),
                              'to_name':chars.get(r['to_id'],{}).get('name','Персонаж недоступен')})
        return data,world,relations

    @staticmethod
    def _life_alerts(data,arcs,chapter):
        alerts=[]
        for r in data['hook']:
            r['overdue']=bool(r['active'] and r['status'] in ('open','planned') and r['target_chapter'] is not None and chapter>r['target_chapter'])
            if r['overdue']:
                alerts.append({'kind':'hook','id':r['id'],'title':r['title'],'target_chapter':r['target_chapter'],'chapter':chapter,'status':'needs_review',
                               'message':'Целевая глава прошла; проверьте, нужен ли новый срок или закрытие сюжетного крючка. Это не доказательство ошибки.'})
            opening=r.get('opening_source') or {}
            age=chapter-opening['chapter'] if isinstance(opening.get('chapter'),int) else None
            if r['active'] and r['status']=='open' and r['target_chapter'] is None and age is not None and age>=5:
                alerts.append({'kind':'hook','id':r['id'],'title':r['title'],'target_chapter':opening['chapter'],'anchor_kind':'opening','chapter':chapter,'status':'needs_review',
                               'message':f'Нить открыта {age} глав назад, подтверждённая развязка не записана. Проверьте, нужна ли ей отдача; это не доказывает, что нить забыта.'})

        for r in arcs:
            if r['active'] and r['status']!='resolved' and chapter>r['to_chapter']:
                alerts.append({'kind':'arc','id':r['id'],'title':r['title'],'target_chapter':r['to_chapter'],'chapter':chapter,'status':'needs_review',
                               'message':'Срок авторского плана прошёл; проверьте сюжетную линию. План не является подтверждённым событием.'})
        return sorted(alerts,key=lambda r:(r['target_chapter'],r['id']))

    def life_state(self,novel_id,part_id=None):
        with self.db() as c:
            n=self._world_novel(c,novel_id)
            p=self._world_part(c,novel_id,part_id) if part_id is not None else None
            last=c.execute('SELECT chapter FROM novel_parts WHERE novel_id=? ORDER BY chapter DESC,part DESC LIMIT 1',(novel_id,)).fetchone()
            chapter=p['chapter'] if p else last['chapter'] if last else 1
            before=(p['chapter'],p['part']) if p else None
            data,world,relations=self._life_project(c,novel_id,before)
            if before is not None:
                # A historical view is read-only and omits future opening/state
                # content entirely. Overview retains inactive entries for repair.
                def earlier(r):
                    source=r.get('source',r.get('opening_source'))
                    return not source or source['chapter'] is None or (source['chapter'],source['part'])<before
                for kind in KINDS:data[kind]=[r for r in data[kind] if earlier(r)]
                relations=[r for r in relations if earlier(r)]
                world['character']=[r for r in world['character'] if earlier(r)]
            parts=[{**dict(r),'label':f"Глава {r['chapter']}, часть {r['part']} · {r['title']}"}
                   for r in c.execute("SELECT id,chapter,part,title,status,revision FROM novel_parts WHERE novel_id=? AND status='accepted' ORDER BY chapter,part",(novel_id,))
                   if before is None or (r['chapter'],r['part'])<before]
        alerts=self._life_alerts(data,world['arc'],chapter)
        counts={PLURALS[k]:{'total':len(v),'active':sum(r['active'] for r in v),'effective':sum(r['effective'] for r in v)} for k,v in data.items()}
        counts['hooks'].update({status:sum(r['status']==status for r in data['hook']) for status in ('planned','open','resolved','inactive')})
        counts['relations']={'total':len(relations),'active':sum(r['active'] for r in relations),'effective':sum(r['effective'] for r in relations)}
        return {'novel_id':novel_id,'revision':n['revision'],'part_id':part_id,'chapter':chapter,'characters':world['character'],'parts':parts,
                **{PLURALS[k]:sorted(v,key=self._life_order) for k,v in data.items()},'relations':relations,'alerts':alerts[:200],'alerts_total':len(alerts),'counts':counts}

    def life_save(self,novel_id,kind,record,id=None):
        value=_sanitize(kind,record);id=_id(id) if id is not None else None
        with self.lock,self.db() as c:
            c.execute('BEGIN IMMEDIATE');self._world_novel(c,novel_id)
            rows=self._life_records(c,novel_id);old=next((r for r in rows if r['record_type']==kind and r['id']==id),None)
            if id is not None and old is None:raise ValueError('Запись не найдена в этом романе')
            if id is None and len(rows)>=MAX_LIFE:raise ValueError(f'Лимит записей истории — {MAX_LIFE}')
            source_id=value.get('opened_part_id' if kind=='hook' else 'part_id');resolution_id=value.get('resolved_part_id')
            def accepted(source_id):
                if source_id is None:return None
                p=self._world_part(c,novel_id,source_id)
                if p['status']!='accepted':raise ValueError('Источник должен быть принятой частью романа')
                return p
            source=accepted(source_id);resolution=accepted(resolution_id)
            if resolution is not None and (source is None or (resolution['chapter'],resolution['part'])<(source['chapter'],source['part'])):
                raise ValueError('Разрешение сюжетного крючка не может предшествовать его появлению')
            if kind=='hook' and source is not None and value['target_chapter'] is not None and value['target_chapter']<source['chapter']:
                raise ValueError('Целевая глава не может быть раньше завязки')
            character_id=value.get('character_id')
            if character_id is not None:
                chars={r['id']:r for r in self._world_rows(c,novel_id)['character']};char=chars.get(character_id)
                if not char:raise ValueError('Персонаж не найден в этом романе')
                if not char['active']:raise ValueError('Сначала подтвердите источник персонажа заново')
                char_source=char['source']
                if char_source and (source is None or (char_source['chapter'],char_source['part'])>(source['chapter'],source['part'])):
                    raise ValueError('Персонаж ещё не появился в этот момент истории')
            if kind=='hook' and old and resolution is not None:
                previous=json.loads(old['data'])
                if any(value[k]!=previous[k] for k in ('title','detail','kind','opened_part_id')):
                    raise ValueError('При закрытии крючка сохраняйте исходную завязку; сначала измените её без разрешения')
            for row in rows:
                if row['id']==id or row['record_type']!=kind:continue
                previous=json.loads(row['data'])
                duplicate=(kind=='state' and row['character_id']==character_id and row['source_part_id']==source_id
                           or kind=='development' and row['character_id']==character_id and row['source_part_id']==source_id and _norm(previous['trait'])==_norm(value['trait'])
                           or kind=='hook' and _norm(previous['title'])==_norm(value['title']))
                if duplicate:raise ValueError('Такая запись уже существует; откройте её для изменения')
            now=int(time.time());serial=_dump(value);source_revision=source['revision'] if source else None;resolution_revision=resolution['revision'] if resolution else None
            if old:
                if (serial,source_revision,resolution_revision)!=(old['data'],old['source_revision'],old['resolution_revision']):
                    c.execute('''UPDATE story_life_records SET data=?,character_id=?,source_part_id=?,source_revision=?,resolution_part_id=?,resolution_revision=?,updated=? WHERE novel_id=? AND id=?''',
                              (serial,character_id,source_id,source_revision,resolution_id,resolution_revision,now,novel_id,id))
                    c.execute('UPDATE novels SET revision=revision+1,updated=? WHERE id=?',(now,novel_id))
            else:
                c.execute('''INSERT INTO story_life_records(novel_id,record_type,data,character_id,source_part_id,source_revision,resolution_part_id,resolution_revision,created,updated)
                             VALUES(?,?,?,?,?,?,?,?,?,?)''',(novel_id,kind,serial,character_id,source_id,source_revision,resolution_id,resolution_revision,now,now))
                c.execute('UPDATE novels SET revision=revision+1,updated=? WHERE id=?',(now,novel_id))
        return self.life_state(novel_id)

    def life_delete(self,novel_id,kind,id):
        _id(id)
        if kind not in KINDS:raise ValueError('Неверный тип записи истории')
        with self.lock,self.db() as c:
            c.execute('BEGIN IMMEDIATE');self._world_novel(c,novel_id)
            if c.execute('DELETE FROM story_life_records WHERE novel_id=? AND record_type=? AND id=?',(novel_id,kind,id)).rowcount!=1:
                raise ValueError('Запись не найдена в этом романе')
            c.execute('UPDATE novels SET revision=revision+1,updated=? WHERE id=?',(int(time.time()),novel_id))
        return self.life_state(novel_id)

    @staticmethod
    def _life_compact(entry):
        fields={k:v for k,v in entry.items() if k not in ('active','reason','record_type','source','opening_source','resolution_source','resolved_part_id')}
        if entry['record_type']=='relation':fields['effective']=entry['effective']
        else:fields.pop('effective',None)
        s=entry.get('source',entry.get('opening_source'))
        fields['source']=None if s is None else {k:s[k] for k in ('part_id','chapter','part','revision')}
        trimmed=False
        for k,v in list(fields.items()):
            if isinstance(v,str) and len(v)>220:fields[k]=v[:220];trimmed=True
        if trimmed:fields['truncated']=True
        return fields

    def life_context(self,c,n,p,question):
        if p['novel_id']!=n['id']:raise ValueError('Часть не принадлежит роману')
        question=_text(question,'Задание',4000,True)
        before=(p['chapter'],p['part']);data,world,relations=self._life_project(c,n['id'],before)
        self._life_alerts(data,[],p['chapter'])
        query=set(sorted(set(_words(question+' '+p['intent']+' '+p['body'][-1000:])))[:100])
        # A partial later snapshot changes only its non-empty fields. Carry
        # forward earlier known values, with the exact source of every carry.
        previous={}
        for entry in sorted(data['state'],key=self._life_order):
            if not entry['active']:continue
            values=previous.setdefault(entry['character_id'],{})
            for field in ('health','clothes','mood','location','detail'):
                if entry[field]:values[field]=(entry[field],entry)
        state_rows=[]
        for entry in data['state']:
            if not entry['effective']:continue
            combined=dict(entry);carried={}
            for field,(value,older) in previous.get(entry['character_id'],{}).items():
                if not combined[field]:
                    combined[field]=value;s=older['source']
                    carried[field]={'record_id':older['id'],'source':None if s is None else {k:s[k] for k in ('part_id','chapter','part','revision')}}
            if carried:combined['carried_sources']=carried
            state_rows.append(combined)
        eligible={'states':state_rows,
                  'hooks':[r for r in data['hook'] if r['active'] and r['status'] in ('open','planned')],
                  'developments':[r for r in data['development'] if r['active']],
                  'relations':[r for r in relations if r['active']]}
        def rank(r):
            text=' '.join(v for k,v in r.items() if isinstance(v,str) and k not in ('record_type','provenance','status','reason'))
            return _score(query,text)
        def sorted_group(rows):return sorted(rows,key=lambda r:(rank(r),*self._life_order(r)),reverse=True)
        # Planned hooks far outside the present chapter must be relevant to the
        # user's request. Open established hooks remain valid reminders.
        eligible['hooks']=[r for r in eligible['hooks'] if r['status']=='open' or rank(r)>0 or r['target_chapter'] is None or r['target_chapter']<=p['chapter']+2]
        queues={k:sorted_group(v)[:(6 if k=='relations' else 5)] for k,v in eligible.items()}
        result={**{k:[] for k in eligible},'counts':{k:len(v) for k,v in eligible.items()},'selected':dict.fromkeys(eligible.keys(),0),
                'notice':'Только состояния, развитие, связи и открытые крючки из авторских исходных данных или принятых сцен строго до текущей. План крючка — не событие. Просроченный срок требует проверки, а не доказывает забытый сюжет. Пустое поле состояния не отменяет последнее известное значение; происхождение перенесённых полей указано. История связей может содержать уже заменённые отношения. Выдержки могут быть сокращены.'}
        for i in range(max((len(v) for v in queues.values()),default=0)):
            for k in ('states','hooks','developments','relations'):
                if i>=len(queues[k]):continue
                row=self._life_compact(queues[k][i]);result[k].append(row);result['selected'][k]+=1
                if len(json.dumps(result,ensure_ascii=False))>MAX_CONTEXT:
                    result[k].pop();result['selected'][k]-=1
        return result
