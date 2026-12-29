"""Local, provenance-preserving knowledge, retrieval and confirmed learning.

This module never calls a model or network. A personal lesson becomes visible to
other agents only after an explicit share; editing/deleting its source revokes
that publication. The owner chooses separately which retrieval results may be
sent outside the local application.
"""
from __future__ import annotations

from collections import Counter
import heapq
import re
import time
import unicodedata

from core import KERNELS, kernel

_STOP = frozenset('и в во на не что это как к по с со у за из для о об от а но или же ты мы я он она они вы мне ему её его их про где кто какой какая какие быть был была есть ли то там тут который которой которые чтобы так чем чем-то над под такой однако the and is of to in a an for with on or be this that you it'.split())
_TOKEN = re.compile(r'[^\W_]+(?:[-_][^\W_]+)*', re.UNICODE)
_RU_SUFFIX = ('иями','ями','ами','ией','ием','ого','ему','ому','ыми','ими','иях','иях','ах','ях','ия','ии','ию','ей','ой','ам','ям','ом','ем','ов','ев','ы','и','а','я','у','ю','е','о')
_MAX_DOCUMENT_CHARS = 24000
_MAX_RESULTS = 12
_MAX_CONTEXT = 12000


def _clean(value, label, maximum):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= maximum or '\0' in value:
        raise ValueError(f'{label}: от 1 до {maximum} символов')
    return value.strip()


def _id(value):
    if type(value) is not int or not 1 <= value <= 2**63 - 1:
        raise ValueError('Неверный номер записи')
    return value


def _words(value):
    normalized = unicodedata.normalize('NFKC', value).casefold().replace('ё','е')
    return [w for w in _TOKEN.findall(normalized) if len(w) >= 2 and w not in _STOP]


def _stem(word):
    if len(word) >= 5 and all('а' <= ch <= 'я' for ch in word):
        for suffix in _RU_SUFFIX:
            if word.endswith(suffix) and len(word)-len(suffix) >= 4:
                return word[:-len(suffix)]
    return word


def _score(query, candidate):
    # Conservative lexical RAG: unique exact terms and Russian inflections;
    # no fabricated semantic similarity, no result on an unrelated query.
    candidates = set(_words(candidate))
    stems = {_stem(w) for w in candidates}
    exact = sum(w in candidates for w in query)
    relaxed = sum(w not in candidates and _stem(w) in stems for w in query)
    return round((4 * exact + 2 * relaxed) / len(query), 4) if query else 0


_ACTIVE = ''' FROM shared_lessons s
JOIN lessons l ON l.id=s.lesson_id AND l.agent=s.agent
 AND l.request_id=s.request_id AND l.outcome=s.outcome AND l.text=s.text
JOIN requests r ON r.id=l.request_id AND r.agent=l.agent AND r.status='complete'
WHERE s.revoked IS NULL'''
_SHARE_FIELDS = 's.id,s.agent,s.lesson_id,s.request_id,s.outcome,s.text,s.created'


class KnowledgeMixin:
    def init_knowledge(self, c):
        """Called in App initialization once original SQLite tables exist."""
        c.executescript('''
        CREATE TABLE IF NOT EXISTS shared_lessons(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            agent TEXT NOT NULL,lesson_id INTEGER NOT NULL,request_id TEXT NOT NULL,
            outcome TEXT NOT NULL CHECK(outcome IN ('helped','failed')),
            text TEXT NOT NULL,created INTEGER NOT NULL,revoked INTEGER
        );
        CREATE UNIQUE INDEX IF NOT EXISTS shared_live_lesson
            ON shared_lessons(lesson_id) WHERE revoked IS NULL;
        CREATE TABLE IF NOT EXISTS adopted_lessons(
            agent TEXT NOT NULL,share_id INTEGER NOT NULL,created INTEGER NOT NULL,
            PRIMARY KEY(agent,share_id)
        );
        CREATE TABLE IF NOT EXISTS knowledge_documents(
            id INTEGER PRIMARY KEY AUTOINCREMENT,agent TEXT NOT NULL,title TEXT NOT NULL,
            chars INTEGER NOT NULL,created INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS knowledge_chunks(
            id INTEGER PRIMARY KEY AUTOINCREMENT,document_id INTEGER NOT NULL,
            ordinal INTEGER NOT NULL,text TEXT NOT NULL,UNIQUE(document_id,ordinal)
        );
        CREATE INDEX IF NOT EXISTS knowledge_docs_agent ON knowledge_documents(agent,id);
        CREATE INDEX IF NOT EXISTS knowledge_mem_agent ON memory(agent,id);
        CREATE INDEX IF NOT EXISTS knowledge_requests_agent_status ON requests(agent,status);
        CREATE TRIGGER IF NOT EXISTS revoke_edited_lesson AFTER UPDATE ON lessons
        WHEN OLD.agent<>NEW.agent OR OLD.request_id<>NEW.request_id OR OLD.outcome<>NEW.outcome OR OLD.text<>NEW.text OR OLD.id<>NEW.id
        BEGIN
            UPDATE shared_lessons SET revoked=CAST(strftime('%s','now') AS INTEGER)
            WHERE lesson_id=OLD.id AND revoked IS NULL;
        END;
        CREATE TRIGGER IF NOT EXISTS revoke_deleted_lesson AFTER DELETE ON lessons
        BEGIN
            UPDATE shared_lessons SET revoked=CAST(strftime('%s','now') AS INTEGER)
            WHERE lesson_id=OLD.id AND revoked IS NULL;
        END;
        CREATE TRIGGER IF NOT EXISTS revoke_unconfirmed_request AFTER UPDATE OF status ON requests
        WHEN OLD.status='complete' AND NEW.status<>'complete'
        BEGIN
            UPDATE shared_lessons SET revoked=CAST(strftime('%s','now') AS INTEGER)
            WHERE request_id=OLD.id AND agent=OLD.agent AND revoked IS NULL;
        END;
        CREATE TRIGGER IF NOT EXISTS revoke_deleted_request AFTER DELETE ON requests
        BEGIN
            UPDATE shared_lessons SET revoked=CAST(strftime('%s','now') AS INTEGER)
            WHERE request_id=OLD.id AND agent=OLD.agent AND revoked IS NULL;
        END;
        CREATE TRIGGER IF NOT EXISTS delete_knowledge_chunks AFTER DELETE ON knowledge_documents
        BEGIN DELETE FROM knowledge_chunks WHERE document_id=OLD.id; END;
        ''')

    def shared_library(self):
        """Explicitly approved, still-current shared lessons only."""
        with self.db() as c:
            return [dict(row) for row in c.execute('SELECT '+_SHARE_FIELDS+_ACTIVE+' ORDER BY s.id DESC')]

    def share_lesson(self, agent, id):
        kernel(agent); _id(id)
        with self.db() as c:
            # Write reservation prevents racing an edit with explicit publication.
            c.execute('BEGIN IMMEDIATE')
            lesson = c.execute('''SELECT l.* FROM lessons l JOIN requests r ON r.id=l.request_id
                    AND r.agent=l.agent AND r.status='complete' WHERE l.agent=? AND l.id=?''',(agent,id)).fetchone()
            if lesson is None:
                raise ValueError('Нужен подтверждённый урок завершённой задачи этого персонажа')
            live = c.execute('SELECT 1'+_ACTIVE+' AND s.lesson_id=?',(id,)).fetchone()
            if not live:
                # Defensive migration guard if an old database contained an invalid live row.
                c.execute('UPDATE shared_lessons SET revoked=? WHERE lesson_id=? AND revoked IS NULL',(int(time.time()),id))
                c.execute('INSERT INTO shared_lessons(agent,lesson_id,request_id,outcome,text,created) VALUES(?,?,?,?,?,?)',
                          (agent,id,lesson['request_id'],lesson['outcome'],lesson['text'],int(time.time())))
        return self.shared_library()

    def revoke_shared(self, id):
        _id(id)
        with self.db() as c:
            if c.execute('UPDATE shared_lessons SET revoked=? WHERE id=? AND revoked IS NULL',(int(time.time()),id)).rowcount != 1:
                raise ValueError('Опубликованный урок не найден')
        return self.shared_library()

    def adopt_shared(self, agent, id):
        """Accept a named publication as a skill without copying its private source."""
        kernel(agent); _id(id)
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            shared = c.execute('SELECT s.agent'+_ACTIVE+' AND s.id=?',(id,)).fetchone()
            if shared is None or shared['agent']==agent:
                raise ValueError('Выберите действующий урок другого персонажа')
            c.execute('INSERT OR IGNORE INTO adopted_lessons(agent,share_id,created) VALUES(?,?,?)',(agent,id,int(time.time())))
        return self.growth_summary(agent)

    def unadopt_shared(self, agent, id):
        kernel(agent); _id(id)
        with self.db() as c:
            if c.execute('DELETE FROM adopted_lessons WHERE agent=? AND share_id=?',(agent,id)).rowcount != 1:
                raise ValueError('Освоенный навык не найден')
        return self.growth_summary(agent)

    def list_documents(self, agent):
        kernel(agent)
        with self.db() as c:
            rows=c.execute('''SELECT d.id,d.agent,d.title,d.chars,d.created,
                (SELECT COUNT(*) FROM knowledge_chunks k WHERE k.document_id=d.id) AS chunks
                FROM knowledge_documents d WHERE d.agent=? ORDER BY d.id DESC''',(agent,))
            return [dict(row) for row in rows]

    def import_document(self, agent, title, text):
        """Import user-supplied text locally, not a path or untrusted URL."""
        kernel(agent); title=_clean(title,'Название',200); text=_clean(text,'Текст документа',_MAX_DOCUMENT_CHARS)
        chunks=[]; start=0
        while start < len(text):
            end=min(start+1400,len(text))
            if end < len(text):
                boundary=max(text.rfind(' ',start+800,end),text.rfind('\n',start+800,end))
                if boundary > start: end=boundary
            chunk=text[start:end].strip()
            if chunk: chunks.append(chunk)
            if end==len(text): break
            next_start=max(end-120,start+1)
            # Align the overlap with words rather than splitting them mid-token.
            boundary=text.find(' ',next_start,end)
            start=boundary+1 if boundary>=next_start else end
        with self.db() as c:
            cur=c.execute('INSERT INTO knowledge_documents(agent,title,chars,created) VALUES(?,?,?,?)',(agent,title,len(text),int(time.time())))
            id=cur.lastrowid
            c.executemany('INSERT INTO knowledge_chunks(document_id,ordinal,text) VALUES(?,?,?)',((id,i,chunk) for i,chunk in enumerate(chunks)))
        return {'id':id,'agent':agent,'title':title,'chars':len(text),'chunks':len(chunks)}

    def delete_document(self, agent, id):
        kernel(agent); _id(id)
        with self.db() as c:
            if c.execute('DELETE FROM knowledge_documents WHERE agent=? AND id=?',(agent,id)).rowcount != 1:
                raise ValueError('Документ не найден')
        return self.list_documents(agent)

    def retrieve_knowledge(self, agent, question):
        """Read-only lexical retrieval: own private records and active shared lessons."""
        kernel(agent); question=_clean(question,'Запрос',8000)
        query=set(_words(question))
        # Cap unique query terms deterministically, avoiding unbounded work on long text.
        query=set(sorted(query)[:100])
        counts=Counter(memory=0,lessons=0,shared=0,documents=0)
        best=[]; seq=0
        with self.db() as c:
            if query:
                sources=[
                    ('memory',c.execute('SELECT id AS source_id,agent,text FROM memory WHERE agent=?',(agent,))),
                    ('lessons',c.execute('''SELECT l.id AS source_id,l.agent,l.text,l.outcome,l.request_id FROM lessons l
                        JOIN requests r ON r.id=l.request_id AND r.agent=l.agent AND r.status='complete' WHERE l.agent=?''',(agent,))),
                    ('shared',c.execute('SELECT s.id AS source_id,s.agent,s.text,s.outcome,s.request_id,s.lesson_id'+_ACTIVE+' AND s.agent<>?',(agent,))),
                    ('documents',c.execute('''SELECT k.id AS source_id,d.agent,k.text,d.title,d.id AS document_id,k.ordinal
                        FROM knowledge_chunks k JOIN knowledge_documents d ON d.id=k.document_id WHERE d.agent=?''',(agent,)))
                ]
                for source,cursor in sources:
                    for row in cursor:
                        record=dict(row)
                        score=_score(query,record['text']+' '+record.get('title',''))
                        if not score: continue
                        counts[source]+=1
                        seq+=1
                        record.update(source=source,score=score)
                        item=(score,record['source_id'],seq,record)
                        if len(best)<_MAX_RESULTS: heapq.heappush(best,item)
                        elif item[:3]>best[0][:3]: heapq.heapreplace(best,item)
        results=[]; used=0
        for _,_,_,record in sorted(best,reverse=True):
            length=len(record['text'])+len(record.get('title',''))
            if used+length>_MAX_CONTEXT: continue
            used+=length; results.append(record)
        return {'agent':agent,'question':question,'results':results,'counts':dict(counts)}

    def growth_summary(self, agent):
        kernel(agent)
        with self.db() as c:
            completed=c.execute("SELECT COUNT(*) FROM requests WHERE agent=? AND status='complete'",(agent,)).fetchone()[0]
            outcomes=dict(c.execute('''SELECT l.outcome,COUNT(*) FROM lessons l JOIN requests r
                       ON r.id=l.request_id AND r.agent=l.agent AND r.status='complete' WHERE l.agent=? GROUP BY l.outcome''',(agent,)))
            shared=c.execute('SELECT COUNT(*)'+_ACTIVE+' AND s.agent=?',(agent,)).fetchone()[0]
            received=c.execute('SELECT COUNT(*)'+_ACTIVE+' AND EXISTS(SELECT 1 FROM adopted_lessons a WHERE a.share_id=s.id AND a.agent=?)',(agent,)).fetchone()[0]
            available=c.execute('SELECT COUNT(*)'+_ACTIVE+' AND s.agent<>?',(agent,)).fetchone()[0]
            documents=c.execute('SELECT COUNT(*) FROM knowledge_documents WHERE agent=?',(agent,)).fetchone()[0]
        return {'agent':agent,'completed':completed,'confirmed':sum(outcomes.values()),'helped':outcomes.get('helped',0),
                'failed':outcomes.get('failed',0),'shared':shared,'received':received,'available':available,'documents':documents}

    def knowledge_graph(self):
        """Bounded real graph; every edge has a local provenance record."""
        nodes=[]; links=[]; seen=set(); edge_seen=set()
        def node(id,kind,agent,label):
            if id not in seen:
                seen.add(id); nodes.append({'id':id,'kind':kind,'agent':agent,'label':label})
            return id
        def link(source,target,kind):
            key=(source,target,kind)
            if key not in edge_seen:
                edge_seen.add(key);links.append({'source':source,'target':target,'kind':kind})
        with self.db() as c:
            for agent,k in KERNELS.items():
                owner=node('agent:'+agent,'agent',agent,k['name'])
                for r in c.execute('SELECT id,text FROM memory WHERE agent=? ORDER BY id DESC LIMIT 16',(agent,)):
                    link(owner,node('memory:'+str(r['id']),'memory',agent,r['text'][:80]),'remembers')
                for r in c.execute('''SELECT l.id,l.text,l.request_id FROM lessons l JOIN requests r ON r.id=l.request_id
                                      AND r.agent=l.agent AND r.status='complete' WHERE l.agent=? ORDER BY l.id DESC LIMIT 16''',(agent,)):
                    lesson=node('lesson:'+str(r['id']),'lesson',agent,r['text'][:80])
                    request=node('request:'+r['request_id'],'request',agent,'Завершённое поручение')
                    link(owner,lesson,'learned');link(request,lesson,'evidence')
                for r in c.execute('SELECT id,title FROM knowledge_documents WHERE agent=? ORDER BY id DESC LIMIT 16',(agent,)):
                    link(owner,node('document:'+str(r['id']),'document',agent,r['title'][:80]),'knows')
            for r in c.execute('SELECT '+_SHARE_FIELDS+_ACTIVE+' ORDER BY s.id DESC LIMIT 80'):
                lesson=node('lesson:'+str(r['lesson_id']),'lesson',r['agent'],r['text'][:80]);share=node('share:'+str(r['id']),'shared',r['agent'],r['text'][:80])
                request=node('request:'+r['request_id'],'request',r['agent'],'Завершённое поручение')
                link('agent:'+r['agent'],lesson,'learned');link(request,lesson,'evidence');link(lesson,share,'published')
                for a in c.execute('SELECT agent FROM adopted_lessons WHERE share_id=?',(r['id'],)):
                    if a['agent'] in KERNELS:link(share,'agent:'+a['agent'],'adopted')
        return {'nodes':nodes,'links':links}
