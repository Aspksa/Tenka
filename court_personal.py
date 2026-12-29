"""Finite local agenda, scoped consent and exact notification previews."""
from __future__ import annotations

from datetime import datetime, date as Date, timedelta, timezone
import secrets
import time

# Only genuinely new operations need a positive grant. Existing manual tasks,
# ordinary chat, and explicitly confirmed Cloud.ru sends retain their workflow.
CAPABILITIES = {
    'project_analysis': ('Анализ файлов проекта', 'Разрешать статический разбор явно выбранных файлов. Содержимое не отправляется в сеть.'),
    'public_web_search': ('Публичный интернет-поиск', 'Разрешать явный поиск и чтение публичных страниц. Уже запущенные операции не отменяются.'),
    'browser_reminders': ('Уведомления браузера', 'Показывать название наступившей задачи через браузер после точного подтверждения. Без гарантии при закрытой странице.'),
}
PERMISSION_DEFAULTS = {'project_analysis': True, 'public_web_search': True, 'browser_reminders': False}
PERMISSION_NOTICE = ('Новые уведомления выключены по умолчанию. Существующие инструменты остаются доступными, пока владелец их не отключит. '
                     'Они не дают доступа к файлам, сети, ключам или чужим чатам. '
                     'Отключение немедленно отменяет ранее подготовленные разрешения.')
NOTIFY_NOTICE = ('Уведомление возможно только в открытом приложении, при поддержке браузером '
                 'и явно выданном браузерном разрешении. При закрытом браузере, отключённом ПК '
                 'или блокировке уведомлений доставка не гарантируется. Отметка подтверждения '
                 'не означает, что ОС показала уведомление.')
CALENDAR_NOTICE = ('Локальное расписание: дни рассчитываются по выбранному смещению UTC. '
                   'Сроки хранятся в UTC. Это не внешняя синхронизация календаря.')


def _guard(agent):
    if agent != 'guard':
        raise ValueError('Разрешения настраиваются только в палате Кэйры')


def _planner_agent(agent):
    if agent not in ('maid','chancellor'):
        raise ValueError('Личный календарь доступен Мирай и Сакуре')


class CourtPersonalMixin:
    def _init_personal_operations(self, c):
        c.executescript('''
            CREATE TABLE IF NOT EXISTS court_permission_revision (
                id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL CHECK(revision>=0)
            );
            INSERT OR IGNORE INTO court_permission_revision(id,revision) VALUES(1,0);
            CREATE TABLE IF NOT EXISTS court_permissions (
                capability TEXT PRIMARY KEY, allowed INTEGER NOT NULL CHECK(allowed IN(0,1)),
                updated INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS court_notification_confirmed (
                task_id INTEGER NOT NULL, due_at INTEGER NOT NULL, updated INTEGER NOT NULL,
                confirmed_at INTEGER NOT NULL,
                PRIMARY KEY(task_id,due_at,updated)
            );
        ''')
        self._court_notification_previews = {}

    def _permission_revision(self, c):
        return c.execute('SELECT revision FROM court_permission_revision WHERE id=1').fetchone()[0]

    def court_permission_revision(self):
        with self.db() as c:
            return self._permission_revision(c)

    def _require_permission(self, c, capability):
        if not isinstance(capability,str) or capability not in CAPABILITIES:
            raise ValueError('Неизвестная возможность')
        row = c.execute('SELECT allowed FROM court_permissions WHERE capability=?',(capability,)).fetchone()
        if (row[0] == 1 if row is not None else PERMISSION_DEFAULTS[capability]) is not True:
            raise ValueError('Возможность не разрешена. Настройте её в палате Кэйры')

    def court_require_permission(self, capability):
        with self.lock, self.db() as c:
            self._require_permission(c, capability)
            return self._permission_revision(c)

    def court_permission_state(self, agent='guard'):
        _guard(agent)
        with self.db() as c:
            rows = dict(c.execute('SELECT capability,allowed FROM court_permissions'))
            revision = self._permission_revision(c)
        return {'agent':agent,'revision':revision,'capabilities':[
            {'id':id,'label':label,'allowed':rows[id]==1 if id in rows else PERMISSION_DEFAULTS[id],'notice':notice}
            for id,(label,notice) in CAPABILITIES.items()], 'notice':PERMISSION_NOTICE}

    def court_permission_set(self, agent, capability, allowed):
        _guard(agent)
        if not isinstance(capability,str) or capability not in CAPABILITIES or type(allowed) is not bool:
            raise ValueError('Неверное разрешение')
        with self.lock, self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute('SELECT allowed FROM court_permissions WHERE capability=?',(capability,)).fetchone()
            if (row[0]==1 if row is not None else PERMISSION_DEFAULTS[capability]) != allowed:
                c.execute('INSERT OR REPLACE INTO court_permissions VALUES(?,?,?)',(capability,int(allowed),int(time.time())))
                c.execute('UPDATE court_permission_revision SET revision=revision+1 WHERE id=1')
                c.execute('DELETE FROM court_diagnostic_cache')
                self._court_notification_previews.clear()
        return self.court_permission_state(agent)

    def court_calendar(self, agent, date=None, offset_minutes=0):
        _planner_agent(agent)
        if type(offset_minutes) is not int or not -840 <= offset_minutes <= 840:
            raise ValueError('Смещение UTC должно быть от −14:00 до +14:00')
        tz=timezone(timedelta(minutes=offset_minutes))
        today=datetime.now(tz).date()
        if date is None:
            selected=today
        elif isinstance(date,str) and len(date)==10:
            try: selected=Date.fromisoformat(date)
            except ValueError: raise ValueError('Дата: ГГГГ-ММ-ДД') from None
            if selected.isoformat()!=date:
                raise ValueError('Дата: ГГГГ-ММ-ДД')
        else:
            raise ValueError('Дата: ГГГГ-ММ-ДД')
        if not 1970 <= selected.year < 2100:
            raise ValueError('Поддерживаются даты с 1970 до 2099 года')
        begin=selected-timedelta(days=selected.weekday())
        days=[begin+timedelta(days=i) for i in range(7)]
        state=self._planner_state(agent, include_agenda=False)
        active=[r for r in state['tasks'] if r['status'] in ('open','in_progress')]
        def day(r):
            return datetime.fromtimestamp(r['due_at'],tz).date() if r['due_at'] is not None else None
        return {'date':selected.isoformat(),'week_start':begin.isoformat(),'week_end':days[-1].isoformat(),
                'days':[{'date':d.isoformat(),'tasks':[r for r in state['tasks'] if day(r)==d]} for d in days],
                'today':[r for r in active if day(r)==today],
                'overdue':[r for r in active if r['overdue']],
                'undated':[r for r in active if r['due_at'] is None],
                'priorities':sorted((r for r in active if not r['blocked']),key=lambda r:(r['priority'], r['due_at'] is None,r['due_at'] or 0,r['id']))[:10],
                'notice':CALENDAR_NOTICE}

    def _notification_items(self,c,now):
        rows=c.execute('''SELECT t.id,t.title,t.due_at,t.updated FROM court_local_tasks t
            LEFT JOIN court_notification_confirmed n ON n.task_id=t.id AND n.due_at=t.due_at AND n.updated=t.updated
            WHERE t.status IN ('open','in_progress') AND t.due_at IS NOT NULL AND t.due_at<=? AND n.task_id IS NULL
            ORDER BY t.priority,t.due_at,t.id LIMIT 30''',(now,))
        return [dict(r) for r in rows]

    def court_notification_preview(self, agent='maid'):
        _planner_agent(agent)
        with self.lock,self.db() as c:
            self._require_permission(c,'browser_reminders')
            now=int(time.time())
            revision=self._permission_revision(c)
            items=self._notification_items(c,now)
            token=secrets.token_urlsafe(24)
            self._court_notification_previews={k:v for k,v in self._court_notification_previews.items() if v['expires_at']>now}
            if len(self._court_notification_previews)>=20:
                self._court_notification_previews.pop(next(iter(self._court_notification_previews)))
            self._court_notification_previews[token]={'agent':agent,'items':items,'revision':revision,'expires_at':now+120}
            return {'token':token,'items':[{k:v for k,v in r.items() if k!='updated'} for r in items],
                    'revision':revision,'expires_at':now+120,'notice':NOTIFY_NOTICE}

    def court_notification_confirm(self, agent, token):
        _planner_agent(agent)
        if not isinstance(token,str) or not 1<=len(token)<=100:
            raise ValueError('Неверный предпросмотр уведомлений')
        with self.lock,self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            self._require_permission(c,'browser_reminders')
            now=int(time.time())
            p=self._court_notification_previews.pop(token,None)
            if not p or p['agent']!=agent or p['expires_at']<=now or p['revision']!=self._permission_revision(c):
                raise ValueError('Подготовьте новый предпросмотр уведомлений')
            if p['items']!=self._notification_items(c,now):
                raise ValueError('Список наступивших задач изменился. Подготовьте новый предпросмотр')
            c.executemany('INSERT INTO court_notification_confirmed VALUES(?,?,?,?)',
                          [(r['id'],r['due_at'],r['updated'],now) for r in p['items']])
            return {'items':[{k:v for k,v in r.items() if k!='updated'} for r in p['items']],
                    'notice':NOTIFY_NOTICE}
