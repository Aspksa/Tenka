"""Conservative local extraction and a source-based next-chapter worksheet.

The candidate queue is not canon or the story world. Heuristics merely collect
literal excerpts. Only an explicit transfer creates an editable draft fact,
and the existing acceptance workflow is still required to commit that fact.
"""
from __future__ import annotations

import hashlib
import re
import time

from knowledge import _words, _score
from novel import MAX_BODY, _facts, _id, _text

MAX_CANDIDATES = 24
MAX_EXCERPT = 300
MAX_QUEUE = 100
NAME = re.compile(r"(?<![\w-])[А-ЯЁA-Z][а-яёa-z]{2,}(?:[-][А-ЯЁA-Z][а-яёa-z]{2,})?(?!\w)")
WORD = re.compile(r"[^\W\d_]+",re.UNICODE)
FRAGMENT = re.compile(r"[^.!?…\n]+(?:[.!?…]+|(?=\n|$))")
STOP_NAMES = set("""
аналогично конечно однако поэтому между если когда потом после прежде прежде всего
сегодня завтра вчера утром вечером ночью однажды внезапно неожиданно наконец дальше
таким теперь сначала рядом снова вроде словно будто хотя словно можно нужно нельзя
больше меньше другой другой другая каждый каждая несколько первый первая второй вторая
третий третья хорошо спасибо пожалуйста здравствуйте привет добрый доброе нет это этот
эти она оно они его её нас вас меня мне ему ему тебе нам вам сам сама сами кто что
глава часть начало конец история сцена король королева император императрица принц
принцесса герцог герцогиня генерал господин госпожа хозяин величество высочество
стражник солдат капитан доктор хирург горничная экономка девушка мужчина женщина
девочка мальчик люди человек мать отец сестра брат мама папа утро вечер ночь день
the this that then when where after before however suddenly chapter part scene
""".split())
ACTION = (
    "взя","подош","вош","приш","открыл","закрыл","сказ","прош","пош","спрос",
    "ответил","спрят","обня","погляд","увид","подня","сдела","решил","встрет",
    "передал","покин","верну","добрал","появил","помог","позвал","полож",
    "сел","встал","устрем","улыб","останов","услыш","подал","шаг","принёс",
    "walk","said","ask","answer","open","close","take","went","enter","smil",
)
EVENT = (
    "свадьб","встреч","прибыт","прибы","побег","обнаруж","выясн","смерт",
    "похищ","паден","гибел","приказ","сраж","ворва","арест","захват",
    "подар","предал","перемест","событ","неожидан",
    "wedding","arriv","escape","discover","event","order","attack","sudden",
)
KIND_LABELS = {"name":"имя","action":"действие","event":"событие"}


def _norm(s):
    return s.casefold().replace("ё","е")


def _hash(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _clip(s,n):
    # For exact source excerpts, no synthetic ellipsis.
    return s[:n]


def _trim_span(body,start,end):
    while start < end and body[start].isspace():
        start += 1
    while end > start and body[end-1].isspace():
        end -= 1
    return start,end


def _window(body,start,end,clue_start,clue_end):
    start,end = _trim_span(body,start,end)
    if end-start <= MAX_EXCERPT:
        return start,end
    # Keep the actual clue inside the window; do not stitch text or create
    # synthetic citations. A shortened excerpt remains an exact substring.
    lo = max(start,min(clue_start-MAX_EXCERPT//3,end-MAX_EXCERPT))
    hi = min(end,lo+MAX_EXCERPT)
    if hi < clue_end:
        hi = clue_end
        lo = max(start,hi-MAX_EXCERPT)
    return _trim_span(body,lo,hi)


def _literal_candidates(body,chapter,part):
    by_kind = {"name":[], "action":[], "event":[]}
    seen_names = set()
    for fragment in FRAGMENT.finditer(body):
        fs,fe = _trim_span(body,*fragment.span())
        if fs >= fe:
            continue
        chunk = body[fs:fe]
        if len(chunk) < 3 or not WORD.search(chunk):
            continue
        # A name-like token is only a guess, including sentence-initial cases.
        # Display the token and its context; never declare it a person.
        for match in NAME.finditer(chunk):
            word = match.group()
            normalized = _norm(word)
            if normalized in STOP_NAMES or normalized in seen_names:
                continue
            seen_names.add(normalized)
            if len(by_kind["name"]) >= 8:
                break
            cs,ce = _window(body,fs,fe,fs+match.start(),fs+match.end())
            key = f"Цитата · имя · {word[:60]} · {chapter}.{part}"
            by_kind["name"].append(("name",f"Возможное имя: {word[:60]}",cs,ce,key,word))
        for kind,cues in (("action",ACTION),("event",EVENT)):
            if len(by_kind[kind]) >= 8:
                continue
            # Find literal stems without interpreting who did what, or whether
            # a character actually asserted the apparent event.
            clue = next((w for w in WORD.finditer(chunk)
                         if any(_norm(w.group()).startswith(stem) for stem in cues)),None)
            if not clue:
                continue
            cs,ce = _window(body,fs,fe,fs+clue.start(),fs+clue.end())
            clue_word = clue.group()
            label = f"Возможное {KIND_LABELS[kind]}: {clue_word[:60]}"
            key = f"Цитата · {KIND_LABELS[kind]} · {chapter}.{part} · {cs+1}"
            by_kind[kind].append((kind,label,cs,ce,key,clue_word))
    # Interleave kinds so many names do not starve actions or events.
    out = []
    for i in range(8):
        for kind in ("name","action","event"):
            if i >= len(by_kind[kind]):
                continue
            kind,label,start,end,fact_key,clue = by_kind[kind][i]
            excerpt = body[start:end]
            # _facts is line-based: blank/control-only excerpts cannot transfer.
            if not excerpt.strip() or "\n" in excerpt or "\r" in excerpt:
                continue
            out.append({"kind":kind,"label":label,"excerpt":excerpt,
                        "start":start,"end":end,"fact_key":fact_key,
                        "fact_value":excerpt,"clue":clue})
    return out[:MAX_CANDIDATES]


def _plan_rank(query,text):
    return _score(query,text) if query else 0


class StoryCandidatesMixin:
    def init_story_candidates(self,c):
        c.executescript("""
        CREATE TABLE IF NOT EXISTS story_candidates(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            novel_id INTEGER NOT NULL REFERENCES novels(id),
            part_id INTEGER NOT NULL REFERENCES novel_parts(id),
            kind TEXT NOT NULL CHECK(kind IN ('name','action','event')),
            label TEXT NOT NULL,
            excerpt TEXT NOT NULL,
            start INTEGER NOT NULL,end INTEGER NOT NULL,
            clue TEXT NOT NULL,
            fact_key TEXT NOT NULL,
            source_hash TEXT NOT NULL,
            source_revision INTEGER NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('pending','transferred','dismissed','stale')),
            transferred_revision INTEGER,
            created INTEGER NOT NULL,
            updated INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS story_candidates_scope ON story_candidates(novel_id,part_id,status,id);
        CREATE INDEX IF NOT EXISTS story_candidates_revision ON story_candidates(novel_id,part_id,source_hash);
        CREATE TRIGGER IF NOT EXISTS story_candidate_stale_body
        AFTER UPDATE OF body ON novel_parts WHEN OLD.body IS NOT NEW.body
        BEGIN
            UPDATE story_candidates SET status='stale',updated=CAST(strftime('%s','now') AS INTEGER)
            WHERE novel_id=NEW.novel_id AND part_id=NEW.id AND status<>'stale';
        END;
        CREATE TRIGGER IF NOT EXISTS story_candidate_stale_accept
        AFTER UPDATE OF status ON novel_parts WHEN OLD.status='draft' AND NEW.status<>'draft'
        BEGIN
            UPDATE story_candidates SET status='stale',updated=CAST(strftime('%s','now') AS INTEGER)
            WHERE novel_id=NEW.novel_id AND part_id=NEW.id AND status='pending';
        END;
        """)

    def _candidate_snapshot(self,c,part):
        digest = _hash(part["body"])
        rows = list(c.execute("""
            SELECT id,kind,label,excerpt,start,end,clue,fact_key,source_hash,
                   source_revision,status,transferred_revision,created,updated
            FROM story_candidates WHERE novel_id=? AND part_id=?
            ORDER BY (status='pending') DESC,(status='transferred') DESC,
                     (status='dismissed') DESC,id DESC LIMIT ?
        """,(part["novel_id"],part["id"],MAX_QUEUE)))
        candidates=[]
        for row in rows:
            v=dict(row)
            exact=(v["source_hash"]==digest and part["body"][v["start"]:v["end"]]==v["excerpt"])
            if not exact:
                v["status"]="stale"
            v["source_current"] = exact and v["status"]!="stale"
            v["inference"]="heuristic"
            v["fact_value"]=v["excerpt"]
            # A previously transferred citation may still be in the draft; the
            # queue never deletes or rewrites facts in response to a body edit.
            v["was_transferred"]=v["transferred_revision"] is not None
            candidates.append(v)
        counts = dict.fromkeys(("pending","transferred","dismissed","stale"),0)
        for row in c.execute("SELECT status,COUNT(*) AS n FROM story_candidates WHERE novel_id=? AND part_id=? GROUP BY status",
                             (part["novel_id"],part["id"])):
            counts[row["status"]]=row["n"]
        return {"novel_id":part["novel_id"],"part_id":part["id"],"revision":part["revision"],
                "source_hash":digest,"candidates":candidates,"counts":counts,
                "omitted":max(0,sum(counts.values())-len(candidates)),
                "note":"Подбор буквальных цитат по локальным признакам, не распознавание истинных событий. "
                       "Ни один кандидат не меняет канон или карточки мира сам. "
                       "Перенос добавляет только редактируемую строку фактов черновика; "
                       "канон изменится лишь после принятия части. После изменения текста "
                       "прежние цитаты устаревают; уже перенесённые факты проверяй вручную."}

    def story_candidates(self,novel_id,part_id):
        with self.db() as c:
            c.execute("BEGIN")
            self._novel(c,novel_id)
            return self._candidate_snapshot(c,self._part(c,novel_id,part_id))

    def story_extract(self,novel_id,part_id):
        with self.lock,self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            self._novel(c,novel_id)
            p=self._part(c,novel_id,part_id)
            if p["status"]!="draft":
                raise ValueError("Кандидатов извлекают только из сохранённого черновика")
            body=p["body"]
            if len(body)>MAX_BODY:
                raise ValueError("Сохранённая часть слишком длинная")
            digest=_hash(body);now=int(time.time())
            # Defence for older migrated data; normal edits are handled by the
            # SQL trigger even if the body is changed back before the next view.
            c.execute("""UPDATE story_candidates SET status='stale',updated=?
                         WHERE novel_id=? AND part_id=? AND source_hash<>? AND status<>'stale'""",
                      (now,novel_id,part_id,digest))
            existing={(r["kind"],r["start"],r["end"],r["fact_key"]) for r in c.execute(
                """SELECT kind,start,end,fact_key FROM story_candidates
                   WHERE novel_id=? AND part_id=? AND source_hash=? AND status<>'stale'""",
                (novel_id,part_id,digest))}
            for v in _literal_candidates(body,p["chapter"],p["part"]):
                key=(v["kind"],v["start"],v["end"],v["fact_key"])
                if key in existing:
                    continue
                c.execute("""INSERT INTO story_candidates(novel_id,part_id,kind,label,excerpt,start,end,clue,
                             fact_key,source_hash,source_revision,status,created,updated)
                             VALUES(?,?,?,?,?,?,?,?,?,?,?,'pending',?,?)""",
                          (novel_id,part_id,v["kind"],v["label"],v["excerpt"],v["start"],v["end"],
                           v["clue"],v["fact_key"],digest,p["revision"],now,now))
            return self._candidate_snapshot(c,p)

    def _candidate(self,c,novel_id,part_id,id):
        row=c.execute("SELECT * FROM story_candidates WHERE id=? AND novel_id=? AND part_id=?",
                      (_id(id),_id(novel_id),_id(part_id))).fetchone()
        if not row:
            raise ValueError("Кандидат не найден в этой части романа")
        return row

    @staticmethod
    def _candidate_current(p,row):
        return (p["status"]=="draft" and row["status"]!="stale" and
                row["source_hash"]==_hash(p["body"]) and
                p["body"][row["start"]:row["end"]]==row["excerpt"])

    def story_candidate_apply(self,novel_id,part_id,id,revision):
        revision=_id(revision)
        with self.lock,self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            n=self._novel(c,novel_id)
            p=self._part(c,novel_id,part_id)
            row=self._candidate(c,novel_id,part_id,id)
            if not self._candidate_current(p,row):
                raise ValueError("Цитата устарела или часть уже принята. Открой актуальный черновик.")
            facts=_facts(p["facts"])
            k=" ".join(_norm(row["fact_key"]).split())
            existing=facts.get(k)
            if row["status"]=="transferred":
                # Idempotent after a lost response: no second append or revision
                # increment. Never silently restore a fact edited by the author.
                if not existing or existing["value"]!=row["excerpt"]:
                    raise ValueError("Перенесённая строка была изменена автором. Не добавляю её повторно.")
            else:
                if row["status"]!="pending":
                    raise ValueError("Этот кандидат уже отклонён")
                if p["revision"]!=revision:
                    raise ValueError("Черновик изменён; откройте актуальную версию")
                if existing and existing["value"]!=row["excerpt"]:
                    raise ValueError("В черновике уже есть другая строка с этим ключом. Разреши конфликт вручную.")
                canon,_=self._canon(c,n,(p["chapter"],p["part"]))
                if k in canon and canon[k]["value"]!=row["excerpt"]:
                    raise ValueError("Строка отличается от принятого канона. Уточни факт вручную.")
                new=p["facts"]
                if not existing:
                    new+=("\n" if new else "")+row["fact_key"]+": "+row["excerpt"]
                    _facts(new)  # Existing strict size, format, conflict and count constraints.
                now=int(time.time());next_revision=p["revision"]
                if new!=p["facts"]:
                    c.execute("UPDATE novel_parts SET facts=?,revision=revision+1,updated=? WHERE id=? AND novel_id=?",
                              (new,now,part_id,novel_id))
                    c.execute("UPDATE novels SET revision=revision+1,updated=? WHERE id=?",(now,novel_id))
                    next_revision+=1
                c.execute("UPDATE story_candidates SET status='transferred',transferred_revision=?,updated=? WHERE id=?",
                          (next_revision,now,id))
        return {**self.story_candidates(novel_id,part_id),"part":self.novel_part(novel_id,part_id)}

    def story_candidate_dismiss(self,novel_id,part_id,id):
        with self.lock,self.db() as c:
            c.execute("BEGIN IMMEDIATE");self._novel(c,novel_id)
            p=self._part(c,novel_id,part_id)
            row=self._candidate(c,novel_id,part_id,id)
            if not self._candidate_current(p,row):
                raise ValueError("Кандидат устарел или часть уже принята")
            if row["status"]=="dismissed":
                return self._candidate_snapshot(c,p)
            if row["status"]!="pending":
                raise ValueError("Перенесённый факт можно изменить в черновике")
            c.execute("UPDATE story_candidates SET status='dismissed',updated=? WHERE id=?",(int(time.time()),id))
            return self._candidate_snapshot(c,p)

    def _chapter_open_hooks(self,c,novel_id,chapter,query):
        if not hasattr(self,"_life_project"):
            return []
        life,_,_=self._life_project(c,novel_id,(chapter,1))
        eligible=[h for h in life["hook"] if h["active"] and h["status"] in ("open","planned") and
                  (h["target_chapter"] is None or h["target_chapter"]<=chapter)]
        eligible.sort(key=lambda h:(_plan_rank(query,h["title"]+" "+h["detail"]),
                                    h["target_chapter"]==chapter,h["status"]=="open",h["id"]),
                      reverse=True)
        out=[]
        for h in eligible[:3]:
            source=h["opening_source"]
            row={"kind":"hook","record_id":h["id"],"title":h["title"],
                 "excerpt":_clip(h["detail"] or h["title"],500),"status":h["status"],
                 "provenance":h["provenance"],"target_chapter":h["target_chapter"]}
            if source:
                row.update({k:source[k] for k in ("part_id","chapter","part","revision")})
            out.append(row)
        return out

    def chapter_plan(self,novel_id,question=""):
        question=_text(question,"Задание",4000,True)
        with self.lock,self.db() as c:
            c.execute("BEGIN")
            n=self._novel(c,novel_id)
            accepted=[dict(r) for r in c.execute("""SELECT id,chapter,part,title,summary,revision
                FROM novel_parts WHERE novel_id=? AND status='accepted'
                ORDER BY chapter DESC,part DESC LIMIT 3""",(novel_id,))]
            chapter=accepted[0]["chapter"]+1 if accepted else 1
            if chapter>2000:
                raise ValueError("Лимит глав романа — 2000")
            # Draft position only, never its title, text, facts or summary.
            draft=c.execute("SELECT id,chapter,part FROM novel_parts WHERE novel_id=? AND status='draft' ORDER BY chapter,part LIMIT 1",
                            (novel_id,)).fetchone()
            canon,_=self._canon(c,n,(chapter,1))
            world=self._world_rows(c,novel_id,(chapter,1)) if hasattr(self,"_world_rows") else {}
            query=set(sorted(set(_words(question+" "+(accepted[0]["summary"] if accepted else n["premise"]))))[:100])
            arcs=[r for r in world.get("arc",[]) if r.get("active") and
                  r.get("status") in ("planned","active") and r["from_chapter"]<=chapter and
                  (r["to_chapter"]>=chapter or r["status"]=="active")]
            arcs.sort(key=lambda r:(_plan_rank(query,r["title"]+" "+r["goal"]+" "+r["obstacle"]),
                                     r["from_chapter"]<=chapter<=r["to_chapter"],r["status"]=="active",r["id"]),
                      reverse=True)
            selected_canon=sorted(canon.values(),key=lambda v:(_plan_rank(query,v["key"]+" "+v["value"]),
                                          v["part_id"] or 0),reverse=True)[:6]
            hooks=self._chapter_open_hooks(c,novel_id,chapter,query)
        sources=[];beats=[]
        for p in accepted:
            source={"kind":"accepted","part_id":p["id"],"chapter":p["chapter"],"part":p["part"],
                    "title":p["title"],"excerpt":_clip(p["summary"],500),"revision":p["revision"]}
            sources.append(source)
            if p is accepted[0]:
                beats.append({"title":"Последствие принятой сцены","detail":
                    "Продолжи из уже произошедшего, не пересказывая всё заново. Последняя запись: "+source["excerpt"],
                    "source":source})
        if not accepted:
            source={"kind":"premise","title":"Замысел романа","excerpt":_clip(n["premise"],500)}
            sources.append(source)
            beats.append({"title":"Завязка","detail":"Начни с цели героя и конкретной ситуации из замысла. "+source["excerpt"],"source":source})
        if question:
            beats.append({"title":"Задание автора","detail":_clip(question,700)})
        for arc in arcs[:3]:
            source={"kind":"arc","record_id":arc["id"],"title":arc["title"],
                    "excerpt":_clip(arc["goal"] or arc["obstacle"] or arc["title"],500),
                    "provenance":"author_plan","status":arc["status"],
                    "from_chapter":arc["from_chapter"],"to_chapter":arc["to_chapter"]}
            sources.append(source)
            detail="Продвинь авторскую линию: "+source["excerpt"]
            if arc["obstacle"] and arc["obstacle"]!=source["excerpt"]:
                detail+=". Препятствие из плана: "+_clip(arc["obstacle"],300)
            if arc["to_chapter"]<chapter:
                detail+=". Запланированный диапазон закончился; проверь, нужно ли возвращаться к линии."
            beats.append({"title":"Сюжетная линия: "+arc["title"],"detail":detail,
                          "source":source})
        for hook in hooks[:3]:
            sources.append(hook)
            beats.append({"title":"Открытый сюжетный вопрос: "+_clip(hook["title"],120),
                          "detail":"Проверь уместное развитие или отдачу; это открытая заметка, не новая установленная сцена. "+_clip(hook["excerpt"],500),
                          "source":hook})
        for fact in selected_canon:
            sources.append({"kind":"canon","part_id":fact["part_id"],"title":fact["key"],
                            "excerpt":fact["value"],"label":fact["source"]})
        if selected_canon:
            first=next(s for s in sources if s["kind"]=="canon")
            beats.append({"title":"Непротиворечивость","detail":"Не меняй установленные сведения без решения автора. "
                          +"Проверь, например: "+first["title"]+": "+first["excerpt"],"source":first})
        beats.extend([
            {"title":"Выбор героя","detail":"Дай персонажу конкретное препятствие и собственное решение. Реакция других должна следовать их целям и знаниям."},
            {"title":"Завершение главы","detail":"Покажи новое состояние после выбора и оставь естественный переход, если он нужен. Не закрывай линии без основания."},
        ])
        if arcs:
            title=_clip(arcs[0]["title"],100)
        else:
            title="Последствия" if accepted else "Начало пути"
        intent="\n".join(b["title"]+": "+b["detail"] for b in beats)
        return {"novel_id":novel_id,"novel_revision":n["revision"],"chapter":chapter,
                "title":title,"intent":_clip(intent,4000),"beats":beats,"sources":sources,
                "has_draft":draft is not None,"current_draft_id":draft["id"] if draft else None,
                "note":"Локальный план-подсказка, а не написанная глава: доказательства только из "
                       "принятых частей, подтверждённого канона и явно обозначенных авторских планов. "
                       "Текущий черновик не анализируется, роман не изменяется."}
