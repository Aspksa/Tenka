"""Local owner-authored profiles, verified experience and scoped fact library.

No model training, generated levels or inferred preferences. Ratings reference
real completed requests; comparisons use the same benchmark version and model.
A fact is an owner-confirmed annotation, not independent proof of external truth.
All shared data is explicitly scoped and revalidated against live provenance.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from datetime import datetime,timezone
from core import KERNELS,kernel
from knowledge import _words,_score,_ACTIVE,_SHARE_FIELDS,_SCOPE_SQL,local_rag_match

SKILLS={
 'empress': [('goal','Понимание цели','Уточняет цель и ограничения, сохраняет намерение хозяина.'),('delegation','Распределение задач','Выбирает уместных исполнителей и обосновывает поручения.'),('synthesis','Итоговое решение','Сверяет доклады и разрешает расхождения с доказательствами.')],
 'maid': [('organization','Организация','Превращает поручение в конкретные действия и не теряет детали.'),('recall','Работа с памятью','Находит уместные подтверждённые записи, не выдумывает память.'),('quality','Практическая помощь','Проверяет результат и предлагает применимый следующий шаг.')],
 'guard': [('privacy','Защита данных','Ограничивает доступ и не раскрывает чужие сведения.'),('permission','Разрешения','Отличает разрешённое действие от требующего согласия.'),('risk','Оценка риска','Называет конкретный риск и предлагает обратимый вариант.')],
 'librarian': [('retrieval','Поиск знаний','Находит релевантные записи по проверяемому источнику.'),('citation','Работа с источниками','Различает цитату, вывод и непроверенное предположение.'),('reading','Разбор документов','Точно объясняет предоставленный материал и его границы.')],
 'scout': [('search','Поиск источников','Выбирает подходящие публичные источники по задаче.'),('freshness','Актуальность','Проверяет даты и разделяет свежие и устаревшие сведения.'),('verification','Сопоставление','Проверяет независимые подтверждения и объясняет расхождения.')],
 'advisor': [('logic','Логика и причинность','Проверяет допущения, связи причин и следствий.'),('alternatives','Альтернативы','Сравнивает варианты с ограничениями и контрпримерами.'),('judgment','Обоснованный вывод','Отличает факт от гипотезы и корректирует вывод.')],
 'chronicler': [('chronology','Хронология','Сохраняет порядок событий и даты без выдумок.'),('evidence','Происхождение записей','Связывает событие с реальным источником.'),('gaps','Пробелы истории','Честно обозначает отсутствующие и противоречивые сведения.')],
 'writer': [('prose','Литературный текст','Создаёт оригинальную сцену с живым голосом и деталями.'),('canon','Связность канона','Удерживает подтверждённый мир, знания и историю персонажей.'),('scene','Драматургия','Связывает конфликт, поступок, выбор и последствия.')],
 'mentor': [('practice','Упражнения','Строит конкретную контрольную задачу и проверяемую цель.'),('feedback','Обратная связь','Объясняет ошибку по фактическому результату.'),('transfer','Перенос опыта','Сравнивает одинаковые условия и подтверждённые навыки.')],
 'tester': [('reproduction','Воспроизводимость','Определяет входы, ожидаемый результат и способ проверки.'),('edge','Граничные случаи','Находит реальные противоречия и важные негативные сценарии.'),('proof','Доказательство','Не объявляет тест пройденным без результата.')],
 'chancellor': [('planning','Планирование','Разбивает цель на конечные задачи с зависимостями.'),('priority','Приоритеты','Различает срочность, важность и блокирующие условия.'),('completion','Контроль результата','Различает план, выполняемую работу и подтверждённое завершение.')],
 'engineer': [('workflow','Рабочие процессы','Проектирует проверяемые инструменты с ясными входами и выходами.'),('reliability','Надёжность','Предлагает обратимость, проверку и безопасные ограничения.'),('efficiency','Оптимизация','Устраняет лишние действия без потери качества или безопасности.')],
}
_MAX_SCOPE=len(KERNELS)
_JSON=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
_ROUTE_STOP=set('помоги сделай пожалуйста хозяин задача нужно надо ответ вопрос что как можно мне дай расскажи напиши пожалуйста please help task'.split())


def _hash(x):return hashlib.sha256(_JSON(x).encode()).hexdigest()
def _agent(agent):
    if not isinstance(agent,str):raise ValueError('Неизвестный персонаж')
    return kernel(agent)
def _id(x):
    if type(x) is not int or not 1<=x<=2**63-1:raise ValueError('Неверный номер записи')
    return x
def _request_id(x):
    if not isinstance(x,str) or not 1<=len(x)<=240 or '\0' in x:raise ValueError('Неверный идентификатор запроса')
    return x
def _text(x,label,limit,empty=False):
    if not isinstance(x,str) or len(x)>limit or '\0' in x or (not empty and not x.strip()):raise ValueError(f"{label}: {'до' if empty else 'от 1 до'} {limit} символов")
    return x.strip()
def _scope(agents):
    if not isinstance(agents,list) or not 1<=len(agents)<=_MAX_SCOPE or any(not isinstance(a,str) or a not in KERNELS for a in agents) or len(set(agents))!=len(agents):
        raise ValueError('Явно выберите одного или нескольких придворных без повторов')
    return sorted(agents)
def _rating(x):
    if type(x) is not int or not 1<=x<=5:raise ValueError('Оценка — целое число от 1 до 5')
    return x
def _avg(values):return round(sum(values)/len(values),2) if values else None
def _date(value):
    try:return datetime.fromtimestamp(value,timezone.utc).date().isoformat()
    except (ValueError,TypeError,OverflowError,OSError):return None


class CourtGrowthMixin:
    def init_court_growth(self,c):
        c.executescript('''
        CREATE TABLE IF NOT EXISTS court_agent_profiles(
            agent TEXT PRIMARY KEY,style TEXT NOT NULL,habits TEXT NOT NULL,values_text TEXT NOT NULL,
            version INTEGER NOT NULL,updated INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS court_user_preferences(
            id INTEGER PRIMARY KEY AUTOINCREMENT,title TEXT NOT NULL,text TEXT NOT NULL,agents_json TEXT NOT NULL,
            version INTEGER NOT NULL,created INTEGER NOT NULL,updated INTEGER NOT NULL,revoked INTEGER
        );
        CREATE TABLE IF NOT EXISTS court_request_clock(
            request_id TEXT PRIMARY KEY,created INTEGER,completed_at INTEGER
        );
        CREATE TRIGGER IF NOT EXISTS court_request_time_insert AFTER INSERT ON requests BEGIN
            INSERT OR IGNORE INTO court_request_clock(request_id,created,completed_at)
            VALUES(NEW.id,CAST(strftime('%s','now') AS INTEGER),CASE WHEN NEW.status='complete' THEN CAST(strftime('%s','now') AS INTEGER) END);
        END;
        CREATE TRIGGER IF NOT EXISTS court_request_time_complete AFTER UPDATE OF status ON requests
        WHEN NEW.status='complete' AND OLD.status<>'complete' BEGIN
            INSERT INTO court_request_clock(request_id,created,completed_at) VALUES(NEW.id,NULL,CAST(strftime('%s','now') AS INTEGER))
            ON CONFLICT(request_id) DO UPDATE SET completed_at=excluded.completed_at;
        END;
        CREATE TRIGGER IF NOT EXISTS court_request_time_delete AFTER DELETE ON requests BEGIN
            DELETE FROM court_request_clock WHERE request_id=OLD.id;
        END;
        CREATE TABLE IF NOT EXISTS court_request_evaluations(
            agent TEXT NOT NULL,request_id TEXT NOT NULL,skill_id TEXT NOT NULL,rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
            comment TEXT NOT NULL,request_fingerprint TEXT NOT NULL,version INTEGER NOT NULL,
            created INTEGER NOT NULL,updated INTEGER NOT NULL,revoked INTEGER,
            PRIMARY KEY(agent,request_id,skill_id)
        );
        CREATE INDEX IF NOT EXISTS court_eval_agent ON court_request_evaluations(agent,request_id,revoked);
        CREATE TABLE IF NOT EXISTS court_benchmarks(id INTEGER PRIMARY KEY AUTOINCREMENT,agent TEXT NOT NULL,created INTEGER NOT NULL,revoked INTEGER);
        CREATE TABLE IF NOT EXISTS court_benchmark_versions(
            benchmark_id INTEGER NOT NULL REFERENCES court_benchmarks(id),version INTEGER NOT NULL,
            title TEXT NOT NULL,question TEXT NOT NULL,criterion TEXT NOT NULL,created INTEGER NOT NULL,
            PRIMARY KEY(benchmark_id,version)
        );
        CREATE TABLE IF NOT EXISTS court_benchmark_ratings(
            benchmark_id INTEGER NOT NULL REFERENCES court_benchmarks(id),version INTEGER NOT NULL,request_id TEXT NOT NULL,
            agent TEXT NOT NULL,model TEXT NOT NULL,rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),comment TEXT NOT NULL,
            request_fingerprint TEXT NOT NULL,created INTEGER NOT NULL,updated INTEGER NOT NULL,revoked INTEGER,
            PRIMARY KEY(benchmark_id,version,request_id)
        );
        CREATE INDEX IF NOT EXISTS court_benchmark_agent ON court_benchmark_ratings(agent,request_id,revoked);
        CREATE TABLE IF NOT EXISTS court_fact_library(id INTEGER PRIMARY KEY AUTOINCREMENT,created INTEGER NOT NULL,revoked INTEGER);
        CREATE TABLE IF NOT EXISTS court_fact_versions(
            fact_id INTEGER NOT NULL REFERENCES court_fact_library(id),version INTEGER NOT NULL,title TEXT NOT NULL,text TEXT NOT NULL,
            source_kind TEXT NOT NULL,source_json TEXT NOT NULL,source_fingerprint TEXT NOT NULL,agents_json TEXT NOT NULL,created INTEGER NOT NULL,
            PRIMARY KEY(fact_id,version)
        );
        ''')

    def _growth_profile(self,c,agent):
        _agent(agent)
        row=c.execute('SELECT agent,style,habits,values_text AS "values",version,updated FROM court_agent_profiles WHERE agent=?',(agent,)).fetchone()
        return dict(row) if row else {'agent':agent,'style':'','habits':'','values':'','version':0,'updated':None}

    def save_agent_profile(self,agent,style='',habits='',values=''):
        _agent(agent);style=_text(style,'Манера речи',1000,True);habits=_text(habits,'Привычки',1000,True);values=_text(values,'Ценности',1000,True)
        with self.lock,self.db() as c:
            c.execute('BEGIN IMMEDIATE');p=self._growth_profile(c,agent)
            if (style,habits,values)!=(p['style'],p['habits'],p['values']):
                c.execute('''INSERT INTO court_agent_profiles(agent,style,habits,values_text,version,updated) VALUES(?,?,?,?,1,?)
                   ON CONFLICT(agent) DO UPDATE SET style=excluded.style,habits=excluded.habits,values_text=excluded.values_text,version=version+1,updated=excluded.updated''',(agent,style,habits,values,int(time.time())))
            return self._growth_profile(c,agent)

    @staticmethod
    def _preference_row(row):
        r=dict(row);r['agents']=json.loads(r.pop('agents_json'));return r

    def _user_preferences(self,c,agent=None):
        if agent is not None:_agent(agent)
        rows=[self._preference_row(r) for r in c.execute('SELECT * FROM court_user_preferences ORDER BY id DESC LIMIT 2000')]
        if agent is not None:rows=[r for r in rows if r['revoked'] is None and agent in r['agents']]
        return rows

    def user_preferences(self,agent=None):
        with self.db() as c:return self._user_preferences(c,agent)

    def save_user_preference(self,title,text,agents,id=None):
        title=_text(title,'Название предпочтения',120);text=_text(text,'Предпочтение',1500);scope=_JSON(_scope(agents));now=int(time.time())
        with self.lock,self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            if id is None:
                if c.execute('SELECT COUNT(*) FROM court_user_preferences').fetchone()[0]>=2000:raise ValueError('Лимит предпочтений — 2000')
                c.execute('INSERT INTO court_user_preferences(title,text,agents_json,version,created,updated) VALUES(?,?,?,1,?,?)',(title,text,scope,now,now))
            else:
                row=c.execute('SELECT * FROM court_user_preferences WHERE id=? AND revoked IS NULL',(_id(id),)).fetchone()
                if not row:raise ValueError('Действующее предпочтение не найдено')
                if (title,text,scope)!=(row['title'],row['text'],row['agents_json']):
                    c.execute('UPDATE court_user_preferences SET title=?,text=?,agents_json=?,version=version+1,updated=? WHERE id=?',(title,text,scope,now,id))
        return self.user_preferences()

    def revoke_user_preference(self,id):
        with self.lock,self.db() as c:
            if c.execute('UPDATE court_user_preferences SET revoked=?,updated=?,version=version+1 WHERE id=? AND revoked IS NULL',(int(time.time()),int(time.time()),_id(id))).rowcount!=1:
                raise ValueError('Действующее предпочтение не найдено')
        return self.user_preferences()

    def user_preference_candidate(self,agent,text):
        """Only a literal user preference command; never infer or persist it."""
        _agent(agent);text=_text(text,'Сообщение',8000,True)
        match=re.fullmatch(r'\s*(?:предпочитаю|запомни\s+предпочтение|мне\s+нравится)\s*:\s*(.{1,1500})\s*',text,re.I|re.S)
        if not match or not match[1].strip():return None
        value=match[1].strip();title=' '.join(value.split())[:100]
        return {'title':title,'text':value,'agents':[agent]}

    def agent_profile_context(self,c,agent,question,include_preferences=False):
        _agent(agent);question=_text(question,'Запрос',8000,True)
        if type(include_preferences) is not bool:raise ValueError('Неверный флаг предпочтений')
        profile=self._growth_profile(c,agent);preferences=[];used=0
        if include_preferences:
            query=set(sorted(set(_words(question)))[:80]);rows=self._user_preferences(c,agent)
            rows.sort(key=lambda r:(_score(query,r['title']+' '+r['text']),r['id']),reverse=True)
            for r in rows:
                item={k:r[k] for k in ('id','title','text','agents','version','updated')};size=len(_JSON(item))
                if used+size>2200:continue
                preferences.append(item);used+=size
                if len(preferences)>=4:break
        authored=any(profile[k] for k in ('style','habits','values'))
        if not authored and not preferences:return {}
        return {'profile':profile if authored else {},'preferences':preferences,
                'notice':'Настройки речи, привычек и ценностей заданы хозяином; устойчивое ядро и правила не меняются. Предпочтения включены только по разрешённой области доступа и явному выбору.'}

    @staticmethod
    def _request_fingerprint(r):return _hash([r['id'],r['agent'],r['model'],r['question'],r['answer']])

    def _completed_request(self,c,agent,request_id):
        _agent(agent);_request_id(request_id)
        r=c.execute("SELECT * FROM requests WHERE id=? AND agent=? AND status='complete'",(request_id,agent)).fetchone()
        if not r:raise ValueError('Нужен завершённый запрос этого персонажа')
        return r

    def _valid_evaluations(self,c,agent=None,request_id=None):
        cond=" WHERE e.revoked IS NULL AND r.status='complete'";args=[]
        if agent is not None:cond+=' AND e.agent=?';args.append(agent)
        if request_id is not None:cond+=' AND e.request_id=?';args.append(request_id)
        rows=c.execute('''SELECT e.*,r.id AS rid,r.agent AS ragent,r.model AS rmodel,r.question AS rquestion,r.answer AS ranswer
              FROM court_request_evaluations e JOIN requests r ON r.id=e.request_id AND r.agent=e.agent'''+cond+' ORDER BY e.agent,e.request_id,e.skill_id',args)
        return [{k:r[k] for k in ('agent','request_id','skill_id','rating','comment','version','created','updated')} for r in rows
                if r['request_fingerprint']==_hash([r['rid'],r['ragent'],r['rmodel'],r['rquestion'],r['ranswer']]) and r['skill_id'] in {x[0] for x in SKILLS.get(r['agent'],())}]

    def save_request_evaluation(self,agent,request_id,skill_id,rating,comment=''):
        _agent(agent);rating=_rating(rating);comment=_text(comment,'Комментарий к оценке',1000,True)
        if not isinstance(skill_id,str) or skill_id not in {x[0] for x in SKILLS.get(agent,())}:raise ValueError('Навык не относится к этой роли')
        with self.lock,self.db() as c:
            c.execute('BEGIN IMMEDIATE');r=self._completed_request(c,agent,request_id);fingerprint=self._request_fingerprint(r)
            row=c.execute('SELECT * FROM court_request_evaluations WHERE agent=? AND request_id=? AND skill_id=?',(agent,request_id,skill_id)).fetchone()
            if not row or (rating,comment,fingerprint,None)!=(row['rating'],row['comment'],row['request_fingerprint'],row['revoked']):
                now=int(time.time());c.execute('''INSERT INTO court_request_evaluations(agent,request_id,skill_id,rating,comment,request_fingerprint,version,created,updated)
                        VALUES(?,?,?,?,?,?,1,?,?) ON CONFLICT(agent,request_id,skill_id) DO UPDATE SET rating=excluded.rating,comment=excluded.comment,
                        request_fingerprint=excluded.request_fingerprint,version=version+1,updated=excluded.updated,revoked=NULL''',(agent,request_id,skill_id,rating,comment,fingerprint,now,now))
        return self.court_growth(agent)

    def revoke_request_evaluation(self,agent,request_id,skill_id):
        _agent(agent);_request_id(request_id)
        if not isinstance(skill_id,str) or skill_id not in {x[0] for x in SKILLS.get(agent,())}:raise ValueError('Навык не относится к этой роли')
        with self.lock,self.db() as c:
            if c.execute('UPDATE court_request_evaluations SET revoked=?,version=version+1,updated=? WHERE agent=? AND request_id=? AND skill_id=? AND revoked IS NULL',(int(time.time()),int(time.time()),agent,request_id,skill_id)).rowcount!=1:raise ValueError('Оценка не найдена')
        return self.court_growth(agent)

    def _benchmark(self,c,agent,id):
        _agent(agent);r=c.execute('''SELECT b.id,b.agent,b.revoked,b.created,v.version,v.title,v.question,v.criterion,v.created AS updated
             FROM court_benchmarks b JOIN court_benchmark_versions v ON v.benchmark_id=b.id
             WHERE b.agent=? AND b.id=? ORDER BY v.version DESC LIMIT 1''',(agent,_id(id))).fetchone()
        if not r:raise ValueError('Контрольная задача не найдена')
        return r

    def save_benchmark(self,agent,title,question,criterion,id=None):
        _agent(agent);title=_text(title,'Название задачи',150);question=_text(question,'Одинаковое задание',8000);criterion=_text(criterion,'Критерий оценки',1500)
        with self.lock,self.db() as c:
            c.execute('BEGIN IMMEDIATE');now=int(time.time())
            if id is None:
                if c.execute('SELECT COUNT(*) FROM court_benchmarks WHERE agent=?',(agent,)).fetchone()[0]>=100:raise ValueError('Лимит контрольных задач — 100')
                id=c.execute('INSERT INTO court_benchmarks(agent,created) VALUES(?,?)',(agent,now)).lastrowid;version=1
            else:
                b=self._benchmark(c,agent,id)
                if b['revoked'] is not None:raise ValueError('Контрольная задача отозвана')
                version=b['version']+1
                if (title,question,criterion)==(b['title'],b['question'],b['criterion']):version=None
            if version is not None:c.execute('INSERT INTO court_benchmark_versions(benchmark_id,version,title,question,criterion,created) VALUES(?,?,?,?,?,?)',(id,version,title,question,criterion,now))
        return self.court_growth(agent)

    def rate_benchmark(self,agent,id,request_id,rating,comment=''):
        _agent(agent);rating=_rating(rating);comment=_text(comment,'Комментарий',1000,True)
        with self.lock,self.db() as c:
            c.execute('BEGIN IMMEDIATE');b=self._benchmark(c,agent,id)
            if b['revoked'] is not None:raise ValueError('Контрольная задача отозвана')
            r=self._completed_request(c,agent,request_id)
            if r['question']!=b['question']:raise ValueError('Задание должно точно совпадать с текущей контрольной задачей')
            fingerprint=self._request_fingerprint(r);now=int(time.time())
            old=c.execute('SELECT * FROM court_benchmark_ratings WHERE benchmark_id=? AND version=? AND request_id=?',(id,b['version'],request_id)).fetchone()
            if not old or (rating,comment,fingerprint,None)!=(old['rating'],old['comment'],old['request_fingerprint'],old['revoked']):
                c.execute('''INSERT INTO court_benchmark_ratings(benchmark_id,version,request_id,agent,model,rating,comment,request_fingerprint,created,updated)
                   VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(benchmark_id,version,request_id) DO UPDATE SET model=excluded.model,rating=excluded.rating,
                   comment=excluded.comment,request_fingerprint=excluded.request_fingerprint,updated=excluded.updated,revoked=NULL''',(id,b['version'],request_id,agent,r['model'],rating,comment,fingerprint,now,now))
        return self.court_growth(agent)

    def revoke_benchmark_rating(self,agent,id,request_id,version=None):
        _agent(agent);_request_id(request_id)
        with self.lock,self.db() as c:
            b=self._benchmark(c,agent,id);version=b['version'] if version is None else _id(version)
            if c.execute('UPDATE court_benchmark_ratings SET revoked=?,updated=? WHERE agent=? AND benchmark_id=? AND version=? AND request_id=? AND revoked IS NULL',(int(time.time()),int(time.time()),agent,id,version,request_id)).rowcount!=1:raise ValueError('Оценка контрольной задачи не найдена')
        return self.court_growth(agent)

    def revoke_benchmark(self,agent,id):
        _agent(agent)
        with self.lock,self.db() as c:
            if c.execute('UPDATE court_benchmarks SET revoked=? WHERE agent=? AND id=? AND revoked IS NULL',(int(time.time()),agent,_id(id))).rowcount!=1:raise ValueError('Действующая задача не найдена')
        return self.court_growth(agent)

    def _benchmark_runs(self,c,agent,benchmark_id=None,request_id=None):
        where=' WHERE a.agent=?';args=[agent]
        if benchmark_id is not None:where+=' AND a.benchmark_id=?';args.append(benchmark_id)
        if request_id is not None:where+=' AND a.request_id=?';args.append(request_id)
        rows=c.execute('''SELECT a.*,b.revoked AS benchmark_revoked,v.question AS benchmark_question,
              r.status AS request_status,r.model AS request_model,r.question AS request_question,r.answer AS request_answer,r.rowid AS sequence
              FROM court_benchmark_ratings a JOIN court_benchmarks b ON b.id=a.benchmark_id AND b.agent=a.agent
              JOIN court_benchmark_versions v ON v.benchmark_id=a.benchmark_id AND v.version=a.version
              LEFT JOIN requests r ON r.id=a.request_id AND r.agent=a.agent'''+where+' ORDER BY r.rowid,a.created,a.request_id,a.benchmark_id,a.version',args)
        out=[]
        for r in rows:
            valid=r['revoked'] is None and r['benchmark_revoked'] is None and r['request_status']=='complete' and r['request_question']==r['benchmark_question'] and r['model']==r['request_model'] and r['request_fingerprint']==_hash([r['request_id'],r['agent'],r['request_model'],r['request_question'],r['request_answer']])
            row={k:r[k] for k in ('benchmark_id','version','request_id','model','rating','comment','created','updated','revoked','sequence')};row['valid']=valid;out.append(row)
        return out

    def _benchmarks(self,c,agent):
        out=[]
        for key in c.execute('SELECT id FROM court_benchmarks WHERE agent=? ORDER BY id DESC LIMIT 100',(agent,)):
            b=dict(self._benchmark(c,agent,key['id']));runs=self._benchmark_runs(c,agent,b['id']);groups={}
            for r in runs:
                if r['valid']:groups.setdefault((r['version'],r['model']),[]).append(r)
            comparisons=[]
            for (v,model),rs in groups.items():
                if len(rs)<2:continue
                before,after=rs[0],rs[-1]
                comparisons.append({'version':v,'model':model,'before_rating':before['rating'],'after_rating':after['rating'],'delta':after['rating']-before['rating'],
                     'before_request_id':before['request_id'],'after_request_id':after['request_id'],'samples':len(rs),'limitations':'Одинаковые задание, критерий и модель; контекст может различаться. Это оценки хозяина, не независимый тест модели.'})
            versions=[dict(r) for r in c.execute('SELECT version,title,question,criterion,created FROM court_benchmark_versions WHERE benchmark_id=? ORDER BY version DESC',(b['id'],))]
            b.update(active=b['revoked'] is None,runs=runs[-100:],comparisons=comparisons,versions=versions);out.append(b)
        return out

    def _experience(self,c,agent,include_questions=False):
        fields='r.id,r.agent,r.model,r.status,r.rowid AS sequence,t.created,t.completed_at'+(',r.question' if include_questions else '')
        rows={r['id']:dict(r) for r in c.execute('SELECT '+fields+''' FROM requests r
             LEFT JOIN court_request_clock t ON t.request_id=r.id WHERE r.agent=? ORDER BY r.rowid''',(agent,))}
        lessons={r['request_id']:dict(r) for r in c.execute('''SELECT l.id,l.request_id,l.outcome,l.text,l.created FROM lessons l JOIN requests r
             ON r.id=l.request_id AND r.agent=l.agent AND r.status='complete' WHERE l.agent=?''',(agent,))}
        evaluations=self._valid_evaluations(c,agent);runs=[r for r in self._benchmark_runs(c,agent) if r['valid']]
        ratings={}
        for source in evaluations+runs:ratings.setdefault(source['request_id'],[]).append(source['rating'])
        return rows,lessons,evaluations,runs,ratings

    def court_route_experience(self,c,agent,question):
        _agent(agent);question=_text(question,'Задача',8000,True);query=set(sorted(set(_words(question))-_ROUTE_STOP)[:80])
        rows,lessons,evals,runs,ratings=self._experience(c,agent,True);bench={r['request_id'] for r in runs};evidence=[]
        evidence_versions={}
        for source in evals+runs:evidence_versions.setdefault(source['request_id'],[]).append(source)
        controls=[r for r in self._control_runs(c,agent) if r['valid'] and r['current_version'] and r['predeclared']] if hasattr(self,'_control_runs') else []
        by_control={}
        for source in controls:by_control.setdefault(source['request_id'],[]).append(source);evidence_versions.setdefault(source['request_id'],[]).append(source)

        if query:
            for r in rows.values():
                if r['status']!='complete' or (r['id'] not in lessons and r['id'] not in ratings and r['id'] not in by_control):continue
                match=_score(query,r['question'])
                if match<0.7:continue
                lesson=lessons.get(r['id']);rating=_avg(ratings.get(r['id'],[]))
                evidence.append({'request_id':r['id'],'model':r['model'],'match':match,'lesson_outcome':lesson['outcome'] if lesson else None,'rating':rating,'benchmark':r['id'] in bench,'sequence':r['sequence'],
                                 'control_checks':len(by_control.get(r['id'],[])),'control_passed':sum(x['passed'] for x in by_control.get(r['id'],[])),
                                 'evidence_version':_hash([r['id'],lesson,evidence_versions.get(r['id'],[])])})
        evidence.sort(key=lambda r:(r['match'],r['sequence']),reverse=True);evidence=evidence[:8]
        vals=[]
        for r in evidence:
            v=[]
            if r['lesson_outcome'] is not None:v.append(1 if r['lesson_outcome']=='helped' else -1)
            if r['rating'] is not None:v.append((r['rating']-3)/2)
            if r['control_checks']:v.append(2*r['control_passed']/r['control_checks']-1)
            vals.append(sum(v)/len(v));r.pop('sequence',None)
        # A small sample is deliberately weak evidence; no fake capability level.
        score=round(sum(vals)/(max(3,len(vals))),3) if vals else 0.0
        return {'agent':agent,'score':score,'matched':len(evidence),'helped':sum(r['lesson_outcome']=='helped' for r in evidence),
                'failed':sum(r['lesson_outcome']=='failed' for r in evidence),'rated':sum(r['rating'] is not None for r in evidence),
                'average_rating':_avg([r['rating'] for r in evidence if r['rating'] is not None]),'control_checks':sum(r['control_checks'] for r in evidence),'control_passed':sum(r['control_passed'] for r in evidence),'evidence':evidence}

    def _growth_counts(self,c,agent,rows,lessons,ratings,evals,runs):
        complete=[r for r in rows.values() if r['status']=='complete'];evaluated=set(lessons)|set(ratings)
        shared=c.execute('SELECT COUNT(*)'+_ACTIVE+' AND s.agent=?',(agent,)).fetchone()[0]
        received=c.execute('SELECT COUNT(*)'+_ACTIVE+' AND EXISTS(SELECT 1 FROM adopted_lessons a WHERE a.share_id=s.id AND a.agent=?)'+_SCOPE_SQL,(agent,agent)).fetchone()[0]
        available=c.execute('SELECT COUNT(*)'+_ACTIVE+' AND s.agent<>?'+_SCOPE_SQL,(agent,agent)).fetchone()[0]
        return {'completed':len(complete),'confirmed':len(lessons),'helped':sum(r['outcome']=='helped' for r in lessons.values()),'failed':sum(r['outcome']=='failed' for r in lessons.values()),
           'evaluated':len(evaluated),'rated':len(ratings),'average_rating':_avg([_avg(v) for v in ratings.values()]),'undated_completed':sum(r['completed_at'] is None for r in complete),
           'shared':shared,'received':received,'available':available,'documents':c.execute('SELECT COUNT(*) FROM knowledge_documents WHERE agent=?',(agent,)).fetchone()[0],
           'benchmark_runs':len(runs),'skill_evaluations':len(evals)}

    def court_growth(self,agent):
        _agent(agent)
        with self.db() as c:
            profile=self._growth_profile(c,agent);prefs=self._user_preferences(c,agent)
            rows,lessons,evals,runs,ratings=self._experience(c,agent);counts=self._growth_counts(c,agent,rows,lessons,ratings,evals,runs)
            controls=[r for r in self._control_runs(c,agent) if r['valid'] and r['current_version'] and r['predeclared']] if hasattr(self,'_control_runs') else []
            counts.update(control_checks=len(controls),control_passed=sum(r['passed'] for r in controls),evaluated=len(set(lessons)|set(ratings)|{r['request_id'] for r in controls}))
            skills=[]
            for id,title,criterion in SKILLS.get(agent,()):
                records=[r for r in evals if r['skill_id']==id];ids={r['request_id'] for r in records};vals=[r['rating'] for r in records];checks=[r for r in controls if r['skill_id']==id];checked_ids={r['request_id'] for r in checks}
                skills.append({'id':id,'title':title,'criterion':criterion,'completed':len(ids|checked_ids),'evaluated':len(ids|checked_ids),'helped':sum(lessons.get(x,{}).get('outcome')=='helped' for x in ids),'failed':sum(lessons.get(x,{}).get('outcome')=='failed' for x in ids),'rated':len(ids),'average_rating':_avg(vals),'status':'evaluated' if ids else 'checked' if checks else 'unassessed','evaluations':records[-40:],'control_checks':len(checks),'control_passed':sum(r['passed'] for r in checks)})
            history=[]
            for r in reversed(list(rows.values())[-80:]):
                history.append({'request_id':r['id'],'model':r['model'],'status':r['status'],'sequence':r['sequence'],'created':r['created'],'completed_at':r['completed_at'],
                    'lesson_outcome':lessons.get(r['id'],{}).get('outcome'),'rating':_avg(ratings.get(r['id'],[]))})
            days={}
            def day(value):
                d=_date(value)
                if d is None:return None
                return days.setdefault(d,{'date':d,'completed':0,'evaluated_ids':set(),'ratings':{},'helped':0,'failed':0,'control_checks':0,'control_passed':0})
            for r in rows.values():
                d=day(r['completed_at']) if r['status']=='complete' else None
                if d is not None:d['completed']+=1
            for r in lessons.values():
                d=day(r['created'])
                if d is not None:d['evaluated_ids'].add(r['request_id']);d[r['outcome']]+=1
            for r in evals+runs:
                d=day(r['updated'])
                if d is not None:d['evaluated_ids'].add(r['request_id']);d['ratings'].setdefault(r['request_id'],[]).append(r['rating'])
            for r in controls:
                d=day(r['updated'])
                if d is not None:d['evaluated_ids'].add(r['request_id']);d['control_checks']+=1;d['control_passed']+=int(r['passed'])
            timeline=[]
            for _,d in sorted(days.items())[-90:]:
                ids=d.pop('evaluated_ids');rs=d.pop('ratings');timeline.append({**d,'evaluated':len(ids),'rated':len(rs),'average_rating':_avg([_avg(x) for x in rs.values()])})
            benchmarks=self._benchmarks(c,agent)
        return {'agent':agent,'profile':profile,'preferences':prefs,'skills':skills,'history':history,'timeline':timeline,'benchmarks':benchmarks,'counts':counts,
                'notice':'Навыки оценивает хозяин по реальным завершённым задачам. Сопоставление контрольных задач требует одинаковых задания, версии и модели; контекст может отличаться. У старых запросов дата не была записана; такие запросы учтены отдельно и не получают вымышленную дату.'}

    def _fact_source(self,c,kind,ref):
        if kind=='owner':
            value=_text(ref,'Основание подтверждения хозяином',500);return value,_hash(['owner',value])
        if kind=='lesson':
            id=_id(ref);row=c.execute('SELECT '+_SHARE_FIELDS+_ACTIVE+' AND s.id=?',(id,)).fetchone()
            if not row:raise ValueError('Действующий опубликованный урок не найден')
            return id,_hash(dict(row))
        if kind=='document':
            if not isinstance(ref,dict) or set(ref)!={'agent','document_id'}:raise ValueError('Укажите владельца и номер документа')
            agent=ref['agent'];_agent(agent);id=_id(ref['document_id']);row=c.execute('SELECT * FROM knowledge_documents WHERE agent=? AND id=?',(agent,id)).fetchone()
            if not row:raise ValueError('Документ не найден')
            chunks=[dict(r) for r in c.execute('SELECT id,ordinal,text FROM knowledge_chunks WHERE document_id=? ORDER BY ordinal',(id,))]
            return {'agent':agent,'document_id':id},_hash([dict(row),chunks])
        if kind=='request':
            if not isinstance(ref,dict) or set(ref)!={'agent','request_id'}:raise ValueError('Укажите владельца и идентификатор запроса')
            agent=ref['agent'];r=self._completed_request(c,agent,ref['request_id']);id=r['id']
            lesson=c.execute('SELECT id,outcome,text,created FROM lessons WHERE agent=? AND request_id=?',(agent,id)).fetchone()
            evals=self._valid_evaluations(c,agent,id);runs=[b for b in self._benchmark_runs(c,agent,request_id=id) if b['valid']]
            controls=[b for b in self._control_runs(c,agent,request_id=id) if b['valid'] and b['current_version'] and b['predeclared']] if hasattr(self,'_control_runs') else []
            if not lesson and not evals and not runs and not controls:raise ValueError('Запрос должен иметь подтверждённую обратную связь или оценку')
            # Exact private evidence stays local; only a hash and public-safe IDs
            # are exposed in provenance. Edits/revocations invalidate the version.
            basis=[self._request_fingerprint(r),dict(lesson) if lesson else None,evals,runs]
            if controls:basis.append(controls)
            return {'agent':agent,'request_id':id},_hash(basis)
        raise ValueError('Выберите источник: подтверждение хозяина, опубликованный урок, документ или оценённый запрос')

    def save_court_knowledge(self,title,text,source_kind,source_ref,agents,id=None):
        title=_text(title,'Название факта',150);text=_text(text,'Подтверждённая хозяином запись',2000);agents=_scope(agents);now=int(time.time())
        with self.lock,self.db() as c:
            c.execute('BEGIN IMMEDIATE');source_ref,fingerprint=self._fact_source(c,source_kind,source_ref);source_json=_JSON(source_ref);scope=_JSON(agents)
            if source_kind=='lesson' and not set(agents)<=set(self._shared_scope(c,source_ref)):
                raise ValueError('Область общего факта не может быть шире подтверждённой области исходного урока')
            if id is None:
                if c.execute('SELECT COUNT(*) FROM court_fact_library').fetchone()[0]>=1000:raise ValueError('Лимит общих фактов — 1000')
                id=c.execute('INSERT INTO court_fact_library(created) VALUES(?)',(now,)).lastrowid;version=1
            else:
                row=c.execute('''SELECT f.revoked,v.* FROM court_fact_library f JOIN court_fact_versions v ON v.fact_id=f.id WHERE f.id=? ORDER BY version DESC LIMIT 1''',(_id(id),)).fetchone()
                if row is None or row['revoked'] is not None:raise ValueError('Действующая запись не найдена')
                version=row['version']+1
                if (title,text,source_kind,source_json,fingerprint,scope)==(row['title'],row['text'],row['source_kind'],row['source_json'],row['source_fingerprint'],row['agents_json']):version=None
            if version is not None:c.execute('INSERT INTO court_fact_versions(fact_id,version,title,text,source_kind,source_json,source_fingerprint,agents_json,created) VALUES(?,?,?,?,?,?,?,?,?)',(id,version,title,text,source_kind,source_json,fingerprint,scope,now))
        return self.court_knowledge_state()

    def revoke_court_knowledge(self,id):
        with self.lock,self.db() as c:
            if c.execute('UPDATE court_fact_library SET revoked=? WHERE id=? AND revoked IS NULL',(int(time.time()),_id(id))).rowcount!=1:raise ValueError('Действующая запись не найдена')
        return self.court_knowledge_state()

    def _fact_rows(self,c,agent=None,history=False):
        if agent is not None:_agent(agent)
        rows=c.execute('''SELECT f.id,f.created AS fact_created,f.revoked,v.version,v.title,v.text,v.source_kind,v.source_json,v.source_fingerprint,v.agents_json,v.created,
                         (SELECT MAX(version) FROM court_fact_versions WHERE fact_id=f.id) AS latest
                         FROM court_fact_library f JOIN court_fact_versions v ON v.fact_id=f.id ORDER BY f.id DESC,v.version DESC''')
        out=[]
        for r in rows:
            scope=json.loads(r['agents_json']);ref=json.loads(r['source_json']);reason=None
            if agent is not None and (agent not in scope or r['version']!=r['latest'] or r['revoked'] is not None):continue
            if r['version']!=r['latest']:reason='superseded'
            elif r['revoked'] is not None:reason='revoked'
            else:
                try:
                    _,fingerprint=self._fact_source(c,r['source_kind'],ref)
                    if fingerprint!=r['source_fingerprint']:reason='source_changed'
                    elif r['source_kind']=='lesson' and not set(scope)<=set(self._shared_scope(c,ref)):reason='source_scope_changed'
                except ValueError:reason='source_unavailable'
            active=reason is None
            if agent is not None and (not active or agent not in scope):continue
            if not history and r['version']!=r['latest']:continue
            out.append({'id':r['id'],'version':r['version'],'title':r['title'],'text':r['text'],'source_kind':r['source_kind'],'source_ref':ref,'agents':scope,
                        'created':r['fact_created'],'updated':r['created'],'active':active,'reason':reason,'revoked':r['revoked'],'provenance':'owner_confirmed'})
        return out

    def court_knowledge_context(self,c,agent,question):
        _agent(agent);question=_text(question,'Запрос',8000,True);query=set(sorted(set(_words(question)))[:80])
        if not query:return []
        rows=[]
        for r in self._fact_rows(c,agent):
            match=local_rag_match(query,r['title']+' '+r['text'])
            if match['score']:rows.append((match['tier'],match['score'],r['id'],r,match))
        results=[];used=0
        for _,_,_,r,match in sorted(rows,reverse=True):
            item={k:r[k] for k in ('id','version','title','text','source_kind','source_ref','agents','provenance')};item['match']=match;size=len(_JSON(item))
            if used+size>2800:continue
            results.append(item);used+=size
            if len(results)>=4:break
        return results

    def _fact_graph(self,c,rows,agent=None):
        nodes=[];links=[];seen=set();seen_links=set();omitted=0
        def node(id,kind,label,**extra):
            nonlocal omitted
            if id in seen:return id
            if len(nodes)>=180:omitted+=1;return None
            seen.add(id);nodes.append({'id':id,'kind':kind,'label':label[:100],**extra});return id
        def link(source,target,kind,record_id):
            nonlocal omitted
            key=(source,target,kind)
            if key in seen_links:return
            if source not in seen or target not in seen or len(links)>=300:omitted+=1;return
            seen_links.add(key);links.append({'source':source,'target':target,'kind':kind,'record_id':record_id})
        for a in ([agent] if agent else KERNELS):node('agent:'+a,'agent',KERNELS[a]['name'],agent=a)
        for r in reversed(rows[:100]):
            id=r['id'];version=r['version'];fact=node(f'fact:{id}:v{version}','fact',r['title'],record_id=id,version=version,active=r['active'])
            if fact is None:continue
            kind=r['source_kind'];ref=r['source_ref']
            if kind=='owner':source=node(f'owner:{id}:v{version}','source','Подтверждение хозяина',record_id=id)
            elif kind=='lesson':source=node('share:'+str(ref),'source','Опубликованный урок',record_id=ref)
            elif kind=='document':source=node('document:'+str(ref['document_id']),'source','Локальный документ',record_id=ref['document_id'])
            else:source=node('request:'+ref['request_id'],'source','Оценённый запрос',record_id=ref['request_id'])
            if source:link(source,fact,'provenance',id)
            if r['active']:
                for a in r['agents']:
                    if agent is None or a==agent:link(fact,'agent:'+a,'scope',id)
                # A skill appears only when the fact and a current explicit
                # skill evaluation share the same actual completed request.
                # Scoped graphs never reveal another character's evaluations.
                evidence_agent=None;evidence_request=None
                if kind=='request':evidence_agent,evidence_request=ref['agent'],ref['request_id']
                elif kind=='lesson':
                    shared=c.execute('SELECT s.agent,s.request_id'+_ACTIVE+' AND s.id=?',(ref,)).fetchone()
                    if shared:evidence_agent,evidence_request=shared['agent'],shared['request_id']
                if evidence_request is not None and (agent is None or agent==evidence_agent):
                    evaluations=self._valid_evaluations(c,evidence_agent,evidence_request)
                    if evaluations:
                        request_node=node('request:'+evidence_request,'source','Оценённый запрос',record_id=evidence_request)
                        if request_node and kind=='lesson' and source:link(request_node,source,'lesson_evidence',ref)
                        criteria={k:title for k,title,_ in SKILLS[evidence_agent]}
                        for evaluation in evaluations:
                            skill_id=evaluation['skill_id'];skill=node('skill:'+evidence_agent+':'+skill_id,'skill',criteria[skill_id],agent=evidence_agent,record_id=skill_id)
                            if skill:
                                if request_node:link(request_node,skill,'evaluated_skill_evidence',evidence_request)
                                link(fact,skill,'common_evaluated_source',id)
                                link(skill,'agent:'+evidence_agent,'evaluated_skill_of',skill_id)
            prev=f'fact:{id}:v{version-1}'
            if prev in seen:link(prev,fact,'version',id)
        return {'nodes':nodes,'links':links,'omitted':omitted,'truncated':omitted>0}

    def court_knowledge_state(self,agent=None):
        with self.db() as c:
            history=self._fact_rows(c,agent,True);facts=self._fact_rows(c,agent);graph=self._fact_graph(c,history,agent)
        return {'facts':facts,'history':history,'graph':graph,'counts':{'total':len(facts),'active':sum(r['active'] for r in facts),'versions':len(history),'revoked':sum(r['reason']=='revoked' for r in facts),'stale':sum(r['reason'] in ('source_changed','source_unavailable','source_scope_changed') for r in facts)},
                'notice':'Общие знания подтверждает хозяин; это не автоматическая проверка внешней истины. Каждая версия хранит основание и явный список получателей. Отозванные, заменённые или изменившиеся источники исключены из контекста.'}
