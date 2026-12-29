"""Structured author notes for world realism, chronology and human psychology.

These are explanatory annotations, not automatic changes to accepted canon,
character states or knowledge. Dated records are tied to the exact accepted
source revision and only enter retrieval strictly before the current scene.
"""
from __future__ import annotations

import copy
import json
import time
from knowledge import _words,_score

MAX_RECORDS=3500
MAX_CONTEXT=4500


def _field(key,label,type='text',required=False,limit=None,options=None,minimum=None,maximum=None):
    row={'key':key,'label':label,'type':type,'required':required}
    if type in ('text','textarea'):row['maxLength']=limit or (200 if type=='text' else 800)
    if options is not None:row['options']=[{'value':v,'label':label} for v,label in options]
    if minimum is not None:row['min']=minimum
    if maximum is not None:row['max']=maximum
    return row


def T(key,label,required=False,limit=200):return _field(key,label,required=required,limit=limit)
def A(key,label,required=False,limit=800):return _field(key,label,'textarea',required,limit)
def C(key,label):return _field(key,label,'character',True)
def N(key,label,required=False,minimum=0,maximum=52560000):return _field(key,label,'number',required,minimum=minimum,maximum=maximum)
def S(key,label,options,required=True):return _field(key,label,'select',required,options=options)


def R(kind,label,description,source,*fields):return {'kind':kind,'label':label,'description':description,'source':source,'fields':list(fields)}


SCHEMA=[
    R('theme','Тема и смысл','Главный вопрос произведения и его раскрытие; только авторский замысел.','none',
      T('theme','Тема',True),A('question','Главный конфликт смыслов'),A('motifs','Повторяющиеся мотивы'),A('development','Как тема развивается')),
    R('global_plot','Архитектура сюжета','Общий замысел, ставки и будущие повороты. План не равен установленному событию.','none',
      T('title','Название линии',True),A('goal','Цель',True),A('stakes','Ставки и цена'),A('milestones','Ключевые повороты'),A('ending','Предполагаемая развязка')),
    R('causality','Причина и следствие','Почему событие приводит к другому; догадку отделяем от подтверждённого источника.','optional',
      A('cause','Причина',True),A('effect','Следствие',True),A('mechanism','Механизм связи'),S('certainty','Степень уверенности',[('proposed','Предложение автора'),('inferred','Гипотеза'),('evidenced','Подкреплено принятой сценой')]),A('consequence','Дальнейшие последствия')),
    R('magic','Законы магии','Правило, ограничения и цена силы; не автоматическое изменение канона.','optional',
      T('name','Название правила',True),A('rule','Что делает магия',True),A('cost','Цена'),A('limits','Ограничения'),A('exceptions','Исключения и отказ')),
    R('physics','Физика мира','Условия физических явлений, последствия и границы допустимого.','optional',
      T('name','Название закона',True),A('rule','Правило',True),A('limits','Условия и ограничения'),A('examples','Наблюдаемые последствия')),
    R('history','История мира','Исторический фон и его последствия; легенда не равна факту.','optional',
      T('event','Событие',True),T('period','Эпоха или дата'),T('actors','Участники'),A('consequences','Последствия'),S('source_accuracy','Характер сведений',[('confirmed','Автором подтверждено'),('tradition','Предание'),('rumor','Слух'),('unknown','Неизвестно')])) ,
    R('economy','Экономика и ресурсы','Деньги, ресурсы, торговля и ограничения влияют на действия.','optional',
      T('domain','Область экономики',True),A('resources','Ресурсы и производство'),A('prices','Цены, доходы и доступность'),A('exchange','Обмен и торговля'),A('constraints','Ограничения'),A('consequence','Последствия для мира')),
    R('hierarchy','Иерархия и власть','Кто имеет право решать, кому подчиняется и несёт ответственность.','optional',
      T('group','Государство, дом или организация',True),A('ranks','Ступени и должности',True),A('permissions','Полномочия'),A('obligations','Обязанности'),A('consequences','Последствия нарушения')),
    R('culture','Культура и обычаи','Традиции, запреты и различия групп без автоматического знания героев.','optional',
      T('group','Народ или группа',True),T('custom','Обычай или традиция',True),A('taboo','Запреты'),A('meaning','Смысл и причины'),A('variation','Исключения и разногласия')),
    R('offstage','События вне кадра','То, что происходит без присутствия героя; не устанавливает осведомлённость персонажей. Без источника — план.','optional',
      T('event','Событие',True),T('location','Место'),T('participants','Участники'),A('visibility','Кто мог наблюдать; кому неизвестно'),A('consequences','Влияние на историю')),
    R('concept','Понятия Земли и мира','Происхождение и определение понятия; принадлежность миру не означает знания его жителями.','optional',
      T('name','Название понятия',True),S('origin','Происхождение',[('earth','Земля'),('world','Мир романа'),('both','Оба мира'),('unknown','Неизвестно')]),A('description','Определение',True),A('equivalents','Местные аналоги и названия'),A('limitations','Что не следует считать известным')),
    R('exposure','Первое знакомство по этапам','У каждого героя отдельные первые этапы: услышал, увидел, попробовал, получил объяснение, научился использовать. Один принятый источник на этап; услышать — не значит освоить.','required',
      C('character_id','Персонаж'),T('concept','Понятие',True),S('mode','Что произошло',[('heard','Услышал'),('witnessed','Увидел'),('tried','Попробовал'),('learned','Получил объяснение'),('prepared','Приготовил или использовал'),('mastered','Научился использовать/готовить'),('misunderstood','Понял неверно')]),A('detail','Что именно увидел или услышал'),A('limits','Что остаётся неизвестным')),
    R('transfer','Передача знаний','От кого, кому и с каким ограниченным результатом была передача. Не изменяет канон знаний автоматически.','required',
      C('giver_id','Кто объяснил'),C('recipient_id','Кто получил'),T('concept','Понятие',True),A('method','Способ передачи',True),S('result','Результат',[('heard','Только услышал'),('partial','Частично понял'),('understood','Понял объяснение'),('misunderstood','Понял неверно'),('not_transferred','Передача не состоялась')]),A('detail','Конкретные сведения'),A('limits','Что осталось неизвестным')),
    R('psychology','Психология героя','Страхи, убеждения, триггеры и их влияние; не автоматическое изменение характера.','optional',
      C('character_id','Персонаж'),T('focus','Тема психологической черты',True),A('fear','Страх'),A('belief','Убеждение'),A('trigger','Триггер'),A('behavior','Поведение'),A('limits','Внутреннее противоречие')),
    R('memory','Личные воспоминания','Субъективное воспоминание персонажа и его влияние; не доказательство реального события.','optional',
      C('character_id','Персонаж'),T('title','Воспоминание',True),A('detail','Что помнит',True),T('emotion','Эмоция'),A('impact','Влияние на сегодняшние поступки')),
    R('emotional_continuity','Эмоциональная причинность','Причины эмоциональной реакции и её последствия. Текущее настроение — в Истории состояний.','required',
      C('character_id','Персонаж'),A('trigger','Причина реакции',True),A('reaction','Реакция',True),A('carryover','Как влияет на следующие сцены'),A('recovery','Что меняет реакцию со временем')),
    R('physical_continuity','Телесная причинность','Причины повреждения, ограничения движений и последствия. Текущее здоровье — в Истории состояний.','required',
      C('character_id','Персонаж'),A('cause','Причина',True),A('limitation','Ограничение',True),A('recovery','Условия восстановления'),A('consequences','Что необходимо учитывать дальше')),
    R('relationship_consequence','Последствия отношений','Почему возникла перемена и как влияет на поступки. Не заменяет историю отношений в Мире.','required',
      C('from_id','Первый персонаж'),C('to_id','Второй персонаж'),A('cause','Причина перемены',True),A('consequence','Последствие',True),A('risk','Непонимание или риск'),A('repair','Что могло бы изменить ситуацию')),
    R('calendar','Календарь мира','Устройство времени, единицы и опорные даты. Не переводим вымышленный календарь автоматически.','optional',
      T('name','Календарь или система',True),A('units','Единицы времени',True),A('rules','Правила отсчёта'),A('anchor','Опорные даты'),A('seasons','Сезоны'),A('limitations','Несопоставимые системы')),
    R('scene_time','Время и место сцены','Длительность и место принятой сцены; время в пути указывается отдельно, без автоматического пересчёта календаря.','required',
      T('date','Дата по календарю мира'),N('day_index','Порядковый день истории',False,0,20000000),T('place','Место',True),T('time_of_day','Время суток'),N('duration_minutes','Длительность сцены, минут'),N('travel_minutes','Время в пути до сцены, минут'),A('transition','Переход и условия перемещения')),
    R('place','География и пространство','Место, расстояния, условия доступа и перемещения; не заменяет местонахождение героя.','optional',
      T('name','Название места',True),T('region','Регион'),A('description','Особенности и положение'),A('access','Как добраться и ограничения'),A('travel_constraints','Расстояния и условия дороги')),
]
_BY_KIND={r['kind']:r for r in SCHEMA}


def _id(x):
    if type(x) is not int or not 1<=x<=2**63-1:raise ValueError('Неверный номер записи реализма')
    return x


def _norm(x):return ' '.join(x.casefold().replace('ё','е').split())

def _dump(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))


def _sanitize(kind,values,part_id):
    if not isinstance(kind,str) or kind not in _BY_KIND or not isinstance(values,dict):raise ValueError('Неверный тип записи реализма')
    schema=_BY_KIND[kind];fields={f['key']:f for f in schema['fields']}
    if set(values)-fields.keys():raise ValueError('Неизвестное поле записи реализма')
    if part_id is not None:_id(part_id)
    if schema['source']=='required' and part_id is None:raise ValueError('У этой записи должен быть принятый источник')
    if schema['source']=='none' and part_id is not None:raise ValueError('Авторский замысел не привязывается как факт к сцене')
    out={}
    for key,f in fields.items():
        x=values.get(key);type_=f['type'];required=f['required'];label=f['label']
        if type_ in ('text','textarea'):
            if x is None and not required:x=''
            if not isinstance(x,str) or len(x)>f['maxLength'] or '\0' in x or (required and not x.strip()):
                raise ValueError(f"{label}: {'до' if not required else 'от 1 до'} {f['maxLength']} символов")
            x=x.strip()
        elif x is None or x=='':
            if required:raise ValueError('Заполните поле: '+label)
            x=None
        elif type_=='number':
            if type(x) is not int or not f['min']<=x<=f['max']:raise ValueError(f"{label}: целое число от {f['min']} до {f['max']}")
        elif type_=='character':_id(x)
        elif type_=='select':
            if x not in [v['value'] for v in f['options']]:raise ValueError('Неверный вариант: '+label)
        out[key]=x
    if kind=='causality' and out['certainty']=='evidenced' and part_id is None:raise ValueError('Подкреплённая причинная связь требует принятого источника')
    if kind=='transfer' and out['giver_id']==out['recipient_id']:raise ValueError('Передача знаний требует двух разных персонажей')
    if kind=='relationship_consequence' and out['from_id']==out['to_id']:raise ValueError('Последствия отношений требуют двух разных персонажей')
    if kind=='psychology' and not any(out[k] for k in ('fear','belief','trigger','behavior','limits')):raise ValueError('Опишите хотя бы одну психологическую особенность')
    return out


def _refs(kind,values):
    return {f['key']:values[f['key']] for f in _BY_KIND[kind]['fields'] if f['type']=='character' and values[f['key']] is not None}


def _key(kind,v):
    # One named item per source; dated revisions may coexist. First exposure is
    # unique across time by character, concept and encounter mode; scene time per source.
    fields={'theme':('theme',),'global_plot':('title',),'magic':('name',),'physics':('name',),'history':('event','period'),
            'economy':('domain',),'hierarchy':('group',),'culture':('group','custom'),'offstage':('event',),
            'concept':('name',),'exposure':('character_id','concept','mode'),'transfer':('giver_id','recipient_id','concept'),
            'psychology':('character_id','focus'),'memory':('character_id','title'),'calendar':('name',),'place':('name',),'scene_time':()}.get(kind)
    if fields is None:return None
    return tuple(_norm(v[k]) if isinstance(v[k],str) else v[k] for k in fields)


def _provenance(kind,v,source):
    if kind in ('theme','global_plot') or kind=='offstage' and source is None or kind=='causality' and v['certainty']=='proposed':return 'author_plan'
    if kind=='causality' and v['certainty']=='inferred' or kind=='history' and v['source_accuracy']!='confirmed' or kind=='memory':return 'author_hypothesis' if kind!='memory' else 'subjective_memory'
    return 'accepted_annotation' if source is not None else 'author_baseline'


class RealismDataMixin:
    def init_realism(self,c):
        c.executescript('''
        CREATE TABLE IF NOT EXISTS realism_records(
            id INTEGER PRIMARY KEY AUTOINCREMENT,novel_id INTEGER NOT NULL REFERENCES novels(id),
            kind TEXT NOT NULL,values_json TEXT NOT NULL,
            part_id INTEGER REFERENCES novel_parts(id),part_revision INTEGER,
            created INTEGER NOT NULL,updated INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS realism_novel ON realism_records(novel_id,kind,id);
        CREATE TABLE IF NOT EXISTS realism_character_refs(
            record_id INTEGER NOT NULL REFERENCES realism_records(id),
            character_id INTEGER NOT NULL REFERENCES story_world_records(id),
            PRIMARY KEY(record_id,character_id)
        );
        CREATE INDEX IF NOT EXISTS realism_refs_character ON realism_character_refs(character_id,record_id);
        ''')

    def _realism_ref_exists(self,c,novel_id,id):
        return bool(c.execute('''SELECT 1 FROM realism_character_refs ref JOIN realism_records r ON r.id=ref.record_id
               WHERE r.novel_id=? AND ref.character_id=? LIMIT 1''',(novel_id,id)).fetchone())

    def _realism_db_rows(self,c,novel_id):
        return list(c.execute('''SELECT r.*,p.chapter AS source_chapter,p.part AS source_part,p.title AS source_title,p.status AS source_status,p.revision AS source_current_revision
             FROM realism_records r LEFT JOIN novel_parts p ON p.id=r.part_id AND p.novel_id=r.novel_id
             WHERE r.novel_id=? ORDER BY r.id''',(novel_id,)))

    @staticmethod
    def _realism_order(row):
        s=row['source'];return ((s['chapter'],s['part']) if s and s['chapter'] is not None else (0,0))+(row['id'],)

    def _realism_rows(self,c,novel_id,before=None):
        chars={r['id']:r for r in self._world_rows(c,novel_id,before)['character']}
        records=[]
        for row in self._realism_db_rows(c,novel_id):
            kind=row['kind'];values=json.loads(row['values_json']);source=None;reason=None
            if row['part_id'] is not None:
                current=row['source_current_revision']
                if current is None:reason='missing_source'
                elif row['source_status']!='accepted':reason='source_reopened'
                elif current!=row['part_revision']:reason='source_changed'
                elif before is not None and (row['source_chapter'],row['source_part'])>=before:reason='not_before_scene'
                source={'part_id':row['part_id'],'chapter':row['source_chapter'],'part':row['source_part'],'title':row['source_title'],'revision':row['part_revision'],'current_revision':current,'active':reason is None,'reason':reason,
                        'label':f"Глава {row['source_chapter']}, часть {row['source_part']} · {row['source_title']}" if current is not None else 'Источник недоступен'}
            refs=_refs(kind,values);names={key:chars.get(id,{}).get('name','Персонаж недоступен') for key,id in refs.items()}
            if reason is None and any(not chars.get(id,{}).get('active') for id in refs.values()):reason='character_inactive'
            records.append({'id':row['id'],'kind':kind,'label':_BY_KIND[kind]['label'],'values':values,'part_id':row['part_id'],'source':source,
                            'active':reason is None,'reason':reason,'effective':reason is None,'provenance':_provenance(kind,values,source),'character_names':names})
        # For definitions and other named baseline notes, prefer the latest
        # applicable annotation; previous versions remain in the local archive.
        singleton={'magic','physics','economy','hierarchy','culture','concept','calendar','place'}
        latest={}
        for r in sorted(records,key=self._realism_order):
            if r['active'] and r['kind'] in singleton:
                key=(r['kind'],_key(r['kind'],r['values']))
                if key in latest:latest[key]['effective']=False
                latest[key]=r
        return records

    def realism_state(self,novel_id,part_id=None):
        with self.db() as c:
            n=self._world_novel(c,novel_id);p=self._world_part(c,novel_id,part_id) if part_id is not None else None
            before=(p['chapter'],p['part']) if p else None
            records=self._realism_rows(c,novel_id,before)
            chars=self._world_rows(c,novel_id,before)['character']
            if before is not None:
                # Historical views expose only usable evidence. The overview keeps
                # invalidated rows visible for explicit revalidation or deletion.
                records=[r for r in records if r['active']];chars=[r for r in chars if r['active']]
            parts=[{**dict(r),'label':f"Глава {r['chapter']}, часть {r['part']} · {r['title']}"}
                   for r in c.execute("SELECT id,chapter,part,title,status,revision FROM novel_parts WHERE novel_id=? AND status='accepted' ORDER BY chapter,part",(novel_id,))
                   if before is None or (r['chapter'],r['part'])<before]
        counts={kind:{'total':0,'active':0,'effective':0} for kind in _BY_KIND}
        for r in records:
            s=counts[r['kind']];s['total']+=1;s['active']+=int(r['active']);s['effective']+=int(r['effective'])
        return {'novel_id':novel_id,'revision':n['revision'],'part_id':part_id,'schema':copy.deepcopy(SCHEMA),'records':sorted(records,key=self._realism_order),
                'characters':chars,'parts':parts,'counts':counts}

    def realism_save(self,novel_id,kind,values,part_id=None,id=None):
        values=_sanitize(kind,values,part_id);id=_id(id) if id is not None else None
        with self.lock,self.db() as c:
            c.execute('BEGIN IMMEDIATE');self._world_novel(c,novel_id)
            rows=self._realism_db_rows(c,novel_id);old=next((r for r in rows if r['id']==id and r['kind']==kind),None)
            if id is not None and old is None:raise ValueError('Запись реализма не найдена в этом романе')
            if id is None and len(rows)>=MAX_RECORDS:raise ValueError(f'Лимит записей реализма — {MAX_RECORDS}')
            source=self._world_part(c,novel_id,part_id) if part_id is not None else None
            if source and source['status']!='accepted':raise ValueError('Источник должен быть принятой частью романа')
            refs=_refs(kind,values)
            if refs:
                chars={r['id']:r for r in self._world_rows(c,novel_id)['character']}
                for char_id in refs.values():
                    char=chars.get(char_id)
                    if not char:raise ValueError('Персонаж не найден в этом романе')
                    if not char['active']:raise ValueError('Сначала подтвердите источник персонажа заново')
                    ch=char['source']
                    if ch and (source is None or (ch['chapter'],ch['part'])>(source['chapter'],source['part'])):
                        raise ValueError('Персонаж ещё не появился в этот момент истории')
            key=_key(kind,values)
            if key is not None:
                for row in rows:
                    if row['id']==id or row['kind']!=kind:continue
                    if (kind=='exposure' or row['part_id']==part_id) and _key(kind,json.loads(row['values_json']))==key:
                        raise ValueError('Такая запись уже существует; откройте её для изменения')
            now=int(time.time());serial=_dump(values);revision=source['revision'] if source else None
            if old:
                if (serial,part_id,revision)==(old['values_json'],old['part_id'],old['part_revision']):pass
                else:
                    c.execute('UPDATE realism_records SET values_json=?,part_id=?,part_revision=?,updated=? WHERE novel_id=? AND id=?',(serial,part_id,revision,now,novel_id,id))
                    c.execute('DELETE FROM realism_character_refs WHERE record_id=?',(id,))
                    c.executemany('INSERT INTO realism_character_refs(record_id,character_id) VALUES(?,?)',((id,ref) for ref in sorted(set(refs.values()))))
                    c.execute('UPDATE novels SET revision=revision+1,updated=? WHERE id=?',(now,novel_id))
            else:
                id=c.execute('INSERT INTO realism_records(novel_id,kind,values_json,part_id,part_revision,created,updated) VALUES(?,?,?,?,?,?,?)',(novel_id,kind,serial,part_id,revision,now,now)).lastrowid
                c.executemany('INSERT INTO realism_character_refs(record_id,character_id) VALUES(?,?)',((id,ref) for ref in sorted(set(refs.values()))))
                c.execute('UPDATE novels SET revision=revision+1,updated=? WHERE id=?',(now,novel_id))
        return self.realism_state(novel_id)

    def realism_delete(self,novel_id,id):
        _id(id)
        with self.lock,self.db() as c:
            c.execute('BEGIN IMMEDIATE');self._world_novel(c,novel_id)
            if not c.execute('SELECT 1 FROM realism_records WHERE novel_id=? AND id=?',(novel_id,id)).fetchone():raise ValueError('Запись реализма не найдена в этом романе')
            c.execute('DELETE FROM realism_character_refs WHERE record_id=?',(id,))
            c.execute('DELETE FROM realism_records WHERE novel_id=? AND id=?',(novel_id,id))
            c.execute('UPDATE novels SET revision=revision+1,updated=? WHERE id=?',(int(time.time()),novel_id))
        return self.realism_state(novel_id)

    def realism_context(self,c,n,p,question):
        if p['novel_id']!=n['id']:raise ValueError('Часть не принадлежит роману')
        if not isinstance(question,str) or len(question)>4000 or '\0' in question:raise ValueError('Задание до 4000 символов')
        rows=[r for r in self._realism_rows(c,n['id'],(p['chapter'],p['part'])) if r['active'] and r['effective']]
        query=set(sorted(set(_words(question+' '+p['intent']+' '+p['body'][-1000:])))[:100])
        def rank(r):
            text=' '.join(v for v in r['values'].values() if isinstance(v,str))+' '+' '.join(r['character_names'].values())
            return _score(query,text)
        ranked=sorted(rows,key=lambda r:(rank(r),*self._realism_order(r)),reverse=True)
        counts={kind:sum(r['kind']==kind for r in rows) for kind in _BY_KIND}
        result={'records':[],'counts':counts,'selected':dict.fromkeys(_BY_KIND,0),
                'notice':'Авторские аннотации не изменяют принятый канон. Планы и гипотезы — не произошедшие факты. Происхождение понятия не означает знания героя; различай отдельные первые этапы знакомства (услышал, увидел, попробовал, получил объяснение, научился использовать) и не приравнивай передачу к освоению. Для текущих отношений, здоровья и настроения учитывай подтверждённые записи Мира и Истории. Знания и контакты сопоставляй по моменту: позднее объяснение может уточнять прежнее незнание, частичное понимание не означает мастерство; при расхождении укажи неопределённость. Воспоминание субъективно. Выдержки могут быть сокращены.'}
        # Protect both highly relevant older evidence and the novel-wide author
        # theme/plot; then fill with diverse relevant/current annotations.
        priority=[];seen=set()
        def add(row):
            if row['id'] not in seen:seen.add(row['id']);priority.append(row)
        for r in ranked:
            if rank(r)>0 and sum(x['kind']==r['kind'] for x in priority)==0:add(r)
            if len(priority)>=3:break
        for kind in ('theme','global_plot','scene_time'):
            row=next((r for r in ranked if r['kind']==kind),None)
            if row:add(row)
        for r in ranked:
            if rank(r)>0:add(r)
        for kind in _BY_KIND:
            row=next((r for r in ranked if r['kind']==kind),None)
            if row:add(row)
        for r in priority:
            values={k:v for k,v in r['values'].items() if v is not None and v!=''};shortened=False
            for key,v in list(values.items()):
                if isinstance(v,str) and len(v)>220:values[key]=v[:220];shortened=True
            source=r['source'];entry={'id':r['id'],'kind':r['kind'],'label':r['label'],'values':values,'part_id':r['part_id'],
                'source':None if source is None else {k:source[k] for k in ('part_id','chapter','part','revision')},'character_names':r['character_names'],'provenance':r['provenance']}
            if shortened:entry['truncated']=True
            result['records'].append(entry);result['selected'][r['kind']]+=1
            if len(json.dumps(result,ensure_ascii=False))>MAX_CONTEXT:
                result['records'].pop();result['selected'][r['kind']]-=1
        return result
