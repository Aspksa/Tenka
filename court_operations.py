"""Local owner-operated court tools: planner, static inspection, diagnostics.

Neither task titles nor reminder notes originate from other agents' chats.
They are entered explicitly by the owner in a shared local planner. Nothing
here invokes a provider, shell, filesystem traversal, or background OS job.
"""
from __future__ import annotations

import ast
import hashlib
import json
import re
import sqlite3
import time
from pathlib import PurePosixPath
from court_personal import CourtPersonalMixin, CAPABILITIES
from core import KERNELS

TASK_AGENTS = frozenset(('maid', 'chancellor'))
OPERATION_AGENTS = TASK_AGENTS | frozenset(('engineer', 'tester','guard'))
TASK_STATUSES = ('open', 'in_progress', 'done', 'cancelled')
TASK_LIMIT = 500
DEPENDENCY_LIMIT = 16
MAX_DUE = 4102444799  # 2099-12-31 23:59:59 UTC
DIAGNOSTIC_TTL = 120
PROJECT_MAX_FILES = 20
PROJECT_MAX_BYTES = 60_000  # before HTTP JSON overhead; HTTP layer has own cap
PROJECT_MAX_FILE_BYTES = 24_000
PROJECT_EXTENSIONS = (
    '.py', '.pyi', '.js', '.mjs', '.cjs', '.jsx', '.ts', '.tsx', '.css',
    '.html', '.htm', '.md', '.txt', '.rst', '.json', '.toml', '.yaml',
    '.yml', '.ini', '.cfg', '.sql', '.xml', '.csv', '.sh', '.bat', '.cmd', '.ps1',
)
PLANNER_NOTICE = ('Общий локальный список, заполненный владельцем вручную. '
                  'Напоминания показываются только при открытом приложении '
                  'без разрешения Кэйры и подтверждения не отправляются в браузерные уведомления. Статусы меняет владелец, '
                  'поручения автоматически не исполняются.')
PROJECT_NOTICE = ('Только явно выбранные текстовые файлы. Содержимое не сохраняется '
                  'и не отправляется в Cloud.ru; команды не запускаются. '
                  'Проверка синтаксиса Python через AST и подсчёт строк — не тест '
                  'исполнения, безопасности или качества проекта.')
_FORBIDDEN_PATH_PART = re.compile(
    r'(^\.|^)(?:git|ssh|aws|gnupg|env)(?:$|[._-])|'
    r'(?:^|[._-])(?:secret[s]?|credential[s]?|private[_-]?key[s]?|api[_-]?key[s]?|password[s]?|token[s]?)(?:$|[._-])', re.I)
_FORBIDDEN_NAMES = {'id_rsa','id_ed25519','id_ecdsa','known_hosts','authorized_keys',
                    'key','keys','key.json','keys.json','key.txt','keys.txt','credentials.json','auth.json','service-account.json',
                    'config/secrets.json','.npmrc','.netrc','.pypirc','local.settings.json'}
_SECRET_CONTENT = re.compile(
    r'-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----|'
    r'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b|\b(?:ghp_|github_pat_|sk-[A-Za-z0-9_-]{16,}|xox[baprs]-)[A-Za-z0-9_-]*|'
    r'(?:^|[,{;])\s*[\"\']?(?:api[_-]?key|access[_-]?token|auth[_-]?token|client[_-]?secret|private[_-]?key|key[_-]?secret|password)'
    r'[\"\']?\s*[:=]\s*(?:[\"\'][^\"\'\r\n]{4,}[\"\']|[A-Za-z0-9_+./=-]{12,})\s*(?:[,;#}]|$)', re.I | re.M
)


def _agent(agent, allowed):
    if not isinstance(agent, str) or agent not in allowed:
        raise ValueError('Инструмент недоступен этому персонажу')


def _id(id):
    if type(id) is not int or not 1 <= id <= 2**63 - 1:
        raise ValueError('Неверный номер задачи')
    return id


def _text(value, label, maximum, allow_empty=False):
    if not isinstance(value, str) or '\0' in value or len(value) > maximum or (not allow_empty and not value.strip()):
        raise ValueError(f'{label}: не более {maximum} символов')
    try:
        value.encode('utf-8')
    except UnicodeError:
        raise ValueError(f'{label}: неверный текст') from None
    return value.strip()


def _due(value):
    if value is not None and (type(value) is not int or not 0 <= value <= MAX_DUE):
        raise ValueError('Срок: UTC-секунды до 2100 года, либо без срока')
    return value


def _priority(value):
    if type(value) is not int or value not in (1, 2, 3):
        raise ValueError('Приоритет: 1 (высокий), 2 (обычный), 3 (низкий)')
    return value


def _deps(value):
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > DEPENDENCY_LIMIT or any(type(v) is not int or not 1 <= v <= 2**63 - 1 for v in value):
        raise ValueError('Зависимости: до 16 номеров задач')
    if len(set(value)) != len(value):
        raise ValueError('Повторяющиеся зависимости')
    return sorted(value)


def _cycle(graph):
    """Detect any cycle without recursive depth risk (max 500 tasks)."""
    todo = {k: set(v) & graph.keys() for k, v in graph.items()}
    ready = [k for k, v in todo.items() if not v]
    while ready:
        k = ready.pop()
        if k not in todo:
            continue
        del todo[k]
        for other, deps in todo.items():
            if k in deps:
                deps.remove(k)
                if not deps:
                    ready.append(other)
    return bool(todo)


def _path(raw):
    if not isinstance(raw, str) or not 1 <= len(raw) <= 240 or '\\' in raw or ':' in raw or any(ord(ch) < 32 or ord(ch) == 127 for ch in raw):
        raise ValueError('Разрешены только относительные пути текстовых файлов')
    parts = raw.split('/')
    if len(parts) > 24 or any(not p or p in ('.', '..') or p.startswith('.') or p.rstrip(' .') != p for p in parts):
        raise ValueError('Скрытые файлы, абсолютные и обходные пути запрещены')
    if any(p.casefold() in _FORBIDDEN_NAMES or _FORBIDDEN_PATH_PART.search(p) for p in parts):
        raise ValueError('Не выбирайте файлы ключей, секретов и учётных данных')
    suffix = PurePosixPath(raw).suffix.casefold()
    if suffix not in PROJECT_EXTENSIONS:
        raise ValueError('Формат файла не поддерживается')
    return raw, suffix


class CourtOperationsMixin(CourtPersonalMixin):
    def init_court_operations(self, c):
        c.executescript('''
            CREATE TABLE IF NOT EXISTS court_local_tasks(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL CHECK(status IN ('open','in_progress','done','cancelled')),
                priority INTEGER NOT NULL CHECK(priority IN (1,2,3)),
                due_at INTEGER, created INTEGER NOT NULL, updated INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS court_local_dependencies(
                task_id INTEGER NOT NULL REFERENCES court_local_tasks(id),
                prerequisite_id INTEGER NOT NULL REFERENCES court_local_tasks(id),
                PRIMARY KEY(task_id,prerequisite_id), CHECK(task_id<>prerequisite_id)
            );
            CREATE INDEX IF NOT EXISTS court_local_due ON court_local_tasks(status,due_at,priority);
            CREATE INDEX IF NOT EXISTS court_local_dep ON court_local_dependencies(prerequisite_id);
            CREATE TABLE IF NOT EXISTS court_diagnostic_cache(
                id INTEGER PRIMARY KEY CHECK(id=1), checked_at INTEGER NOT NULL,
                report TEXT NOT NULL
            );
        ''')
        self._init_personal_operations(c)

    def _local_graph(self, c):
        statuses = dict(c.execute('SELECT id,status FROM court_local_tasks'))
        graph = {id: [] for id in statuses}
        for task, prerequisite in c.execute('SELECT task_id,prerequisite_id FROM court_local_dependencies ORDER BY prerequisite_id'):
            if task in graph:
                graph[task].append(prerequisite)
        return statuses, graph

    def _planner_state(self, agent, include_agenda=True):
        now = int(time.time())
        with self.db() as c:
            statuses, graph = self._local_graph(c)
            tasks = []
            for row in c.execute('SELECT id,title,notes,status,priority,due_at,created,updated FROM court_local_tasks'):
                r = dict(row)
                r['dependencies'] = graph[r['id']]
                pending = r['status'] in ('open', 'in_progress')
                r['blocked'] = pending and any(statuses.get(i) != 'done' for i in r['dependencies'])
                r['overdue'] = pending and r['due_at'] is not None and r['due_at'] < now
                r['reminder_due'] = pending and r['due_at'] is not None and r['due_at'] <= now
                tasks.append(r)
        tasks.sort(key=lambda r: (r['status'] not in ('open', 'in_progress'), not r['reminder_due'],
                                  r['blocked'], r['priority'], r['due_at'] is None,
                                  r['due_at'] if r['due_at'] is not None else MAX_DUE, -r['updated'], -r['id']))
        counts = {s: sum(r['status'] == s for r in tasks) for s in TASK_STATUSES}
        counts.update(overdue=sum(r['overdue'] for r in tasks), blocked=sum(r['blocked'] for r in tasks))
        out = {'agent': agent, 'tasks': tasks, 'counts': counts,
               'reminders': [r for r in tasks if r['reminder_due']], 'now': now, 'notice': PLANNER_NOTICE}
        if agent == 'chancellor':
            out['court'] = self._court_status_metadata()
        if include_agenda:
            out['agenda'] = self.court_calendar(agent)
        return out

    def court_operations_state(self, agent):
        _agent(agent, OPERATION_AGENTS)
        if agent in TASK_AGENTS:
            return self._planner_state(agent)
        if agent == 'guard':
            return {'agent':agent,'permissions':self.court_permission_state(agent),'notice':'Локальные разрешения новых возможностей.'}
        if agent == 'tester':
            return {'agent': agent, 'diagnostics': self.court_diagnostics(),
                    'notice': 'Локальная диагностика при запуске и обновление устаревшего отчёта. Никаких исправлений без владельца.'}
        return {'agent': agent, 'extensions': list(PROJECT_EXTENSIONS),
                'limits': {'files': PROJECT_MAX_FILES, 'bytes': PROJECT_MAX_BYTES,
                           'file_bytes': PROJECT_MAX_FILE_BYTES}, 'notice': PROJECT_NOTICE}

    def court_task_save(self, agent, title, notes='', due_at=None, priority=2, dependencies=None, id=None):
        _agent(agent, TASK_AGENTS)
        title = _text(title, 'Название задачи', 200)
        notes = _text(notes, 'Заметка', 2000, True)
        due_at, priority, dependencies = _due(due_at), _priority(priority), _deps(dependencies)
        now = int(time.time())
        with self.lock, self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            statuses, graph = self._local_graph(c)
            if any(i not in statuses for i in dependencies):
                raise ValueError('Зависимость не найдена в локальном списке')
            if id is None:
                if len(statuses) >= TASK_LIMIT:
                    raise ValueError('Лимит задач: 500. Удалите ненужные записи')
                id = c.execute('''INSERT INTO court_local_tasks(title,notes,status,priority,due_at,created,updated)
                        VALUES(?,?,'open',?,?,?,?)''', (title, notes, priority, due_at, now, now)).lastrowid
                statuses[id] = 'open'
            else:
                _id(id)
                if id not in statuses:
                    raise ValueError('Задача не найдена')
            graph[id] = dependencies
            if id in dependencies or _cycle(graph):
                raise ValueError('Циклическая зависимость задач')
            if statuses[id] in ('in_progress','done') and any(statuses[i] != 'done' for i in dependencies):
                raise ValueError('Сначала завершите зависимости или верните задачу в открытые')
            c.execute('UPDATE court_local_tasks SET title=?,notes=?,priority=?,due_at=?,updated=? WHERE id=?',
                      (title, notes, priority, due_at, now, id))
            c.execute('DELETE FROM court_local_dependencies WHERE task_id=?', (id,))
            c.executemany('INSERT INTO court_local_dependencies(task_id,prerequisite_id) VALUES(?,?)',
                          ((id, p) for p in dependencies))
            c.execute('DELETE FROM court_diagnostic_cache')
        return self._planner_state(agent)

    def court_task_status(self, agent, id, status):
        _agent(agent, TASK_AGENTS); _id(id)
        if not isinstance(status, str) or status not in TASK_STATUSES:
            raise ValueError('Неверный статус задачи')
        with self.lock, self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            statuses, graph = self._local_graph(c)
            if id not in statuses:
                raise ValueError('Задача не найдена')
            if status in ('in_progress','done') and any(statuses.get(p) != 'done' for p in graph[id]):
                raise ValueError('Сначала завершите зависимости')
            if status != 'done' and any(id in deps and statuses[t] in ('in_progress','done') for t, deps in graph.items()):
                raise ValueError('Сначала верните зависящие начатые или выполненные задачи в открытые')
            if status != statuses[id]:
                c.execute('UPDATE court_local_tasks SET status=?,updated=? WHERE id=?', (status, int(time.time()), id))
                c.execute('DELETE FROM court_diagnostic_cache')
        return self._planner_state(agent)

    def court_task_delete(self, agent, id):
        _agent(agent, TASK_AGENTS); _id(id)
        with self.lock, self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            if c.execute('SELECT 1 FROM court_local_dependencies WHERE prerequisite_id=? LIMIT 1', (id,)).fetchone():
                raise ValueError('Другие задачи зависят от этой записи. Сначала измените зависимости')
            c.execute('DELETE FROM court_local_dependencies WHERE task_id=?', (id,))
            c.execute('DELETE FROM court_notification_confirmed WHERE task_id=?',(id,))
            if c.execute('DELETE FROM court_local_tasks WHERE id=?', (id,)).rowcount != 1:
                raise ValueError('Задача не найдена')
            c.execute('DELETE FROM court_diagnostic_cache')
        return self._planner_state(agent)

    def court_project_analyze(self, files):
        self.court_require_permission('project_analysis')
        if not isinstance(files, list) or not 1 <= len(files) <= PROJECT_MAX_FILES:
            raise ValueError('Выберите от одного до двадцати текстовых файлов')
        staged, seen, total = [], set(), 0
        for record in files:
            if not isinstance(record, dict) or set(record) != {'path', 'text'}:
                raise ValueError('Файл должен содержать только относительный путь и текст')
            path, extension = _path(record['path'])
            normalized = path.casefold()
            if normalized in seen:
                raise ValueError('Одинаковые пути выбранных файлов')
            seen.add(normalized)
            text = record['text']
            if not isinstance(text, str) or '\0' in text or len(text) > PROJECT_MAX_FILE_BYTES:
                raise ValueError('Поддерживается только текст ограниченного размера')
            try:
                data = text.encode('utf-8')
                total += len(path.encode('utf-8')) + len(data)
            except UnicodeError:
                raise ValueError('Файл содержит неверный Unicode') from None
            if len(data) > PROJECT_MAX_FILE_BYTES or total > PROJECT_MAX_BYTES:
                raise ValueError('Превышен допустимый размер выбранных файлов')
            if _SECRET_CONTENT.search(text):
                raise ValueError('В выбранном тексте обнаружен возможный секрет. Уберите его перед анализом')
            staged.append((path, extension, text, data))
        out = []
        for path, extension, text, data in staged:
            diagnostics = []
            if extension in ('.py', '.pyi'):
                try:
                    ast.parse(text, mode='exec')  # parses, never executes
                except SyntaxError as e:
                    # No source fragments or exception strings in the report.
                    diagnostics.append({'kind': 'syntax_error', 'line': e.lineno or 0,
                                        'message': 'Парсер Python обнаружил синтаксическую ошибку'})
                except (ValueError, RecursionError, MemoryError):
                    diagnostics.append({'kind': 'inconclusive', 'line': 0,
                                        'message': 'Парсер не смог завершить анализ; корректность неизвестна'})
            out.append({'path': path, 'extension': extension, 'bytes': len(data),
                        'lines': len(text.splitlines()), 'sha256': hashlib.sha256(data).hexdigest(),
                        'diagnostics': diagnostics})
        totals = {'files': len(out), 'bytes': sum(r['bytes'] for r in out),
                  'lines': sum(r['lines'] for r in out),
                  'diagnostics': sum(len(r['diagnostics']) for r in out),
                  'python_files': sum(r['extension'] in ('.py','.pyi') for r in out)}
        return {'files': out, 'totals': totals, 'notice': PROJECT_NOTICE}

    def _planner_diagnostic_checks(self):
        def check(key, label, count):
            return {'key': key, 'label': label, 'count': count, 'status': 'ok' if not count else 'warning',
                    'verdict': 'PASS' if not count else 'FAIL'}
        with self.db() as c:
            statuses, graph = self._local_graph(c)
            orphan = c.execute('''SELECT COUNT(*) FROM court_local_dependencies d
                LEFT JOIN court_local_tasks a ON a.id=d.task_id LEFT JOIN court_local_tasks b ON b.id=d.prerequisite_id
                WHERE a.id IS NULL OR b.id IS NULL''').fetchone()[0]
            stalled = sum(statuses[t] in ('in_progress','done') and any(statuses.get(d) != 'done' for d in deps)
                          for t, deps in graph.items())
            invalid_due = c.execute('''SELECT COUNT(*) FROM court_local_tasks WHERE due_at IS NOT NULL AND
                       (typeof(due_at)<>'integer' OR due_at<0 OR due_at>?)''', (MAX_DUE,)).fetchone()[0]
            return [check('planner_dangling','Зависимость без локальной задачи',orphan),
                    check('planner_cycle','Цикл в зависимостях',int(_cycle(graph))),
                    check('planner_blocked_state','Начатая или выполненная задача с невыполненной зависимостью',stalled),
                    check('planner_invalid_due','Неверное время напоминания',invalid_due)]

    def _deep_operation_checks(self):
        checks=[]
        def add(key,label,count):
            checks.append({'key':key,'label':label,'count':int(count),'status':'warning' if count else 'ok',
                           'verdict':'FAIL' if count else 'PASS'})
        with self.db() as c:
            until=time.monotonic()+2
            c.set_progress_handler(lambda: int(time.monotonic()>until),1000)
            try:
                queries=(
                    ('clock_orphan','Время без запроса', '''SELECT COUNT(*) FROM court_request_clock k LEFT JOIN requests r ON r.id=k.request_id WHERE r.id IS NULL'''),
                    ('clock_order','Некорректная последовательность времени запроса', '''SELECT COUNT(*) FROM court_request_clock WHERE (created IS NOT NULL AND completed_at IS NOT NULL AND completed_at<created) OR created<0 OR completed_at<0'''),
                    ('shared_scope_orphan','Область доступа без публикации', '''SELECT COUNT(*) FROM shared_lesson_scopes sc LEFT JOIN shared_lessons s ON s.id=sc.share_id WHERE s.id IS NULL'''),
                    ('shared_scope_empty','Активная публикация без адресатов', '''SELECT COUNT(*) FROM shared_lessons s WHERE s.revoked IS NULL AND NOT EXISTS(SELECT 1 FROM shared_lesson_scopes sc WHERE sc.share_id=s.id)'''),
                    ('adopted_orphan','Заимствованный урок без публикации', '''SELECT COUNT(*) FROM adopted_lessons a LEFT JOIN shared_lessons s ON s.id=a.share_id WHERE s.id IS NULL'''),
                    ('evaluation_orphan','Активная оценка без завершённого запроса персонажа', '''SELECT COUNT(*) FROM court_request_evaluations e LEFT JOIN requests r ON r.id=e.request_id AND r.agent=e.agent AND r.status='complete' WHERE e.revoked IS NULL AND r.id IS NULL'''),
                    ('benchmark_version_orphan','Версия контрольной задачи без задачи', '''SELECT COUNT(*) FROM court_benchmark_versions v LEFT JOIN court_benchmarks b ON b.id=v.benchmark_id WHERE b.id IS NULL'''),
                    ('benchmark_rating_orphan','Активная оценка без версии контрольной задачи', '''SELECT COUNT(*) FROM court_benchmark_ratings r LEFT JOIN court_benchmark_versions v ON v.benchmark_id=r.benchmark_id AND v.version=r.version WHERE r.revoked IS NULL AND v.benchmark_id IS NULL'''),
                    ('fact_version_orphan','Версия факта без записи библиотеки', '''SELECT COUNT(*) FROM court_fact_versions v LEFT JOIN court_fact_library f ON f.id=v.fact_id WHERE f.id IS NULL'''),
                    ('task_time_order','Некорректные даты создания и изменения задачи', '''SELECT COUNT(*) FROM court_local_tasks WHERE created<0 OR updated<created OR typeof(created)<>'integer' OR typeof(updated)<>'integer' ''' ),
                    ('notify_orphan','Подтверждённое уведомление без задачи', '''SELECT COUNT(*) FROM court_notification_confirmed n LEFT JOIN court_local_tasks t ON t.id=n.task_id WHERE t.id IS NULL'''),
                )
                for key,label,query in queries:
                    add(key,label,c.execute(query).fetchone()[0])
                marks=','.join('?'*len(KERNELS))
                add('profile_unknown_agent','Профиль неизвестного персонажа',c.execute(
                    f'SELECT COUNT(*) FROM court_agent_profiles WHERE agent NOT IN ({marks})',tuple(KERNELS)).fetchone()[0])
                add('share_scope_unknown_agent','Область доступа неизвестного персонажа',c.execute(
                    f'SELECT COUNT(*) FROM shared_lesson_scopes WHERE agent NOT IN ({marks})',tuple(KERNELS)).fetchone()[0])
                marks=','.join('?'*len(CAPABILITIES))
                add('permission_unknown','Разрешение неизвестной возможности',c.execute(
                    f'SELECT COUNT(*) FROM court_permissions WHERE capability NOT IN ({marks}) OR allowed NOT IN(0,1)',tuple(CAPABILITIES)).fetchone()[0])
                add('permission_revision','Отсутствует корректная ревизия разрешений',int(c.execute(
                    "SELECT COUNT(*) FROM court_permission_revision WHERE id=1 AND revision>=0 AND typeof(revision)='integer'").fetchone()[0]!=1))
            finally:
                c.set_progress_handler(None,0)
        return checks

    def court_diagnostics(self, refresh=False):
        if type(refresh) is not bool:
            raise ValueError('Неверный режим диагностики')
        # Lock prevents concurrent dashboard reads starting overlapping checks.
        with self.lock:
            now = int(time.time())
            with self.db() as c:
                row = c.execute('SELECT checked_at,report FROM court_diagnostic_cache WHERE id=1').fetchone()
            if row is not None and not refresh and type(row['checked_at']) is int and 0 <= now - row['checked_at'] < DIAGNOSTIC_TTL:
                try:
                    result = json.loads(row['report'])
                    if isinstance(result, dict) and isinstance(result.get('checks'), list) and result.get('verdict') in ('PASS','FAIL','INCONCLUSIVE'):
                        return {**result, 'checked_at': row['checked_at'], 'cached': True}
                except (ValueError, TypeError):
                    pass
            base = self._database_diagnostics()
            try:
                extra = self._planner_diagnostic_checks() + self._deep_operation_checks()
                checks = base['checks'] + extra
                if base['verdict'] == 'INCONCLUSIVE':
                    status, verdict = 'inconclusive', 'INCONCLUSIVE'
                elif any(x['count'] for x in checks):
                    status, verdict = 'warning', 'FAIL'
                else:
                    status, verdict = 'ok', 'PASS'
                result = {'checks': checks, 'status': status, 'verdict': verdict,
                          'limitations': base['limitations'] + ' Периодическое обновление отчёта — только при обращении в открытом приложении.'}
            except sqlite3.DatabaseError:
                result = {'checks': base.get('checks', []), 'status': 'inconclusive', 'verdict': 'INCONCLUSIVE',
                          'limitations': 'Локальная проверка не завершена. Исправления и внешние вызовы не выполнялись.'}
            checked_at = int(time.time())
            try:
                with self.db() as c:
                    c.execute('INSERT OR REPLACE INTO court_diagnostic_cache(id,checked_at,report) VALUES(1,?,?)',
                              (checked_at, json.dumps(result, ensure_ascii=False)))
            except sqlite3.DatabaseError:
                # Preserve actual failed/partial check result even if cache write fails.
                result['limitations'] += ' Не удалось сохранить отчёт.'
            return {**result, 'checked_at': checked_at, 'cached': False}
