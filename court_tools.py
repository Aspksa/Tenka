"""Local, role-scoped court tools. No model, network, shell or arbitrary code.

Every number is read from existing durable data, not a fictional experience.
Cross-court views include metadata only; shared text is visible solely when an
explicit publication is still valid. Recipes are bounded allowlisted reads.
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
from datetime import datetime, timezone

from core import KERNELS, kernel

ROLE_TOOLS = {
    'chronicler': ('Летопись двора', 'Подтверждённая история запросов, уроков и поручений. Только метаданные.'),
    'writer': ('Литературная мастерская', 'Собственные локальные документы и приблизительные показатели текста.'),
    'mentor': ('Академия навыков', 'Проверенные общие уроки и развитие на основании фактических результатов.'),
    'tester': ('Проверка хранилища', 'Локальная диагностика SQLite и целостности записей. Не запуск программ и не проверка качества ответов модели.'),
    'chancellor': ('Канцелярия двора', 'Очередь и этапы реальных поручений. Без текста чужих задач и докладов.'),
    'engineer': ('Мастерская процессов', 'Повторяемые рецепты из безопасных встроенных локальных проверок.'),
}
RECIPE_STEPS = {
    'court_status': 'Сводка поручений',
    'chronicle': 'Летопись событий',
    'growth': 'Развитие двора',
    'database_check': 'Проверка хранилища',
    'shared_library': 'Каталог общих уроков',
    'own_documents': 'Мои документы',
}
_LIMIT = 20
_MAX_RECIPE_STEPS = 8
_MAX_RECIPES = 40
_STATUS_LABELS = {'queued':'ожидает отправки','pending':'выполняется','complete':'завершено',
                  'unknown':'результат не подтверждён','cancelled':'отменено'}
_OUTCOME_LABELS = {'helped':'помогло','failed':'не помогло'}


def _status(status):return _STATUS_LABELS.get(status,'неизвестный статус')


def _date(value):
    try:return datetime.fromtimestamp(value,timezone.utc).strftime('%d.%m.%Y %H:%M UTC')
    except (ValueError,TypeError,OverflowError,OSError):return 'время не сохранено'


def _agent(agent, allowed):
    if not isinstance(agent,str) or agent not in allowed:
        raise ValueError('Инструмент недоступен этому персонажу')
    return kernel(agent)


def _id(id):
    if type(id) is not int or not 1<=id<=2**63-1:raise ValueError('Неверный номер рецепта')
    return id


def _text(value,label,limit):
    if not isinstance(value,str) or not 1<=len(value.strip())<=limit or '\0' in value:
        raise ValueError(f'{label}: от 1 до {limit} символов')
    return value.strip()


def _steps(value):
    if not isinstance(value,list) or not 1<=len(value)<=_MAX_RECIPE_STEPS or any(type(x) is not str or x not in RECIPE_STEPS for x in value):
        raise ValueError('Рецепт должен включать от одного до восьми встроенных шагов')
    if len(set(value))!=len(value):raise ValueError('Повторяющиеся шаги не нужны')
    return list(value)


def _summary(**rows):
    return [{'label':label,'value':value} for label,value in rows.items()]


def _item(title,detail,kind,id=None,status=None):
    row={'title':title,'detail':detail,'kind':kind}
    if id is not None:row['id']=id
    if status is not None:row['status']=status
    return row


def _name(agent):
    return KERNELS.get(agent,{}).get('name','Неизвестный персонаж')


def _statuses(rows,allowed):
    out=dict.fromkeys(allowed,0);out['other']=0
    for status,count in rows:
        out[status if status in allowed else 'other']+=count
    return out


class CourtToolsMixin:
    def init_court_tools(self,c):
        c.executescript('''
            CREATE TABLE IF NOT EXISTS court_recipes(
                id INTEGER PRIMARY KEY AUTOINCREMENT,agent TEXT NOT NULL,
                title TEXT NOT NULL,steps TEXT NOT NULL,
                created INTEGER NOT NULL,updated INTEGER NOT NULL,
                run_count INTEGER NOT NULL DEFAULT 0,last_run INTEGER
            );
            CREATE INDEX IF NOT EXISTS court_recipes_agent ON court_recipes(agent,id);
        ''')

    def _chronicle_metadata(self):
        # Do not select question, answers, reports, lesson text, model, errors,
        # messages or anyone's personal memory. Requests have sequence but no date.
        with self.db() as c:
            requests=[dict(r) for r in c.execute('SELECT id,agent,status,rowid AS sequence FROM requests ORDER BY rowid DESC LIMIT ?',(_LIMIT,))]
            lessons=[dict(r) for r in c.execute('''SELECT l.id,l.agent,l.request_id,l.outcome,l.created
                FROM lessons l JOIN requests r ON r.id=l.request_id AND r.agent=l.agent AND r.status='complete'
                ORDER BY l.created DESC,l.id DESC LIMIT ?''',(_LIMIT,))]
            runs=[dict(r) for r in c.execute('SELECT id,status,created FROM court_runs ORDER BY created DESC,rowid DESC LIMIT ?',(_LIMIT,))]
            counts={
                'requests':c.execute('SELECT COUNT(*) FROM requests').fetchone()[0],
                'confirmed_lessons':c.execute('''SELECT COUNT(*) FROM lessons l JOIN requests r ON r.id=l.request_id AND r.agent=l.agent AND r.status='complete' ''').fetchone()[0],
                'court_runs':c.execute('SELECT COUNT(*) FROM court_runs').fetchone()[0],
            }
        return {'counts':counts,'requests':requests,'lessons':lessons,'runs':runs}

    def _court_status_metadata(self):
        # Current work first; then interrupted work; then completed work.
        # No invented priorities and no private question/report text.
        with self.db() as c:
            counts=_statuses(c.execute('SELECT status,COUNT(*) FROM court_runs GROUP BY status'),('pending','complete','unknown','cancelled'))
            step_counts=_statuses(c.execute('SELECT status,COUNT(*) FROM court_steps GROUP BY status'),('queued','pending','complete','unknown','cancelled'))
            rows=[dict(r) for r in c.execute("""SELECT id,status,created FROM court_runs
              ORDER BY CASE status WHEN 'pending' THEN 0 WHEN 'unknown' THEN 1 ELSE 2 END,
              created DESC,rowid DESC LIMIT ?""",(_LIMIT,))]
            for run in rows:
                run['steps']=[dict(r) for r in c.execute('''SELECT agent,ordinal AS 'order',request_id,status
                    FROM court_steps WHERE run_id=? ORDER BY ordinal LIMIT 16''',(run['id'],))]
                run['step_count']=c.execute('SELECT COUNT(*) FROM court_steps WHERE run_id=?',(run['id'],)).fetchone()[0]
        return {'counts':counts,'step_counts':step_counts,'runs':rows}

    def _published_lessons(self,with_text=False,agent=None):
        # Exactly the same eligibility as the knowledge library. Project only
        # bounded active publications; never read drafts or revoked text.
        fields='s.id,s.agent,s.lesson_id,s.request_id,s.outcome,s.created'+(',s.text' if with_text else '')
        base=''' FROM shared_lessons s JOIN lessons l ON l.id=s.lesson_id AND l.agent=s.agent
           AND l.request_id=s.request_id AND l.outcome=s.outcome AND l.text=s.text
           JOIN requests r ON r.id=l.request_id AND r.agent=l.agent AND r.status='complete'
           WHERE s.revoked IS NULL'''
        if agent is None:
            # No implicit global read of published content; callers must be scoped.
            raise ValueError('Укажите персонажа для библиотеки')
        kernel(agent)
        base+=' AND EXISTS(SELECT 1 FROM shared_lesson_scopes sc WHERE sc.share_id=s.id AND sc.agent=?)'
        with self.db() as c:
            count=c.execute('SELECT COUNT(*)'+base,(agent,)).fetchone()[0]
            rows=[dict(r) for r in c.execute('SELECT '+fields+base+' ORDER BY s.id DESC LIMIT ?',(agent,_LIMIT))]
        return {'count':count,'items':rows}

    def _documents_metadata(self,agent):
        kernel(agent)
        with self.db() as c:
            return [dict(r) for r in c.execute('''SELECT d.id,d.agent,d.title,d.chars,d.created,
                (SELECT COUNT(*) FROM knowledge_chunks k WHERE k.document_id=d.id) AS chunks
                FROM knowledge_documents d WHERE d.agent=? ORDER BY d.id DESC LIMIT ?''',(agent,_LIMIT))]

    def _growth_metadata(self):
        summaries=[self.growth_summary(a) for a in KERNELS]
        totals={k:sum(r[k] for r in summaries) for k in ('completed','confirmed','helped','failed','shared','received','documents')}
        # `available` is intentionally not summed, since it repeats publications.
        return {'totals':totals,'agents':summaries}

    def _database_diagnostics(self):
        checks=[]
        def add(key,label,count):
            checks.append({'key':key,'label':label,'count':int(count),'status':'ok' if count==0 else 'warning','verdict':'PASS' if count==0 else 'FAIL'})
        try:
            with self.db() as c:
                # Bounded effort on very large DBs; if too slow, report unknown,
                # not a clean bill of health. No mutation, VACUUM or repair.
                until=time.monotonic()+2.0
                c.set_progress_handler(lambda: int(time.monotonic()>until),1000)
                try:
                    quick=c.execute('PRAGMA quick_check(1)').fetchone()
                    add('sqlite','SQLite quick_check',0 if quick is not None and quick[0]=='ok' else 1)
                    add('dangling_lesson','Урок без завершённого запроса',c.execute('''SELECT COUNT(*) FROM lessons l LEFT JOIN requests r ON r.id=l.request_id AND r.agent=l.agent AND r.status='complete' WHERE r.id IS NULL''').fetchone()[0])
                    add('dangling_chunk','Фрагмент без документа',c.execute('''SELECT COUNT(*) FROM knowledge_chunks k LEFT JOIN knowledge_documents d ON d.id=k.document_id WHERE d.id IS NULL''').fetchone()[0])
                    add('dangling_step','Этап без поручения',c.execute('''SELECT COUNT(*) FROM court_steps s LEFT JOIN court_runs r ON r.id=s.run_id WHERE r.id IS NULL''').fetchone()[0])
                    add('dangling_step_request','Отправленный этап без соответствующего запроса',c.execute('''SELECT COUNT(*) FROM court_steps s LEFT JOIN requests r ON r.id=s.request_id AND r.agent=s.agent AND r.status=s.status WHERE s.status IN ('pending','complete','unknown') AND r.id IS NULL''').fetchone()[0])
                    add('invalid_complete_run','Завершённое поручение с незавершёнными этапами',c.execute('''SELECT COUNT(*) FROM court_runs r WHERE r.status='complete' AND (NOT EXISTS(SELECT 1 FROM court_steps s WHERE s.run_id=r.id) OR EXISTS(SELECT 1 FROM court_steps s WHERE s.run_id=r.id AND s.status<>'complete'))''').fetchone()[0])
                    add('inactive_share','Действующая публикация без подтверждённого источника',c.execute('''SELECT COUNT(*) FROM shared_lessons s LEFT JOIN lessons l ON l.id=s.lesson_id AND l.agent=s.agent AND l.request_id=s.request_id AND l.outcome=s.outcome AND l.text=s.text LEFT JOIN requests r ON r.id=l.request_id AND r.agent=l.agent AND r.status='complete' WHERE s.revoked IS NULL AND (l.id IS NULL OR r.id IS NULL)''').fetchone()[0])
                    marks=','.join('?' for _ in KERNELS); ids=tuple(KERNELS)
                    # Table names below are fixed, not supplied by caller/recipe.
                    unknown=sum(c.execute(f'SELECT COUNT(*) FROM {table} WHERE agent NOT IN ({marks})', ids).fetchone()[0]
                        for table in ('requests','lessons','memory','messages','knowledge_documents','court_steps','shared_lessons','adopted_lessons','court_recipes'))
                    add('unknown_agent','Запись неизвестного персонажа',unknown)
                    bad=0
                    for table,allowed in (('requests',('pending','complete','unknown')),('court_runs',('pending','complete','unknown')),('court_steps',('queued','pending','complete','unknown','cancelled'))):
                        marks=','.join('?' for _ in allowed)
                        bad+=c.execute(f'SELECT COUNT(*) FROM {table} WHERE status NOT IN ({marks})',allowed).fetchone()[0]
                    add('invalid_status','Недопустимый статус',bad)
                finally:c.set_progress_handler(None,0)
        except sqlite3.DatabaseError:
            return {'status':'inconclusive','verdict':'INCONCLUSIVE','checks':checks,'limitations':'Проверка не завершена. Никаких исправлений или повторных запросов не было.'}
        failed=any(r['count'] for r in checks)
        return {'status':'warning' if failed else 'ok','verdict':'FAIL' if failed else 'PASS','checks':checks,
                'limitations':'Только целостность локальных записей; это не тест программы, модели или устройства.'}

    def writing_stats(self,agent,text):
        _agent(agent,{'writer'});text=_text(text,'Текст',24000)
        words=re.findall(r'[^\W_]+(?:[-’\'][^\W_]+)*',text,re.UNICODE)
        sentence_ends=list(re.finditer(r'[.!?…]+(?:[»”\"\')\]]*)(?=\s|$)',text))
        sentences=len(sentence_ends)+int(bool(text[sentence_ends[-1].end():].strip()) if sentence_ends else bool(words))
        paragraphs=[p for p in re.split(r'\n\s*\n',text) if p.strip()]
        return {'characters':len(text),'words':len(words),'unique_words':len({w.casefold() for w in words}),
                'sentences':sentences,'paragraphs':len(paragraphs),'reading_minutes':round(len(words)/180,1),
                'note':'Приблизительный подсчёт предложений и времени чтения, не оценка художественного качества.'}

    def _recipe_row(self,r):
        try:steps=_steps(json.loads(r['steps']))
        except (ValueError,TypeError):raise ValueError('Рецепт повреждён; пересоздайте его') from None
        return {**dict(r),'steps':steps}

    def list_recipes(self,agent):
        _agent(agent,{'engineer'})
        with self.db() as c:return [self._recipe_row(r) for r in c.execute('SELECT * FROM court_recipes WHERE agent=? ORDER BY id DESC LIMIT ?', (agent,_MAX_RECIPES))]

    def save_recipe(self,agent,title,steps,id=None):
        _agent(agent,{'engineer'});title=_text(title,'Название рецепта',100);steps=_steps(steps)
        serial=json.dumps(steps);now=int(time.time())
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            if id is None:
                if c.execute('SELECT COUNT(*) FROM court_recipes WHERE agent=?',(agent,)).fetchone()[0]>=_MAX_RECIPES:
                    raise ValueError('Лимит рецептов: 40; удалите ненужный рецепт')
                c.execute('INSERT INTO court_recipes(agent,title,steps,created,updated) VALUES(?,?,?,?,?)',(agent,title,serial,now,now))
            elif c.execute('''UPDATE court_recipes SET title=?,steps=?,updated=?,run_count=CASE WHEN steps=? THEN run_count ELSE 0 END,last_run=CASE WHEN steps=? THEN last_run ELSE NULL END WHERE id=? AND agent=?''',(title,serial,now,serial,serial,_id(id),agent)).rowcount!=1:
                raise ValueError('Рецепт не найден')
        return self.list_recipes(agent)

    def delete_recipe(self,agent,id):
        _agent(agent,{'engineer'});_id(id)
        with self.db() as c:
            if c.execute('DELETE FROM court_recipes WHERE agent=? AND id=?',(agent,id)).rowcount!=1:raise ValueError('Рецепт не найден')
        return self.list_recipes(agent)

    def run_recipe(self,agent,id):
        _agent(agent,{'engineer'});_id(id)
        with self.db() as c:
            r=c.execute('SELECT * FROM court_recipes WHERE agent=? AND id=?',(agent,id)).fetchone()
            if r is None:raise ValueError('Рецепт не найден')
            recipe=self._recipe_row(r)
            original_steps=r['steps']
        # All functions are bound here, rather than getattr or eval. This tool
        # never runs model content, reads a caller-supplied path, or calls network.
        handlers={'court_status':self._court_status_metadata,'chronicle':self._chronicle_metadata,
                  'growth':self._growth_metadata,'database_check':self._database_diagnostics,
                  'shared_library':lambda:self._published_lessons(False,agent),'own_documents':lambda:self._documents_metadata(agent)}
        results=[]
        for step in recipe['steps']:
            results.append({'step':step,'label':RECIPE_STEPS[step],'result':handlers[step]()})
        with self.db() as c:
            if c.execute('UPDATE court_recipes SET run_count=run_count+1,last_run=? WHERE agent=? AND id=? AND steps=?', (int(time.time()),agent,id,original_steps)).rowcount!=1:
                raise ValueError('Рецепт изменился во время проверки')
        return {'id':id,'title':recipe['title'],'results':results}

    def role_tools(self,agent):
        _agent(agent,ROLE_TOOLS)
        title,description=ROLE_TOOLS[agent]
        out={'agent':agent,'title':title,'description':description,'summary':[],'items':[],'data':{}}
        if agent=='chronicler':
            data=self._chronicle_metadata();c=data['counts'];out['summary']=_summary(Запросы=c['requests'],Уроки=c['confirmed_lessons'],Поручения=c['court_runs'])
            # Durable events only. Old requests have row sequence, not a date;
            # the date of lessons/published court runs is a recorded UTC field.
            out['items']=[_item('Поручение двора',f"{_status(r['status'])} · {_date(r['created'])}",'court',r['id'],r['status']) for r in data['runs']]
            out['items'] += [_item(_name(r['agent']),f"Урок · {_OUTCOME_LABELS.get(r['outcome'],'неизвестно')} · {_date(r['created'])}",'lesson',r['id'],r['outcome']) for r in data['lessons']]
            out['items'] += [_item(_name(r['agent']),f"Запрос №{r['sequence']} · {_status(r['status'])} · время не сохранено",'request',r['id'],r['status']) for r in data['requests']]
        elif agent=='writer':
            docs=self._documents_metadata(agent);growth=self.growth_summary(agent);data={'documents':docs,'stats_available':True};out['summary']=_summary(Документы=growth['documents'])
            out['items']=[_item(r['title'],f"{r['chars']} символов · {r['chunks']} фрагментов",'document',r['id']) for r in docs]
        elif agent=='mentor':
            data={'growth':self._growth_metadata(),'library':self._published_lessons(True,agent)};t=data['growth']['totals'];out['summary']=_summary(Подтверждено=t['confirmed'],Помогло=t['helped'],Неудачи=t['failed'],Опубликовано=data['library']['count'],Освоено=t['received'])
            out['items']=[_item(_name(r['agent']),r['text'],'shared',r['id'],r['outcome']) for r in data['library']['items']]
        elif agent=='tester':
            data=self.court_diagnostics(refresh=True) if hasattr(self,'court_diagnostics') else self._database_diagnostics();out['summary']=_summary(Статус=data['verdict'],Проверок=len(data['checks']))
            out['items']=[_item(r['label'],f"{r['verdict']} · найдено: {r['count']}",'check',r['key'],r['status']) for r in data['checks']]
        elif agent=='chancellor':
            data=self._court_status_metadata();c=data['counts'];out['summary']=_summary(Выполняются=c['pending'],Завершены=c['complete'],Прерваны=c['unknown'])
            for r in data['runs']:
                detail=' → '.join(f"{_name(s['agent'])}: {_status(s['status'])}" for s in r['steps']) or 'Этапов нет'
                out['items'].append(_item('Поручение · '+_status(r['status']),_date(r['created'])+' · '+detail,'court',r['id'],r['status']))
        else:
            recipes=self.list_recipes(agent);data={'recipes':recipes};out['summary']=_summary(Рецепты=len(recipes),Запуски=sum(r['run_count'] for r in recipes))
            out['recipes']=recipes;out['recipe_steps']=[{'id':k,'label':label} for k,label in RECIPE_STEPS.items()]
            out['items']=[_item(r['title'],' → '.join(RECIPE_STEPS[s] for s in r['steps']),'recipe',r['id']) for r in recipes]
        out['data']=data
        return out
