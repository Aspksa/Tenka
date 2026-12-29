"""Local accepted-scene memory index: verbatim sources, explicit decisions only.

Lexical hints are not a semantic parser or canonical facts. A user-approved
annotation is stored separately from World/Life/Canon, tied to one immutable
accepted source revision. Reopening/reaccepting creates a new pending source;
old approvals remain inspectable but never return to generation context.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from knowledge import _words,_stem,_score

MAX_CONTEXT=4400
MAX_STATE=80
MAX_MATCH=200
MAX_BACKFILL=20
MAX_BODY=24000
MAX_EPISODE=780
MAX_EXCERPT=360
FRAGMENT=re.compile(r'[^.!?…\n]+(?:[.!?…]+|(?=\n|$))')
WORD=re.compile(r'[^\W_]+(?:[-’\'][^\W_]+)*',re.UNICODE)
_FIRST=r'(?:впервые|в\s+первый\s+раз|первый\s+раз)'
FIRST=re.compile(r'\b'+_FIRST+r'\b',re.I)
# Anchored after a uniquely identified, sentence-initial named character.
# These are literal clues; ambiguous, negative, quoted or hypothetical phrases
# still require author confirmation, not an asserted world event.
MODES=(
    ('mastered',r'(?:научил(?:ся|ась|ись)\s+(?:готовить|печь|варить|пользоваться|использовать)|освои(?:л[аи]?))'),
    ('prepared',r'(?:приготови(?:л[аи]?)|испек(?:ла|ли)?|испе(?:к|кла)|сготови(?:л[аи]?))'),
    ('tried',r'(?:попробова(?:л[аи]?)|отведа(?:л[аи]?)|пробова(?:л[аи]?)|съе(?:л[аи]?))'),
    ('witnessed',r'(?:увиде(?:л[аи]?)|виде(?:л[аи]?)|замети(?:л[аи]?))'),
    ('heard',r'(?:услыша(?:л[аи]?)|слыша(?:л[аи]?))'),
    ('learned',r'(?:получи(?:л[аи]?)\s+объяснение(?:\s+о)?|узна(?:л[аи]?))'),
    ('understood',r'(?:поня(?:л[аи]?))'),
    ('misunderstood',r'(?:не\s+поня(?:л[аи]?)|поня(?:л[аи]?)\s+неверно)'),
)
KNOW=re.compile(r'^(?P<neg>не\s+)?(?:зна(?:л[аи]?|ет|ют)|понима(?:л[аи]?|ет|ют))\b',re.I)
EVENT=re.compile(r'\b(?:взя\w*|подош\w*|вош\w*|приш\w*|открыл\w*|закрыл\w*|сказ\w*|прош\w*|пош\w*|спрос\w*|ответил\w*|спрят\w*|обня\w*|увиде\w*|подня\w*|сдела\w*|встрет\w*|переда\w*|покин\w*|верну\w*|добра\w*|появ\w*|помог\w*|позва\w*|полож\w*|сел\w*|встал\w*|останов\w*|услыша\w*|приготов\w*|попроб\w*|научил\w*|прибыл\w*|побег\w*|обнаруж\w*|выясн\w*|смерт\w*|похищ\w*|паден\w*|гибел\w*|приказ\w*|сраж\w*|ворва\w*|арест\w*|захват\w*|подар\w*|преда\w*|перемест\w*)\b',re.I)
MODE_LABELS={'heard':'услышал','witnessed':'увидел','tried':'попробовал','learned':'получил объяснение','prepared':'приготовил','mastered':'научился использовать','understood':'понял','misunderstood':'не понял'}
_OBJECT=re.compile(r'^[а-яё][а-яё-]{2,35}[.!?…]*$',re.I)
_SUBJECT=re.compile(r'^\s*[«„“"—–-]?\s*([А-ЯЁ][а-яё]{2,30})\s+')
_SUBJECT_STOP={'она','оно','они','его','этот','эта','эти','потом','сначала','наконец','сегодня','затем','вчера','утром','вечером','ночью','однажды','внезапно','королева','императрица','горничная','девушка','женщина','мужчина','принц','принцесса','хозяин','господин','мастер','доктор','лекарь','мама','папа','мать','отец','сестра','брат'}
_OBJECT_STOP={'это','такое','что','как','его','ее','её','их','меня','тебя','себя','что-то','кто-то','кого','впервые','тогда','снова','опять','все','всё','вроде','именно','другое','нечто'}


def _id(x):
    if type(x) is not int or not 1<=x<=2**63-1:raise ValueError('Неверный номер записи памяти')
    return x


def _text(x,label,limit,empty=False):
    if not isinstance(x,str) or len(x)>limit or '\0' in x or (not empty and not x.strip()):
        raise ValueError(f"{label}: {'до' if empty else 'от 1 до'} {limit} символов")
    return x.strip()


def _norm(x):return ' '.join(x.casefold().replace('ё','е').split())
def _phrase(x):return ' '.join(_norm(w.group()) for w in WORD.finditer(x))
def _dump(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def _hash(x):return hashlib.sha256(x.encode('utf-8')).hexdigest()


def _variants(term):
    out={term}
    if re.fullmatch(r'[а-я]{5,}',term) and term.endswith('ы') and term[-2] in 'бвгджзклмнпрстфхцчшщ':
        out.update(term[:-1]+x for x in ('ов','ам','ами','ах'))
    return out


def _span(body,start,end):
    while start<end and body[start].isspace():start+=1
    while end>start and body[end-1].isspace():end-=1
    return start,end


def _terms(text):
    words=set(_words(text));return words|{'s:'+_stem(w) for w in words}


def _group(kind,excerpt,details):
    # Scope includes semantic label identity, but never merges paraphrases.
    return _hash(_dump([kind,_norm(excerpt),details]))


class NovelAutoMemoryMixin:
    def init_auto_memory(self,c):
        c.executescript('''
        CREATE TABLE IF NOT EXISTS novel_auto_index(
            novel_id INTEGER NOT NULL REFERENCES novels(id),part_id INTEGER NOT NULL REFERENCES novel_parts(id),
            revision INTEGER NOT NULL,source_hash TEXT NOT NULL,created INTEGER NOT NULL,
            PRIMARY KEY(novel_id,part_id,revision)
        );
        CREATE TABLE IF NOT EXISTS novel_auto_items(
            id INTEGER PRIMARY KEY AUTOINCREMENT,novel_id INTEGER NOT NULL REFERENCES novels(id),part_id INTEGER NOT NULL REFERENCES novel_parts(id),
            revision INTEGER NOT NULL,source_hash TEXT NOT NULL,kind TEXT NOT NULL,label TEXT NOT NULL,
            excerpt TEXT NOT NULL,start INTEGER NOT NULL,end INTEGER NOT NULL,details TEXT NOT NULL,group_key TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','approved','resolved','dismissed')),
            statement TEXT NOT NULL DEFAULT '',created INTEGER NOT NULL,updated INTEGER NOT NULL,
            UNIQUE(novel_id,part_id,revision,kind,start,end,group_key)
        );
        CREATE INDEX IF NOT EXISTS novel_auto_scope ON novel_auto_items(novel_id,part_id,revision,status);
        CREATE INDEX IF NOT EXISTS novel_auto_group ON novel_auto_items(novel_id,group_key,id);
        CREATE TABLE IF NOT EXISTS novel_auto_terms(
            novel_id INTEGER NOT NULL,term TEXT NOT NULL,item_id INTEGER NOT NULL REFERENCES novel_auto_items(id),
            PRIMARY KEY(novel_id,term,item_id)
        );
        CREATE INDEX IF NOT EXISTS novel_auto_term_item ON novel_auto_terms(item_id);
        ''')

    def _auto_vocab(self,c,nid,before=None):
        world=self._world_rows(c,nid,before)
        chars={r['id']:r['name'] for r in world['character'] if r['active']}
        known={};aliases={}
        for r in world['knowledge']:
            if r['active'] and r['effective']:
                term=_phrase(r['topic'])
                if term:known.setdefault(term,r['topic'])
        for r in self._realism_rows(c,nid,before):
            if not r['active'] or not r['effective']:continue
            v=r['values'];term=v.get('name') if r['kind']=='concept' else v.get('concept') if r['kind'] in ('exposure','transfer') else None
            if term and _phrase(term):known.setdefault(_phrase(term),term)
        # Index first token of exact terms and narrow inflections for lookup.
        for term in known:
            for variant in _variants(term):aliases.setdefault(variant.split()[0],set()).add((term,variant))
        name_index={}
        for id,name in chars.items():
            phrase=_phrase(name)
            if phrase:name_index.setdefault(phrase.split()[0],set()).add((id,phrase))
        return world,chars,known,name_index,aliases

    @staticmethod
    def _auto_lexical(body,vocab,canon):
        _,chars,known,name_index,aliases=vocab
        event=[];contact=[];knowledge=[];canonical=[]
        for m in FRAGMENT.finditer(body):
            start,end=_span(body,*m.span())
            if end<=start:continue
            # Exact contiguous windows for long fragments, never stitched quotes.
            if end-start>MAX_EXCERPT:
                spans=[_span(body,i,min(end,i+MAX_EXCERPT)) for i in range(start,end,MAX_EXCERPT-60)]
            else:spans=[(start,end)]
            for a,b in spans:
                text=body[a:b];phrase=_phrase(text);words=phrase.split()
                if not words:continue
                padded=' '+phrase+' '
                names={(id,name) for w in words for id,name in name_index.get(w,()) if ' '+name+' ' in padded}
                terms={term for w in words for term,variant in aliases.get(w,()) if ' '+variant+' ' in padded}
                # Record only a sentence-initial unique named subject; don't
                # attribute indirect speech or clauses with multiple actors.
                char=None;raw=None;match=None
                if len(names)==1:
                    char,name=next(iter(names));raw=chars[char]
                    match=re.match(r'^\s*[«„“"—–-]?\s*'+re.escape(raw)+r'(?![\w-])\s+',text,re.I)
                elif not names:
                    # No character card? Permit a narrow explicit first-contact
                    # candidate with a literal unresolved name. It is not a new identity.
                    unresolved=_SUBJECT.match(text)
                    if unresolved and _norm(unresolved[1]) not in _SUBJECT_STOP and re.match(r'^'+_FIRST+r'\s+',text[unresolved.end():],re.I):
                        raw=unresolved[1];match=unresolved
                if match:
                    rest=text[match.end():].strip();first=bool(FIRST.search(rest))
                    rest1=re.sub(r'^'+_FIRST+r'\s+','',rest,flags=re.I)
                    cue=KNOW.match(rest1)
                    if cue and char is not None and len(terms)==1:
                        term=next(iter(terms));value=not bool(cue['neg'])
                        details={'character_id':char,'character_name':raw,'character_known':True,'concept':known[term],'known':value,'cue':cue.group(),'concept_known':True,'certainty':'literal_hint'}
                        knowledge.append(('knowledge','Возможное знание: '+raw+' · '+known[term],a,b,details))
                    found=None
                    # Prefer explicit misunderstanding before plain понимание.
                    ordered=sorted(MODES,key=lambda x:x[0]!='misunderstood')
                    for mode,pattern in ordered:
                        v=re.match(r'^'+pattern+r'\b',rest1,re.I)
                        if v:found=(mode,v);break
                    if found and len(terms)<=1 and (char is not None or first):
                        mode,verb=found;term=next(iter(terms),None);unknown=False
                        if term is None and first:
                            obj=rest1[verb.end():].strip()
                            if _OBJECT.fullmatch(obj):
                                candidate=obj.rstrip('.!?…').strip();unknown=_norm(candidate) not in _OBJECT_STOP
                                if unknown:term=candidate
                        if term is not None:
                            concept=term if unknown else known[term]
                            details={'character_id':char,'character_name':raw,'character_known':char is not None,'concept':concept,'mode':mode,'first_explicit':first,
                                     'concept_known':not unknown,'origin':'unknown' if unknown else 'not_inferred','cue':verb.group(),'certainty':'literal_hint'}
                            contact.append(('contact',('Первый контакт по тексту' if first else 'Контакт по тексту')+': '+raw+' · '+concept+' · '+MODE_LABELS[mode],a,b,details))
                if len(event)<18 and EVENT.search(text):
                    # No inferred subject, causal chain or fact. Quote only.
                    event.append(('event','Цитата с действием',a,b,{'cue':EVENT.search(text).group(),'certainty':'literal_hint'}))
                # Exact authored canonical key/value syntax in prose only when
                # the left-hand key already exists in known canon. No guessing
                # from dialogue labels or arbitrary sentences.
                if ':' in text:
                    key,value=text.split(':',1);norm=_norm(key)
                    value=value.strip().rstrip('.!?…').strip()
                    if norm in canon and value and len(value)<=500:
                        canonical.append(('canon','Возможный факт: '+key.strip(),a,b,{'key':canon[norm]['key'],'value':value,'certainty':'literal_hint'}))
        result=[];seen=set()
        for i in range(24):
            for rows in (contact,knowledge,canonical,event):
                if i>=len(rows) or i>=24:continue
                kind,label,a,b,details=rows[i];key=(kind,a,b,_dump(details))
                if key not in seen:seen.add(key);result.append((kind,label,a,b,details))
        return result[:64]

    def auto_memory_index_part(self,c,n,p):
        """Index current accepted version inside the caller's transaction."""
        if p['novel_id']!=n['id']:raise ValueError('Часть не принадлежит роману')
        current=c.execute('SELECT * FROM novel_parts WHERE novel_id=? AND id=?',(n['id'],p['id'])).fetchone()
        if not current or current['status']!='accepted':return 0
        if c.execute('SELECT 1 FROM novel_auto_index WHERE novel_id=? AND part_id=? AND revision=?',(n['id'],current['id'],current['revision'])).fetchone():return 0
        body=current['body']
        if len(body)>MAX_BODY:raise ValueError('Рукопись превышает лимит индекса памяти')
        digest=_hash(body);now=int(time.time());before=(current['chapter'],current['part']+1)
        vocab=self._auto_vocab(c,n['id'],before);canon,_=self._canon(c,n,before)
        candidates=self._auto_lexical(body,vocab,canon)
        for start in range(0,len(body),620):
            a,b=_span(body,start,min(len(body),start+MAX_EPISODE))
            if b>a:candidates.append(('episode','Отрывок принятой сцены',a,b,{'certainty':'literal_excerpt'}))
        for kind,label,a,b,details in candidates:
            excerpt=body[a:b]
            if not excerpt.strip():continue
            group=_group(kind,excerpt,details)
            item=c.execute('''INSERT OR IGNORE INTO novel_auto_items(novel_id,part_id,revision,source_hash,kind,label,excerpt,start,end,details,group_key,created,updated)
                        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)''',(n['id'],current['id'],current['revision'],digest,kind,label[:180],excerpt,a,b,_dump(details),group,now,now))
            if item.rowcount:
                c.executemany('INSERT OR IGNORE INTO novel_auto_terms(novel_id,term,item_id) VALUES(?,?,?)',((n['id'],term,item.lastrowid) for term in sorted(_terms(excerpt+' '+label+' '+_dump(details))) if len(term)<=120))
        c.execute('INSERT INTO novel_auto_index(novel_id,part_id,revision,source_hash,created) VALUES(?,?,?,?,?)',(n['id'],current['id'],current['revision'],digest,now))
        return 1

    @staticmethod
    def _auto_cutoff(p,alias='p'):
        return ('',[]) if p is None else (f' AND ({alias}.chapter<? OR ({alias}.chapter=? AND {alias}.part<?))',[p['chapter'],p['chapter'],p['part']])

    def _auto_index_counts(self,c,n,p=None):
        where,args=self._auto_cutoff(p)
        accepted=c.execute("SELECT COUNT(*) FROM novel_parts p WHERE p.novel_id=? AND p.status='accepted'"+where,[n['id'],*args]).fetchone()[0]
        indexed=c.execute("""SELECT COUNT(*) FROM novel_parts p JOIN novel_auto_index x ON x.novel_id=p.novel_id AND x.part_id=p.id AND x.revision=p.revision
                            WHERE p.novel_id=? AND p.status='accepted'"""+where,[n['id'],*args]).fetchone()[0]
        return {'accepted':accepted,'indexed':indexed,'remaining':accepted-indexed}

    def auto_memory_backfill(self,c,n,p=None,limit=MAX_BACKFILL):
        if type(limit) is not int or not 1<=limit<=40:raise ValueError('За один проход от 1 до 40 частей')
        if p is not None and p['novel_id']!=n['id']:raise ValueError('Часть не принадлежит роману')
        where,args=self._auto_cutoff(p)
        base="""SELECT p.id FROM novel_parts p WHERE p.novel_id=? AND p.status='accepted'
                  AND NOT EXISTS(SELECT 1 FROM novel_auto_index x WHERE x.novel_id=p.novel_id AND x.part_id=p.id AND x.revision=p.revision)"""+where
        # A few oldest introduction scenes are useful immediately; remaining
        # work proceeds newest first, bounded, and survives process restarts.
        first=[r[0] for r in c.execute(base+' ORDER BY p.chapter,p.part LIMIT ?',[n['id'],*args,max(1,limit//4)])]
        last=[r[0] for r in c.execute(base+' ORDER BY p.chapter DESC,p.part DESC LIMIT ?',[n['id'],*args,limit])]
        ids=list(dict.fromkeys(first+last))[:limit]
        for id in ids:
            part=c.execute('SELECT * FROM novel_parts WHERE novel_id=? AND id=?',(n['id'],id)).fetchone()
            self.auto_memory_index_part(c,n,part)
        return self._auto_index_counts(c,n,p)

    _ROW_SQL='''SELECT m.*,p.chapter AS chapter,p.part AS part,p.title AS title,p.status AS source_status,p.revision AS current_revision
                 FROM novel_auto_items m LEFT JOIN novel_parts p ON p.novel_id=m.novel_id AND p.id=m.part_id WHERE m.novel_id=?'''

    def _auto_ref_valid(self,details,chars):
        id=details.get('character_id')
        return id is None or id in chars and _norm(chars[id])==_norm(details.get('character_name',''))

    def _auto_row(self,row,chars):
        details=json.loads(row['details']);reason=None
        if row['source_status'] is None:reason='missing_source'
        elif row['source_status']!='accepted':reason='source_reopened'
        elif row['revision']!=row['current_revision']:reason='source_changed'
        elif not self._auto_ref_valid(details,chars):reason='character_unavailable'
        active=reason is None;status=row['status'] if active else 'stale'
        source={'part_id':row['part_id'],'chapter':row['chapter'],'part':row['part'],'title':row['title'],'revision':row['revision'],
                'current_revision':row['current_revision'],'start':row['start'],'end':row['end'],'offset':row['start'],'active':active,
                'label':f"Глава {row['chapter']}, часть {row['part']} · {row['title']}" if row['chapter'] is not None else 'Источник недоступен'}
        return {'id':row['id'],'kind':row['kind'],'label':row['label'],'excerpt':row['excerpt'],'details':details,'status':status,
                'statement':row['statement'],'active':active,'reason':reason,'source':source,'group_key':row['group_key'],
                'annotation_confirmed':active and status=='approved' and row['kind'] in ('knowledge','contact') and details.get('character_id') is not None and row['statement']==row['excerpt']}

    @staticmethod
    def _auto_conflict(item,world,canon):
        d=item['details'];kind=item['kind']
        observed=d.get('known') if kind=='knowledge' else True if kind=='contact' and d.get('character_id') is not None and d.get('mode') in ('mastered','understood') else None
        if observed is not None:
            for r in world['knowledge']:
                if r['active'] and r['effective'] and r['character_id']==d['character_id'] and _phrase(r['topic'])==_phrase(d['concept']) and r['known']!=observed:
                    s=r['source'];return {'basis':'knowledge','message':'Буквальная подсказка отличается от действующей записи знаний героя. Это может быть изменение во времени, не автоматическая ошибка.',
                      'source':{'record_id':r['id'],'part_id':s['part_id'] if s else None,'revision':s['revision'] if s else None,'label':s['label'] if s else 'Авторское исходное знание','excerpt':r['detail'] or r['topic'],'known':r['known']},'observed':observed}
        # Structured explicit canonical key in a literal quote, or an exact
        # named knowledge key whose canonical value unambiguously says known/unknown.
        keys=[]
        if kind=='canon':keys.append((_norm(d['key']),_norm(d['value'])))
        elif observed is not None:
            target=_phrase(d['character_name'])+' '+_phrase(d['concept'])
            for key,record in canon.items():
                phrase=_phrase(key)
                if phrase not in (target,'знание '+target,target+' знание'):continue
                value=_norm(record['value'])
                if value in ('знает','не знает','известно','неизвестно'):
                    current=value in ('знает','известно')
                    if current!=observed:keys.append((key,'знает' if observed else 'не знает'))
        for key,value in keys:
            if key in canon and _norm(canon[key]['value'])!=value:
                r=canon[key];return {'basis':'canon','message':'Цитата отличается от текущего ключа канона; автор решает, изменение это или противоречие.',
                                     'source':{'key':r['key'],'part_id':r['part_id'],'label':r['source'],'excerpt':r['value']},'observed':value}
        return None

    def _auto_match(self,c,n,p,query):
        if not query:return []
        terms=sorted(query|{'s:'+_stem(w) for w in query});marks=','.join('?' for _ in terms);cut,args=self._auto_cutoff(p)
        rows=c.execute(f'''SELECT t.item_id,COUNT(*) AS hits FROM novel_auto_terms t JOIN novel_auto_items m ON m.id=t.item_id AND m.novel_id=t.novel_id
              JOIN novel_parts p ON p.novel_id=m.novel_id AND p.id=m.part_id AND p.status='accepted' AND p.revision=m.revision
              WHERE t.novel_id=? AND t.term IN ({marks}) AND m.status<>'dismissed' {cut}
              GROUP BY t.item_id ORDER BY hits DESC,t.item_id DESC LIMIT ?''',[n['id'],*terms,*args,MAX_MATCH])
        ids=[r[0] for r in rows]
        if not ids:return []
        marks=','.join('?' for _ in ids)
        candidates=list(c.execute(self._ROW_SQL+f' AND m.id IN ({marks})',[n['id'],*ids]))
        return sorted(candidates,key=lambda r:(_score(query,r['excerpt']+' '+r['label']+' '+r['details']+' '+r['statement']),r['chapter'],r['part'],r['id']),reverse=True)

    def _auto_groups(self,c,n,p,primary,chars,world,canon):
        groups=[];seen=set();cut,args=self._auto_cutoff(p)
        for row in primary:
            key=row['group_key']
            if key in seen:continue
            seen.add(key)
            allrows=list(c.execute(self._ROW_SQL+' AND m.group_key=?'+cut+' ORDER BY m.id DESC LIMIT 50',[n['id'],key,*args]))
            total=c.execute('''SELECT COUNT(*) FROM novel_auto_items m LEFT JOIN novel_parts p ON p.novel_id=m.novel_id AND p.id=m.part_id WHERE m.novel_id=? AND m.group_key=?'''+cut,[n['id'],key,*args]).fetchone()[0]
            items=[self._auto_row(r,chars) for r in allrows]
            # Never silently change the target after a stale request; displayed id
            # identifies the exact primary occurrence, even if duplicates exist.
            items.sort(key=lambda r:(r['active'],{'approved':4,'resolved':4,'pending':3,'dismissed':2,'stale':1}[r['status']],r['source']['chapter'] or 0,r['id']),reverse=True)
            if not items:continue
            item=items[0];item['conflict']=self._auto_conflict(item,world,canon) if item['active'] else None
            item['source_count']=total
            item['sources']=[{k:v[k] for k in ('id','status','source','excerpt','statement')} for v in items]
            item.pop('group_key',None);groups.append(item)
            if len(groups)>=MAX_STATE:break
        return groups

    def auto_memory_state(self,novel_id,part_id=None,question=''):
        question=_text(question,'Поиск памяти',4000,True)
        with self.lock,self.db() as c:
            c.execute('BEGIN IMMEDIATE');n=self._novel(c,novel_id);p=self._part(c,novel_id,part_id) if part_id is not None else None
            index=self.auto_memory_backfill(c,n,p);before=(p['chapter'],p['part']) if p else None
            world,chars,_,_,_=self._auto_vocab(c,novel_id,before);canon,_=self._canon(c,n,before);cut,args=self._auto_cutoff(p)
            query=set(sorted(set(_words(question)))[:80]);primary=self._auto_match(c,n,p,query)
            if not query:
                primary=list(c.execute(self._ROW_SQL+" AND (m.kind<>'episode' OR m.status<>'pending')"+cut+" ORDER BY (p.status='accepted' AND p.revision=m.revision) DESC,(m.status='pending') DESC,m.id DESC LIMIT ?",[novel_id,*args,MAX_STATE*2]))
            records=self._auto_groups(c,n,p,primary,chars,world,canon)
            counts=dict.fromkeys(('pending','approved','resolved','dismissed','stale'),0)
            # Count candidate occurrences, not episode windows or fictional facts.
            for r in c.execute(self._ROW_SQL+" AND (m.kind<>'episode' OR m.status<>'pending')"+cut,[novel_id,*args]):
                item=self._auto_row(r,chars);counts[item['status']]+=1
        return {'novel_id':novel_id,'revision':n['revision'],'part_id':part_id,'question':question,'index':index,'records':records,'counts':counts,
                'notice':'Локальный индекс принятых сцен; за проход добавляется до 20 частей. Цитата — буквальное совпадение, не доказанный смысловой факт. Подтверждение сохраняет отдельную авторскую заметку; канон и знания Мира остаются неизменными. Группы объединяют только одинаковые цитаты и типы подсказок; каждое решение относится к выбранному источнику.'}

    def auto_memory_decide(self,novel_id,id,action,statement=None):
        _id(id)
        if action not in ('approve','dismiss','resolve'):raise ValueError('Неверное решение памяти')
        if action=='resolve':statement=_text(statement,'Уточнение автора',800)
        elif statement is not None:statement=_text(statement,'Заметка автора',800,True)
        with self.lock,self.db() as c:
            c.execute('BEGIN IMMEDIATE');n=self._novel(c,novel_id)
            row=c.execute(self._ROW_SQL+' AND m.id=?',(novel_id,id)).fetchone()
            if not row:raise ValueError('Запись не найдена в этом романе')
            world,chars,_,_,_=self._auto_vocab(c,novel_id);item=self._auto_row(row,chars)
            if not item['active']:raise ValueError('Источник устарел. Открой новую принятую редакцию и подтверди её отдельно.')
            p=self._part(c,novel_id,row['part_id']);body=p['body']
            if _hash(body)!=row['source_hash'] or body[row['start']:row['end']]!=row['excerpt']:
                raise ValueError('Цитата не совпадает с текущей принятой редакцией')
            canon,_=self._canon(c,n);conflict=self._auto_conflict(item,world,canon)
            if action=='approve' and conflict:raise ValueError('Есть возможное противоречие: уточни его или отклони подсказку')
            status={'approve':'approved','dismiss':'dismissed','resolve':'resolved'}[action]
            value='' if action=='dismiss' else statement or row['excerpt']
            if (status,value)!=(row['status'],row['statement']):
                now=int(time.time());c.execute('UPDATE novel_auto_items SET status=?,statement=?,updated=? WHERE novel_id=? AND id=?',(status,value,now,novel_id,id))
                c.execute('DELETE FROM novel_auto_terms WHERE item_id=?',(id,))
                c.executemany('INSERT INTO novel_auto_terms(novel_id,term,item_id) VALUES(?,?,?)',((novel_id,term,id) for term in sorted(_terms(row['excerpt']+' '+row['label']+' '+row['details']+' '+value)) if len(term)<=120))
                c.execute('UPDATE novels SET revision=revision+1,updated=? WHERE id=?',(now,novel_id))
        return self.auto_memory_state(novel_id)

    def auto_memory_contacts(self,c,n,p):
        """Earlier literal contact clues or explicit annotations, not world knowledge."""
        if p['novel_id']!=n['id']:raise ValueError('Часть не принадлежит роману')
        before=(p['chapter'],p['part']);world,chars,_,_,_=self._auto_vocab(c,n['id'],before);canon,_=self._canon(c,n,before);cut,args=self._auto_cutoff(p)
        rows=c.execute(self._ROW_SQL+" AND m.kind='contact' AND m.status IN ('pending','approved') AND p.status='accepted' AND p.revision=m.revision"+cut+" ORDER BY p.chapter,p.part,m.start,m.id",[n['id'],*args])
        out=[];seen=set()
        for row in rows:
            item=self._auto_row(row,chars)
            if not item['active'] or self._auto_conflict(item,world,canon):continue
            d=item['details'];key=(d.get('character_id'),_norm(d['character_name']),_norm(d['concept']),d['mode'],item['status'])
            # Keep the first evidence of each modality and the separate explicitly
            # approved source if there is one. Reviewer can label pending as hints.
            if key in seen:continue
            seen.add(key)
            out.append({k:item[k] for k in ('id','kind','details','source','excerpt','status','annotation_confirmed')})
            if len(out)>=1500:break
        return out

    def auto_memory_context(self,c,n,p,question):
        """Read-only bounded source recall; never backfills or approves on demand."""
        if p['novel_id']!=n['id']:raise ValueError('Часть не принадлежит роману')
        question=_text(question,'Поиск памяти',4000,True);before=(p['chapter'],p['part']);world,chars,_,_,_=self._auto_vocab(c,n['id'],before);canon,_=self._canon(c,n,before)
        query=set(sorted(set(_words(question+' '+p['intent']+' '+p['body'][-1000:])))[:80]);cut,args=self._auto_cutoff(p)
        matching=self._auto_match(c,n,p,query)
        approved=list(c.execute(self._ROW_SQL+" AND m.status IN ('approved','resolved') AND p.status='accepted' AND p.revision=m.revision"+cut+" ORDER BY p.chapter DESC,p.part DESC,m.id DESC LIMIT 80",[n['id'],*args]))
        primary={r['id']:r for r in matching+approved}
        ranked=sorted(primary.values(),key=lambda r:(_score(query,r['excerpt']+' '+r['label']+' '+r['statement']),r['chapter'],r['part'],r['id']),reverse=True)
        result={'confirmed':[],'hints':[],'counts':{'confirmed':0,'hints':0},'selected':{'confirmed':0,'hints':0},'index':self._auto_index_counts(c,n,p),
                'notice':'Подтверждённые заметки и уточнения автора — не канон. Утверждённая заметка с новым противоречием возвращается в подсказки для проверки; разрешение — авторское пояснение. Подсказки — лишь буквальные выдержки; первое знакомство и знание нельзя выводить из совпадения слов. Не присваивай герою опыт без подтверждения. Только принятые источники строго до текущей сцены.'}
        queues={'confirmed':[],'hints':[]};seen={'confirmed':set(),'hints':set()}
        for row in ranked:
            item=self._auto_row(row,chars)
            if not item['active'] or item['status']=='dismissed':continue
            item['conflict']=self._auto_conflict(item,world,canon)
            if item['status']=='approved' and item['conflict']:
                group='hints';item['context_status']='requires_review';item['annotation_confirmed']=False
            elif item['status']=='resolved':
                group='confirmed';item['context_status']='author_clarification'
            elif item['status']=='approved':
                group='confirmed';item['context_status']='author_annotation'
            else:
                group='hints';item['context_status']='literal_hint'
            if item['group_key'] in seen[group]:continue
            # A duplicate already confirmed from one active source is not an
            # independent unconfirmed fact; retain its other sources in state.
            seen[group].add(item['group_key']);result['counts'][group]+=1
            queues[group].append(item)
        # Keep actual approved duplicate note ahead of unconfirmed copies.
        queues['hints']=[r for r in queues['hints'] if r['group_key'] not in seen['confirmed']]
        result['counts']['hints']=len(queues['hints'])
        for i in range(max(min(8,len(queues['confirmed'])),min(8,len(queues['hints'])))):
            for group in ('confirmed','hints'):
                if i>=len(queues[group]):continue
                item=queues[group][i]
                # Excerpts stay exact; if whole source is too large simply skip.
                entry={k:item[k] for k in ('id','kind','label','excerpt','details','status','statement','source','annotation_confirmed','conflict','context_status')}
                result[group].append(entry);result['selected'][group]+=1
                if len(json.dumps(result,ensure_ascii=False))>MAX_CONTEXT:
                    result[group].pop();result['selected'][group]-=1
        return result
