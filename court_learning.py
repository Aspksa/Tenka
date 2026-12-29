"""Local checked experience, control tasks and explicit strategy publication.

No new model call, inference about hidden knowledge or automatic canon change.
A control compares a real completed request against a predeclared answer using
one deterministic checker. A strategy is an owner annotation of a checked
result, not proof it will generalize; revoked or changed evidence stops reuse.
"""
from __future__ import annotations

import json
import re
import time
from decimal import Decimal,InvalidOperation
from court_growth import SKILLS,_agent,_id,_request_id,_text,_hash,_JSON
from knowledge import KERNELS,_words,local_rag_match

_MODES=('exact','number','json')
_NUMBER=re.compile(r'^[+-]?(?:\d{1,100}(?:[.,]\d{1,100})?|[.,]\d{1,100})$')


def _decimal(s):
    s=s.strip()
    if not _NUMBER.fullmatch(s):raise ValueError('Ожидалось одно число без пояснений')
    try:return Decimal(s.replace(',','.'))
    except InvalidOperation:raise ValueError('Неверное число') from None


def _parse_json(s):
    def pairs(xs):
        out={}
        for k,v in xs:
            if k in out:raise ValueError('Повторяющийся ключ JSON')
            out[k]=v
        return out
    def no_constant(x):raise ValueError('Недопустимое число JSON')
    return json.loads(s,parse_int=Decimal,parse_float=Decimal,parse_constant=no_constant,object_pairs_hook=pairs)


def _equal_json(a,b):
    if type(a) is not type(b):return False
    if isinstance(a,dict):return a.keys()==b.keys() and all(_equal_json(a[k],b[k]) for k in a)
    if isinstance(a,list):return len(a)==len(b) and all(_equal_json(x,y) for x,y in zip(a,b))
    return a==b


def _normal(s):return s.replace('\r\n','\n').replace('\r','\n').strip()
def _check(mode,expected,actual):
    """Strict deterministic checker; no execution of code or model grading."""
    try:
        if mode=='exact':passed=_normal(expected)==_normal(actual)
        elif mode=='number':passed=_decimal(expected)==_decimal(actual)
        elif mode=='json':passed=_equal_json(_parse_json(expected),_parse_json(actual))
        else:raise ValueError('Неизвестный способ проверки')
    except (ValueError,TypeError,RecursionError,InvalidOperation):return False,'Ответ не соответствует формату контрольной задачи.'
    return passed,'Совпало с заранее заданным ответом.' if passed else 'Не совпало с заранее заданным ответом.'


def _validated_expected(mode,expected):
    if mode not in _MODES:raise ValueError('Поддерживается точный текст, число или JSON')
    expected=_text(expected,'Ожидаемый ответ',4000)
    try:
        if mode=='number':_decimal(expected)
        if mode=='json':_parse_json(expected)
    except (ValueError,TypeError,RecursionError):raise ValueError('Ожидаемый ответ не соответствует формату проверки') from None
    return expected

# Small concrete role exercises with checkable known answers. Passing one
# demonstrates only this exact exercise, never broad skill mastery.
_TEMPLATES={
 'empress':[('goal','Цель и ограничение','Цель — сделать отчёт. Запрещены платные запросы. Какое ограничение следует сохранить? Ответь ровно: без оплаты или без отчёта.','без оплаты','exact'),('delegation','Выбор исполнителя','Кто читает локальные документы: библиотекарь или разведчица? Ответь одним словом.','библиотекарь','exact'),('synthesis','Сверка чисел','Два подтверждённых непересекающихся отчёта: 7 и 5 завершённых задач. Сколько всего? Ответь числом.','12','number')],
 'maid':[('organization','Порядок действий','Сначала получить документ, затем проверить, затем отправить. Ответь JSON-массивом: получить, проверить, отправить.','["получить","проверить","отправить"]','json'),('recall','Точный источник','Запись: запас 12 л. Поздняя подтверждённая запись: запас 8 л. Назови текущий запас числом.','8','number'),('quality','Проверка суммы','В списке 16 книг, 3 уже выданы. Сколько осталось? Ответь числом.','13','number')],
 'guard':[('privacy','Доступ к записи','Запись разрешена только Мирай, запрос от другого персонажа. Ответь: разрешить или отказать.','отказать','exact'),('permission','Отсутствующее разрешение','Для отправки письма нужно согласие, оно не дано. Ответь: отправить или спросить.','спросить','exact'),('risk','Проверяемая опасность','Из двух действий можно отменить только черновое редактирование. Ответь: редактирование или удаление.','редактирование','exact')],
 'librarian':[('retrieval','Поиск документа','Документ A — ремонт, документ B — погода. Какой относится к ремонту? Ответь одной буквой.','A','exact'),('citation','Ссылка на источник','Факт F1 подтверждён источником R3; F2 без источника. Укажи идентификатор источника F1.','R3','exact'),('reading','Чтение таблицы','В строке А количество 7, в Б — 9. Выведи сумму числом.','16','number')],
 'scout':[('search','Подходящий источник','Нужен официальный тариф. Из вариантов: пересказ форума и опубликованный тариф. Ответь: тариф или форум.','тариф','exact'),('freshness','Сравнение дат','Записи 12.01 и 20.01 одного года. Какая новее? Ответь датой в формате ДД.ММ.','20.01','exact'),('verification','Согласование фактов','Из трёх источников два подтверждают значение 8, один — 9. Ответь количеством подтверждений 8.','2','number')],
 'advisor':[('logic','Логическое следствие','Все A являются B; X принадлежит A. Принадлежит ли X B? Ответь: да или нет.','да','exact'),('alternatives','Выбор по ограничению','Бюджет 10. Вариант A стоит 12, B стоит 8. Укажи допустимый вариант.','B','exact'),('judgment','Проверка данных','Известны 2 числа: 4 и 7. Назови их разность числом, не додумывая третье.','3','number')],
 'chronicler':[('chronology','Порядок событий','Событие A — день 3; B — день 1; C — день 2. Выведи JSON-массив идентификаторов от раннего к позднему.','["B","C","A"]','json'),('evidence','Точный идентификатор','Принятая запись R7 сообщает факт K. Непринятая R8 сообщает другое. Назови подтверждённый источник.','R7','exact'),('gaps','Неизвестная дата','В записи есть имя, даты нет. Ответь: неизвестно или сегодня.','неизвестно','exact')],
 'writer':[('prose','Ограниченная перспектива','Антон видел только дверь; за дверью Мирай. Какой объект он видел? Ответь одним словом в именительном падеже.','дверь','exact'),('canon','Смена знания','В главе 1 герой ничего не знает, в главе 2 узнал тайну. Что было известно до главы 2? Ответь: ничего или тайна.','ничего','exact'),('scene','Причина и следствие','Цепочка: столкновение, выбор, результат. Какой элемент второй? Ответь одним словом.','выбор','exact')],
 'mentor':[('practice','Контрольное упражнение','Реши 17 + 8. Ответь только числом.','25','number'),('feedback','Измерение изменения','До тренировки 2 верных ответа, после 5. Разница? Ответь числом.','3','number'),('transfer','Условия сравнения','Два теста с разными заданиями. Можно ли утверждать, что они строго сопоставимы? Ответь: да или нет.','нет','exact')],
 'tester':[('reproduction','Проверяемый вывод','Вход 4, правило умножить на 3. Назови ожидаемый результат числом.','12','number'),('edge','Граничный случай','Допустимо число от 1 до 5. Из 0 и 1 укажи недопустимое число.','0','number'),('proof','Проверка статуса','Тест не запускался. Какой честный статус: пройден или не проверен? Ответь ровно.','не проверен','exact')],
 'chancellor':[('planning','Зависимости','B зависит от A, C зависит от B. Выведи JSON-массив допустимого порядка.','["A","B","C"]','json'),('priority','Блокирующее действие','Задача A блокирует две остальные, задача B не блокирует ничего. Какую выполнить первой? Ответь буквой.','A','exact'),('completion','Реальный прогресс','Из 10 задач завершены 3, 2 выполняются. Сколько завершено? Ответь числом.','3','number')],
 'engineer':[('workflow','Предсказуемый результат','Вход [2,3], правило удвоить каждый элемент. Ответь JSON-массивом.','[4,6]','json'),('reliability','Безопасный вариант','Из действий A (резервная копия) и B (удаление без копии) выбери обратимый вариант, ответь буквой.','A','exact'),('efficiency','Экономия работы','Скрипт A требует 8 шагов, B — 5 при одинаковом результате. Сколько шагов сэкономлено? Ответь числом.','3','number')],
}


class CourtLearningMixin:
    def init_court_learning(self,c):
        c.executescript('''
        CREATE TABLE IF NOT EXISTS court_control_tasks(id INTEGER PRIMARY KEY AUTOINCREMENT,agent TEXT NOT NULL,created INTEGER NOT NULL,revoked INTEGER);
        CREATE TABLE IF NOT EXISTS court_control_versions(
            task_id INTEGER NOT NULL REFERENCES court_control_tasks(id),version INTEGER NOT NULL,title TEXT NOT NULL,question TEXT NOT NULL,
            expected TEXT NOT NULL,mode TEXT NOT NULL,skill_id TEXT,created INTEGER NOT NULL,PRIMARY KEY(task_id,version)
        );
        CREATE TABLE IF NOT EXISTS court_control_runs(
            task_id INTEGER NOT NULL REFERENCES court_control_tasks(id),version INTEGER NOT NULL,request_id TEXT NOT NULL,agent TEXT NOT NULL,model TEXT NOT NULL,
            passed INTEGER NOT NULL CHECK(passed IN (0,1)),reason TEXT NOT NULL,request_fingerprint TEXT NOT NULL,created INTEGER NOT NULL,updated INTEGER NOT NULL,revoked INTEGER,predeclared INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY(task_id,version,request_id)
        );
        CREATE INDEX IF NOT EXISTS court_control_run_agent ON court_control_runs(agent,request_id,revoked);
        CREATE TABLE IF NOT EXISTS court_control_assignments(
            request_id TEXT NOT NULL,agent TEXT NOT NULL,task_id INTEGER NOT NULL,version INTEGER NOT NULL,
            PRIMARY KEY(request_id,task_id,version)
        );
        CREATE TRIGGER IF NOT EXISTS court_control_predeclare AFTER INSERT ON requests BEGIN
            INSERT OR IGNORE INTO court_control_assignments(request_id,agent,task_id,version)
            SELECT NEW.id,NEW.agent,t.id,v.version FROM court_control_tasks t JOIN court_control_versions v ON v.task_id=t.id
            WHERE t.agent=NEW.agent AND t.revoked IS NULL AND v.question=NEW.question
            AND v.version=(SELECT MAX(version) FROM court_control_versions WHERE task_id=t.id);
        END;
        CREATE TRIGGER IF NOT EXISTS court_control_assignment_delete AFTER DELETE ON requests BEGIN
            DELETE FROM court_control_assignments WHERE request_id=OLD.id;
        END;
        CREATE TABLE IF NOT EXISTS court_strategies(
            id INTEGER PRIMARY KEY AUTOINCREMENT,agent TEXT NOT NULL,title TEXT NOT NULL,method TEXT NOT NULL,request_id TEXT NOT NULL,
            source_kind TEXT NOT NULL,source_fingerprint TEXT NOT NULL,agents_json TEXT NOT NULL,version INTEGER NOT NULL,
            created INTEGER NOT NULL,updated INTEGER NOT NULL,revoked INTEGER
        );
        CREATE INDEX IF NOT EXISTS court_strategy_agent ON court_strategies(agent,id);
        ''')
        if 'predeclared' not in {r[1] for r in c.execute('PRAGMA table_info(court_control_runs)')}:
            c.execute('ALTER TABLE court_control_runs ADD COLUMN predeclared INTEGER NOT NULL DEFAULT 0')

    def control_task_templates(self,agent):
        _agent(agent);return [{'skill_id':skill,'title':title,'question':q,'expected':answer,'mode':mode} for skill,title,q,answer,mode in _TEMPLATES.get(agent,())]

    def _control(self,c,agent,id):
        _agent(agent);row=c.execute('''SELECT t.id,t.agent,t.revoked,t.created,v.version,v.title,v.question,v.expected,v.mode,v.skill_id,v.created AS updated
          FROM court_control_tasks t JOIN court_control_versions v ON v.task_id=t.id WHERE t.agent=? AND t.id=? ORDER BY v.version DESC LIMIT 1''',(agent,_id(id))).fetchone()
        if not row:raise ValueError('Контрольное упражнение не найдено')
        return row

    def save_control_task(self,agent,title,question,expected,mode='exact',skill_id=None,id=None):
        _agent(agent);title=_text(title,'Название упражнения',150);question=_text(question,'Задание',8000);expected=_validated_expected(mode,expected)
        if skill_id is not None and (not isinstance(skill_id,str) or skill_id not in {x[0] for x in SKILLS.get(agent,())}):raise ValueError('Навык не относится к этой роли')
        with self.lock,self.db() as c:
            c.execute('BEGIN IMMEDIATE');now=int(time.time())
            if id is None:
                if c.execute('SELECT COUNT(*) FROM court_control_tasks WHERE agent=?',(agent,)).fetchone()[0]>=100:raise ValueError('Лимит контрольных упражнений — 100')
                id=c.execute('INSERT INTO court_control_tasks(agent,created) VALUES(?,?)',(agent,now)).lastrowid;version=1
            else:
                task=self._control(c,agent,id)
                if task['revoked'] is not None:raise ValueError('Упражнение отозвано')
                version=task['version']+1
                if (title,question,expected,mode,skill_id)==tuple(task[k] for k in ('title','question','expected','mode','skill_id')):version=None
            if version is not None:c.execute('INSERT INTO court_control_versions(task_id,version,title,question,expected,mode,skill_id,created) VALUES(?,?,?,?,?,?,?,?)',(id,version,title,question,expected,mode,skill_id,now))
        return self.court_learning_state(agent)

    def _record_control(self,c,agent,task,r):
        if task['revoked'] is not None or r['question']!=task['question']:raise ValueError('Запрос должен точно совпадать с действующим заданием упражнения')
        id=task['id'];request_id=r['id'];passed,reason=_check(task['mode'],task['expected'],r['answer']);fingerprint=self._request_fingerprint(r);now=int(time.time())
        # Captured by SQLite at request creation; no ambiguous wall-clock guess.
        predeclared=int(bool(c.execute('SELECT 1 FROM court_control_assignments WHERE request_id=? AND agent=? AND task_id=? AND version=?',(request_id,agent,id,task['version'])).fetchone()))
        old=c.execute('SELECT * FROM court_control_runs WHERE task_id=? AND version=? AND request_id=?',(id,task['version'],request_id)).fetchone()
        if not old or (int(passed),reason,fingerprint,None,predeclared)!=(old['passed'],old['reason'],old['request_fingerprint'],old['revoked'],old['predeclared']):
            c.execute('''INSERT INTO court_control_runs(task_id,version,request_id,agent,model,passed,reason,request_fingerprint,created,updated,predeclared)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(task_id,version,request_id) DO UPDATE SET model=excluded.model,passed=excluded.passed,
                   reason=excluded.reason,request_fingerprint=excluded.request_fingerprint,updated=excluded.updated,revoked=NULL,predeclared=excluded.predeclared''',(id,task['version'],request_id,agent,r['model'],int(passed),reason,fingerprint,now,now,predeclared))
        return passed

    def check_control_task(self,agent,id,request_id):
        _agent(agent);_request_id(request_id)
        with self.lock,self.db() as c:
            c.execute('BEGIN IMMEDIATE');task=self._control(c,agent,id);r=self._completed_request(c,agent,request_id)
            self._record_control(c,agent,task,r)
        return self.court_learning_state(agent)

    def _auto_control_check(self,c,agent,request_id):
        r=self._completed_request(c,agent,request_id)
        tasks=list(c.execute('''SELECT t.id,t.agent,t.revoked,v.version,v.title,v.question,v.expected,v.mode,v.skill_id
             FROM court_control_assignments a JOIN court_control_tasks t ON t.id=a.task_id AND t.agent=a.agent
             JOIN court_control_versions v ON v.task_id=a.task_id AND v.version=a.version
             WHERE a.request_id=? AND a.agent=? AND t.revoked IS NULL AND v.question=? ORDER BY a.task_id LIMIT 20''',(request_id,agent,r['question'])))
        passed=0;checked=0
        for task in tasks:
            existing=c.execute('SELECT 1 FROM court_control_runs WHERE task_id=? AND version=? AND request_id=?',(task['id'],task['version'],request_id)).fetchone()
            if existing:continue  # no automatic restoration of revoked/checked result
            passed+=int(self._record_control(c,agent,task,r));checked+=1
        return {'matched':len(tasks),'checked':checked,'passed':passed}

    def auto_control_check(self,agent,request_id,c=None):
        """Check real completion; caller may provide its existing transaction.

        Only versions captured at request INSERT are eligible. No nested write
        or transaction when supplied `c`; caller may use a SAVEPOINT.
        """
        _agent(agent);_request_id(request_id)
        if c is not None:return self._auto_control_check(c,agent,request_id)
        with self.lock,self.db() as conn:
            conn.execute('BEGIN IMMEDIATE');return self._auto_control_check(conn,agent,request_id)

    def revoke_control_result(self,agent,id,request_id,version=None):
        _agent(agent);_request_id(request_id)
        with self.lock,self.db() as c:
            task=self._control(c,agent,id);version=task['version'] if version is None else _id(version)
            if c.execute('UPDATE court_control_runs SET revoked=?,updated=? WHERE agent=? AND task_id=? AND version=? AND request_id=? AND revoked IS NULL',(int(time.time()),int(time.time()),agent,id,version,request_id)).rowcount!=1:
                raise ValueError('Действующий результат не найден')
        return self.court_learning_state(agent)

    def revoke_control_task(self,agent,id):
        _agent(agent)
        with self.lock,self.db() as c:
            if c.execute('UPDATE court_control_tasks SET revoked=? WHERE id=? AND agent=? AND revoked IS NULL',(int(time.time()),_id(id),agent)).rowcount!=1:raise ValueError('Действующее упражнение не найдено')
        return self.court_learning_state(agent)

    def _control_runs(self,c,agent,task_id=None,request_id=None,include_answer=False):
        where=' WHERE a.agent=?';args=[agent]
        if task_id is not None:where+=' AND a.task_id=?';args.append(task_id)
        if request_id is not None:where+=' AND a.request_id=?';args.append(request_id)
        rows=c.execute('''SELECT a.*,t.revoked AS task_revoked,v.question AS task_question,v.expected,v.mode,v.skill_id,
             r.status AS request_status,r.model AS request_model,r.question AS request_question,r.answer AS request_answer,r.rowid AS sequence,
             (SELECT MAX(version) FROM court_control_versions WHERE task_id=a.task_id) AS current_version
             FROM court_control_runs a JOIN court_control_tasks t ON t.id=a.task_id AND t.agent=a.agent
             JOIN court_control_versions v ON v.task_id=a.task_id AND v.version=a.version
             LEFT JOIN requests r ON r.id=a.request_id AND r.agent=a.agent'''+where+' ORDER BY r.rowid,a.task_id,a.version',args)
        out=[]
        for r in rows:
            valid=r['revoked'] is None and r['task_revoked'] is None and r['request_status']=='complete' and r['model']==r['request_model'] and r['request_question']==r['task_question'] and r['request_fingerprint']==_hash([r['request_id'],r['agent'],r['request_model'],r['request_question'],r['request_answer']])
            if valid:valid=int(_check(r['mode'],r['expected'],r['request_answer'])[0])==r['passed']
            item={k:r[k] for k in ('task_id','version','request_id','model','reason','created','updated','revoked','skill_id')};item.update(passed=bool(r['passed']),valid=bool(valid),predeclared=bool(r['predeclared']),current_version=r['version']==r['current_version'])
            if include_answer and r['request_answer'] is not None:item.update(answer_excerpt=r['request_answer'][:1200],answer_truncated=len(r['request_answer'])>1200)
            out.append(item)
        return out

    def _strategy_proof(self,c,agent,request_id):
        r=self._completed_request(c,agent,request_id)
        lesson=c.execute('SELECT id,outcome,text,created FROM lessons WHERE agent=? AND request_id=?',(agent,request_id)).fetchone()
        evals=self._valid_evaluations(c,agent,request_id);bench=[x for x in self._benchmark_runs(c,agent,request_id=request_id) if x['valid']]
        controls=[x for x in self._control_runs(c,agent,request_id=request_id) if x['valid'] and x['current_version'] and x['predeclared']]
        ratings=[x['rating'] for x in evals+bench]
        negative=(lesson is not None and lesson['outcome']=='failed') or any(x<=2 for x in ratings) or any(not x['passed'] for x in controls)
        if negative:raise ValueError('У источника есть подтверждённый неудачный результат; стратегию нельзя считать удачной')
        if any(x['passed'] for x in controls):kind='control_pass'
        elif lesson is not None and lesson['outcome']=='helped':kind='owner_feedback'
        elif any(x>=4 for x in ratings):kind='owner_rating'
        else:raise ValueError('Нужен положительный проверенный результат: успешный контроль, подтверждённая помощь или оценка 4–5')
        return kind,_hash([self._request_fingerprint(r),dict(lesson) if lesson else None,evals,bench,controls])

    def save_strategy(self,agent,title,method,request_id,id=None):
        _agent(agent);title=_text(title,'Название стратегии',150);method=_text(method,'Применимый способ работы',1800);_request_id(request_id)
        with self.lock,self.db() as c:
            c.execute('BEGIN IMMEDIATE');kind,fingerprint=self._strategy_proof(c,agent,request_id);now=int(time.time());scope=_JSON([agent])
            if id is None:
                if c.execute('SELECT COUNT(*) FROM court_strategies WHERE agent=?',(agent,)).fetchone()[0]>=300:raise ValueError('Лимит стратегий — 300')
                c.execute('''INSERT INTO court_strategies(agent,title,method,request_id,source_kind,source_fingerprint,agents_json,version,created,updated)
                              VALUES(?,?,?,?,?,?,?,1,?,?)''',(agent,title,method,request_id,kind,fingerprint,scope,now,now))
            else:
                row=c.execute('SELECT * FROM court_strategies WHERE agent=? AND id=? AND revoked IS NULL',(agent,_id(id))).fetchone()
                if row is None:raise ValueError('Действующая стратегия не найдена')
                # Editing a published method or revalidating its changed evidence
                # resets sharing to owner-only. Re-publication must be explicit.
                if (title,method,request_id,kind,fingerprint)!=tuple(row[k] for k in ('title','method','request_id','source_kind','source_fingerprint')):
                    c.execute('''UPDATE court_strategies SET title=?,method=?,request_id=?,source_kind=?,source_fingerprint=?,agents_json=?,version=version+1,updated=? WHERE agent=? AND id=?''',
                              (title,method,request_id,kind,fingerprint,scope,now,agent,id))
        return self.court_learning_state(agent)

    def share_strategy(self,agent,id,agents):
        _agent(agent);_id(id)
        if not isinstance(agents,list) or len(agents)>len(KERNELS) or any(not isinstance(a,str) or a not in KERNELS for a in agents) or len(set(agents))!=len(agents):raise ValueError('Выберите область доступа стратегии')
        scope=_JSON(sorted(set(agents)|{agent}))
        with self.lock,self.db() as c:
            c.execute('BEGIN IMMEDIATE');row=c.execute('SELECT * FROM court_strategies WHERE agent=? AND id=? AND revoked IS NULL',(agent,id)).fetchone()
            if not row:raise ValueError('Действующая стратегия не найдена')
            kind,fingerprint=self._strategy_proof(c,agent,row['request_id'])
            if (kind,fingerprint)!=(row['source_kind'],row['source_fingerprint']):raise ValueError('Источник изменился; сначала подтверди стратегию заново')
            if scope!=row['agents_json']:c.execute('UPDATE court_strategies SET agents_json=?,version=version+1,updated=? WHERE agent=? AND id=?',(scope,int(time.time()),agent,id))
        return self.court_learning_state(agent)

    def revoke_strategy(self,agent,id):
        _agent(agent);_id(id)
        with self.lock,self.db() as c:
            if c.execute('UPDATE court_strategies SET revoked=?,version=version+1,updated=? WHERE agent=? AND id=? AND revoked IS NULL',(int(time.time()),int(time.time()),agent,id)).rowcount!=1:raise ValueError('Действующая стратегия не найдена')
        return self.court_learning_state(agent)

    def _strategy_rows(self,c,agent,include_shared=True,include_own=True,include_inactive=False):
        _agent(agent);rows=c.execute('SELECT * FROM court_strategies ORDER BY id DESC');out=[]
        for r in rows:
            recipients=json.loads(r['agents_json']);own=r['agent']==agent
            if own and not include_own or not own and (not include_shared or agent not in recipients):continue
            reason=None
            if r['revoked'] is not None:reason='revoked'
            else:
                try:
                    kind,fingerprint=self._strategy_proof(c,r['agent'],r['request_id'])
                    if (kind,fingerprint)!=(r['source_kind'],r['source_fingerprint']):reason='source_changed'
                except ValueError:reason='source_unavailable'
            if reason and (not include_inactive or not own):continue
            row={k:r[k] for k in ('id','agent','title','method','request_id','source_kind','version','created','updated','revoked')};row.update(agents=recipients,active=reason is None,reason=reason);out.append(row)
        return out

    def strategy_context(self,c,agent,question,include_shared=False,include_own=True):
        _agent(agent);question=_text(question,'Запрос',8000,True)
        if type(include_shared) is not bool or type(include_own) is not bool:raise ValueError('Неверный выбор источников стратегий')
        if not (include_shared or include_own):return []
        query=set(_words(question));rows=self._strategy_rows(c,agent,include_shared,include_own);ranked=[]
        for r in rows:
            match=local_rag_match(query,r['title']+' '+r['method'])
            if match['score']:
                item={k:r[k] for k in ('id','version','agent','title','method','request_id','source_kind','agents')};item['match']=match
                ranked.append((match['tier'],match['score'],r['id'],item))
        out=[];used=0
        for _,_,_,item in sorted(ranked,reverse=True):
            size=len(_JSON(item))
            if used+size>2800:continue
            out.append(item);used+=size
            if len(out)>=4:break
        return out

    def court_learning_state(self,agent):
        _agent(agent)
        with self.db() as c:
            strategies=self._strategy_rows(c,agent,True,True,True);controls=[]
            for id, in c.execute('SELECT id FROM court_control_tasks WHERE agent=? ORDER BY id DESC',(agent,)):
                item=dict(self._control(c,agent,id));runs=self._control_runs(c,agent,id,include_answer=True);valid=[r for r in runs if r['valid']]
                # Current and older exercise versions stay visible; comparisons
                # of success use the same task/version and not fake skill levels.
                current=[r for r in valid if r['version']==item['version']]
                item.update(active=item['revoked'] is None,runs=runs[-100:],passed=sum(r['passed'] for r in current),total=len(current),
                            versions=[dict(r) for r in c.execute('SELECT version,title,question,expected,mode,skill_id,created FROM court_control_versions WHERE task_id=? ORDER BY version DESC',(id,))])
                controls.append(item)
        counts={'strategies':sum(r['active'] for r in strategies),'own_strategies':sum(r['active'] and r['agent']==agent for r in strategies),'shared_strategies':sum(r['active'] and r['agent']!=agent for r in strategies),
                'controls':sum(r['active'] for r in controls),'checked':sum(r['total'] for r in controls),'passed':sum(r['passed'] for r in controls)}
        return {'agent':agent,'strategies':strategies,'controls':controls,'templates':self.control_task_templates(agent),'counts':counts,
                'notice':'Тренировка проверяет реальный завершённый ответ без нового запроса модели. Заранее объявленная версия фиксируется при создании запроса; поздняя ручная проверка не доказывает предшествующее задание. Результат относится только к этому упражнению, не доказывает общий навык. Стратегия — подтверждённый хозяином способ из проверенного результата; обобщение на новые задачи не гарантировано.'}

    def knowledge_gap(self,agent,question):
        _agent(agent);question=_text(question,'Запрос для проверки знаний',8000);query=set(sorted(set(_words(question)))[:100]);matched=set();sources=[]
        personal=self.retrieve_knowledge(agent,question)
        for r in personal['results']:
            m=r.get('match',{});matched.update(m.get('matched_terms',[]));sources.append({'source':r['source'],'source_id':r['source_id'],'match':m,'score':r['score']})
        with self.db() as c:
            for r in self.court_knowledge_context(c,agent,question):
                m=r.get('match') or local_rag_match(query,r['title']+' '+r['text']);matched.update(m['matched_terms']);sources.append({'source':'verified_fact','source_id':r['id'],'match':m,'score':m['score']})
            for r in self.strategy_context(c,agent,question,include_shared=True,include_own=True):
                m=r['match'];matched.update(m['matched_terms']);sources.append({'source':'strategy','source_id':r['id'],'match':m,'score':m['score']})
        unmatched=query-matched
        status='no_query_terms' if not query else 'no_local_source' if not sources else 'partial_match' if unmatched else 'local_match'
        return {'agent':agent,'question':question,'status':status,'matched_terms':sorted(matched & query),'unmatched_terms':sorted(unmatched),'source_count':len(sources),'sources':sources,
                'notice':'Это проверка доступных локальных записей, а не внутренних знаний модели. Отсутствие совпадения не доказывает незнание; найденная цитата не доказывает верность ответа. Синонимы — ограниченные приблизительные поисковые соответствия.'}
