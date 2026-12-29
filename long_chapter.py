"""Persisted, local chapter plans: planned work, not an accepted story.

One planned scene is linked to one manuscript part. Existing parts remain
untouched. Only an explicit continuation creates the next empty draft, and
existing acceptance/model-preview workflows remain the sole writing gates.
"""
from __future__ import annotations

import hashlib
import json
import re
import time

from knowledge import _words,_score

WORD=re.compile(r"[^\W_]+(?:[-’'][^\W_]+)*",re.UNICODE)
NOTICE=(
    "План главы — авторская подсказка, а не утверждённые события. Одна запланированная сцена "
    "связана с одной частью рукописи. Новая часть создаётся только по явной команде. "
    "Слова считаются по сохранённому тексту (не по ответу модели и не по числу запросов). "
    "Цели по объёму ориентировочные; генерация не гарантирует 9–11 тысяч слов. "
    "Принятие текста и канона остаётся за автором."
)
SCENE_BEATS=(
    ("Вход в главу","Покажи конкретное последствие предыдущего принятого события или отправную точку замысла. Задай перспективу и место.",86),
    ("Цель героя","Дай герою ближайшую цель. Пусть она проявится через действие, а не пересказ мыслей.",92),
    ("Предыдущее обещание","Если уместно, вернись к открытой авторской нити из опор главы. Не разрешай её без основания.",93),
    ("Другие участники","Покажи самостоятельную цель другого персонажа и то, как она пересекается с целью героя.",95),
    ("Первое препятствие","Введи конкретное препятствие из авторского замысла; сохрани установленные правила мира.",105),
    ("Решение","Пусть герой сделает осознанный выбор, а не просто ждёт развития событий.",105),
    ("Реакция на поступок","Покажи индивидуальную реакцию и изменение положения; не повторяй эмоции шаблоном.",101),
    ("Живой разговор","Диалог с разными намерениями, голосами и знаниями. Не разъясняй вслух то, что все уже знают.",95),
    ("Изменение условий","Усложни ситуацию причинно: новая информация или последствие уже сделанного выбора.",111),
    ("Уточнение риска","Проверь цену действия и физические, социальные или эмоциональные ограничения героев.",100),
    ("Поворот середины","Если авторский замысел допускает поворот, подготовь его существующей деталью; не выдумывай прежний факт.",117),
    ("Внутреннее решение","Дай персонажу время осознать последствия и выбрать следующий ход.",91),
    ("Развитие отношения","Продвинь доверие, конфликт или близость через конкретный поступок, без внезапного изменения чувств.",98),
    ("Новая попытка","Свяжи новые действия с тем, чему герой действительно научился; учитывай прежние ошибки.",108),
    ("Ответ мира","Покажи правдоподобный ответ окружающих, правил и обстоятельств.",102),
    ("Нить сюжета","Сдвинь вперёд выбранную авторскую линию, не подменяя её уже состоявшимся событием.",103),
    ("Усиление ставки","Уточни, чем рискуют герои и почему невозможно просто вернуться в исходное состояние.",111),
    ("Решающий выбор","Пусть поворот зависит от выбора персонажа; альтернативный ход должен иметь другую цену.",115),
    ("Проверка выбора","Проведи решение через препятствие и последствия, сохраняя физическую и временную непрерывность.",107),
    ("Кульминационный момент","Разреши основной конфликт главы настолько, насколько это следует из замысла; не закрывай все линии романа.",120),
    ("Непосредственный итог","Покажи результат события, новое положение и его цену. Избегай повторного разъяснения кульминации.",103),
    ("Реакции участников","Дай второстепенным героям собственные реакции и возможные вопросы.",91),
    ("Эмоциональная пауза","Сохрани последствия и отношения; спокойная сцена должна содержать изменение понимания или решения.",84),
    ("Переход","Обозначь, что осталось неясным и какой новый шаг стал возможен. Не обещай будущий факт.",85),
    ("Завершение главы","Заверши на конкретном образе или изменении, естественно ведущем в следующую главу.",88),
)


def _id(value):
    if type(value) is not int or not 1<=value<=2**63-1:
        raise ValueError("Неверный номер записи")
    return value


def _text(value,label,limit,empty=False):
    if not isinstance(value,str) or len(value)>limit or "\0" in value or (not empty and not value.strip()):
        raise ValueError(f"{label}: {'до' if empty else 'от 1 до'} {limit} символов")
    return value.strip()


def _wordcount(text):
    return sum(1 for _ in WORD.finditer(text))


def _digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode("utf-8")).hexdigest()


def _premise_digest(n):
    return _digest([n["premise"],n["base_canon"]])


def _arc_digest(r):
    return _digest({k:r.get(k) for k in ("title","goal","obstacle","payoff","status","from_chapter","to_chapter")})


def _hook_digest(r):
    return _digest({k:r.get(k) for k in ("title","detail","kind","status","opened_part_id","target_chapter","resolved_part_id")})


def _rank(query,text):
    return _score(query,text) if query else 0


def _allocations(target,weights):
    total=sum(weights)
    quotas=[divmod(target*w,total) for w in weights]
    values=[q for q,_ in quotas]
    remaining=target-sum(values)
    order=sorted(range(len(values)),key=lambda i:(-quotas[i][1],i))
    for i in order[:remaining]:
        values[i]+=1
    return values


def _outline(count,target,has_history):
    # Deterministic evenly spaced selection of the authoring beats, including
    # the first and final beats, then exact largest-remainder word allocation.
    indices=[i*(len(SCENE_BEATS)-1)//(count-1) for i in range(count)]
    chosen=[SCENE_BEATS[i] for i in indices]
    goals=_allocations(target,[r[2] for r in chosen])
    out=[]
    for j,(title,intent,_) in enumerate(chosen,1):
        if j==1 and not has_history:
            intent="Введи ситуацию из авторского замысла, перспективу героя и конкретную ближайшую цель. Не придумывай предыдущие события."
        out.append({"ordinal":j,"title":title,"intent":intent,"target_words":goals[j-1]})
    return out


def _progress(scenes,target,scene_count):
    actual=sum(s["actual_words"] for s in scenes)
    accepted=sum(s["actual_words"] for s in scenes if s["status"]=="accepted")
    draft=sum(s["actual_words"] for s in scenes if s["status"]=="draft")
    completed=sum(s["status"]=="accepted" for s in scenes)
    return {"target_words":target,"written_words":actual,"accepted_words":accepted,
            "draft_words":draft,"accepted_scenes":completed,
            "linked_scenes":sum(s["status"] in ("accepted","draft") for s in scenes),
            "scene_count":scene_count,"remaining_words":max(0,target-actual),
            "percent":min(100,round(actual/target*100,1)),"target_reached":actual>=target}


class LongChapterMixin:
    def init_long_chapters(self,c):
        c.executescript("""
        CREATE TABLE IF NOT EXISTS long_chapters(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          novel_id INTEGER NOT NULL REFERENCES novels(id),chapter INTEGER NOT NULL,
          title TEXT NOT NULL,target_words INTEGER NOT NULL CHECK(target_words BETWEEN 9000 AND 11000),
          scene_count INTEGER NOT NULL CHECK(scene_count BETWEEN 15 AND 25),
          intent TEXT NOT NULL,basis TEXT NOT NULL,
          created_from_part_id INTEGER NOT NULL REFERENCES novel_parts(id),
          status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','stopped')),
          revision INTEGER NOT NULL DEFAULT 1,created INTEGER NOT NULL,updated INTEGER NOT NULL,
          UNIQUE(novel_id,chapter)
        );
        CREATE TABLE IF NOT EXISTS long_chapter_scenes(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          plan_id INTEGER NOT NULL REFERENCES long_chapters(id),
          ordinal INTEGER NOT NULL,title TEXT NOT NULL,intent TEXT NOT NULL,
          target_words INTEGER NOT NULL CHECK(target_words>0),
          part_id INTEGER UNIQUE REFERENCES novel_parts(id),
          UNIQUE(plan_id,ordinal)
        );
        CREATE INDEX IF NOT EXISTS long_chapter_scope ON long_chapters(novel_id,chapter);
        """)

    def _long_latest(self,c,novel_id):
        return c.execute("SELECT * FROM novel_parts WHERE novel_id=? ORDER BY chapter DESC,part DESC LIMIT 1",(novel_id,)).fetchone()

    def _long_plan(self,c,novel_id,chapter):
        return c.execute("SELECT * FROM long_chapters WHERE novel_id=? AND chapter=?",(novel_id,chapter)).fetchone()

    def _long_scenes(self,c,plan):
        rows=c.execute("""SELECT s.*,p.revision AS part_revision,p.status AS part_status,
                  p.title AS part_title,p.body AS part_body,p.part AS part_number
                  FROM long_chapter_scenes s
                  LEFT JOIN novel_parts p ON p.id=s.part_id AND p.novel_id=? AND p.chapter=?
                  WHERE s.plan_id=? ORDER BY s.ordinal""",
                  (plan["novel_id"],plan["chapter"],plan["id"]))
        out=[]
        for r in rows:
            status=r["part_status"] or ("missing" if r["part_id"] is not None else "planned")
            out.append({"id":r["id"],"ordinal":r["ordinal"],"title":r["title"],"intent":r["intent"],
                        "target_words":r["target_words"],"part_id":r["part_id"],"status":status,
                        "part_revision":r["part_revision"],"part_title":r["part_title"],"part_number":r["part_number"],
                        "actual_words":_wordcount(r["part_body"] or "")})
        return out

    def _long_basis(self,c,n,cutoff,intent):
        """Freeze only source references available before the selected moment."""
        query=set(sorted(set(_words(intent+" "+n["premise"])))[:80])
        sources=[]
        accepted=list(c.execute("""SELECT id,chapter,part,title,summary,revision FROM novel_parts
            WHERE novel_id=? AND status='accepted' AND (chapter<? OR (chapter=? AND part<?))
            ORDER BY chapter DESC,part DESC LIMIT 3""",(n["id"],cutoff[0],cutoff[0],cutoff[1])))
        for r in accepted:
            sources.append({"kind":"accepted","part_id":r["id"],"chapter":r["chapter"],"part":r["part"],
                "revision":r["revision"],"title":r["title"],"excerpt":r["summary"][:430],
                "label":f"Глава {r['chapter']}, часть {r['part']}"})
        canon,_=self._canon(c,n,cutoff)
        for v in sorted(canon.values(),key=lambda x:(_rank(query,x["key"]+" "+x["value"]),x["part_id"] or 0),reverse=True)[:3]:
            source={"kind":"canon","part_id":v["part_id"],"title":v["key"],"excerpt":v["value"][:300],"label":v["source"]}
            if v["part_id"] is not None:
                p=self._part(c,n["id"],v["part_id"])
                source.update(chapter=p["chapter"],part=p["part"],revision=p["revision"])
            sources.append(source)
        # World lines and open hooks are author planning notes, never already
        # realised events. Use the same historic cutoff for source revalidation.
        world=self._world_rows(c,n["id"],cutoff)
        arcs=[r for r in world.get("arc",[]) if r.get("active") and r["status"] in ("planned","active")
              and r["from_chapter"]<=cutoff[0]<=r["to_chapter"]]
        arcs.sort(key=lambda r:(_rank(query,r["title"]+" "+r["goal"]+" "+r["obstacle"]),r["status"]=="active",r["id"]),reverse=True)
        for r in arcs[:2]:
            sources.append({"kind":"arc","record_id":r["id"],"title":r["title"],"label":"Авторский план линии",
                            "excerpt":(r["goal"] or r["obstacle"] or r["title"])[:300],
                            "provenance":"author_plan","fingerprint":_arc_digest(r)})
        life,_,_=self._life_project(c,n["id"],cutoff)
        hooks=[r for r in life.get("hook",[]) if r.get("active") and r["status"] in ("open","planned") and
               (r["target_chapter"] is None or r["target_chapter"]<=cutoff[0])]
        hooks.sort(key=lambda r:(_rank(query,r["title"]+" "+r["detail"]),r["status"]=="open",r["id"]),reverse=True)
        for r in hooks[:2]:
            source={"kind":"hook","record_id":r["id"],"title":r["title"],"excerpt":(r["detail"] or r["title"])[:300],
                    "label":"Открытая нить / план автора","provenance":r["provenance"],"fingerprint":_hook_digest(r)}
            if r.get("opening_source"):
                source.update({k:r["opening_source"][k] for k in ("part_id","chapter","part","revision")})
            sources.append(source)
        return {"cutoff":list(cutoff),"premise_hash":_premise_digest(n),"sources":sources}

    def _long_basis_view(self,c,n,plan):
        basis=json.loads(plan["basis"])
        stale=[]
        if basis["premise_hash"]!=_premise_digest(n):
            stale.append({"kind":"premise","label":"Изменён замысел или исходный канон"})
        sources=[]
        cutoff=tuple(basis["cutoff"])
        arc_ids={s["record_id"] for s in basis["sources"] if s["kind"]=="arc"}
        hook_ids={s["record_id"] for s in basis["sources"] if s["kind"]=="hook"}
        arcs={r["id"]:r for r in self._world_rows(c,n["id"],cutoff)["arc"] if r.get("active")} if arc_ids else {}
        if hook_ids:
            life,_,_=self._life_project(c,n["id"],cutoff)
            hooks={r["id"]:r for r in life["hook"] if r.get("active")}
        else:
            hooks={}
        for source in basis["sources"]:
            v={k:x for k,x in source.items() if k!="fingerprint"}
            ok=True
            if source.get("part_id") is not None:
                r=c.execute("SELECT chapter,part,revision,status FROM novel_parts WHERE novel_id=? AND id=?",
                            (n["id"],source["part_id"])).fetchone()
                ok=bool(r and r["status"]=="accepted" and r["revision"]==source["revision"] and
                        (r["chapter"],r["part"])<cutoff)
            if source["kind"]=="canon" and source.get("part_id") is None:
                ok=ok and basis["premise_hash"]==_premise_digest(n)
            if source["kind"]=="arc":
                r=arcs.get(source["record_id"])
                ok=ok and bool(r and _arc_digest(r)==source["fingerprint"])
            if source["kind"]=="hook":
                r=hooks.get(source["record_id"])
                ok=ok and bool(r and _hook_digest(r)==source["fingerprint"])
            v["active"]=ok
            if not ok:
                stale.append({k:x for k,x in v.items() if k not in ("excerpt","active")})
                # Do not present an invalidated quotation as current evidence.
                v["excerpt"]=""
                v["reason"]="Источник изменён, недоступен или больше не принят"
            sources.append(v)
        return sources,stale

    def _long_snapshot(self,c,n,p,plan=None):
        if plan is None:
            plan=self._long_plan(c,n["id"],p["chapter"])
        base={"novel_id":n["id"],"novel_revision":n["revision"],"part_id":p["id"],"revision":p["revision"],
              "notice":NOTICE}
        if not plan:
            return {**base,"plan":None,"scenes":[],"next_scene":None,"progress":{
                "target_words":0,"written_words":0,"accepted_words":0,"draft_words":0,
                "accepted_scenes":0,"linked_scenes":0,"remaining_words":0,"percent":0,"scene_count":0}}
        scenes=self._long_scenes(c,plan)
        progress=_progress(scenes,plan["target_words"],plan["scene_count"])
        status="stopped" if plan["status"]=="stopped" else "complete" if progress["accepted_scenes"]==plan["scene_count"] else "active"
        sources,stale=self._long_basis_view(c,n,plan)
        view={k:v for k,v in dict(plan).items() if k!="basis"}
        view.update(status=status,sources=sources,source_stale=bool(stale),stale_sources=stale)
        next_scene=next((s for s in scenes if s["status"]!="accepted"),None) if status=="active" else None
        return {**base,"plan":view,"scenes":scenes,"progress":progress,"next_scene":next_scene}

    def long_chapter_state(self,novel_id,part_id):
        with self.db() as c:
            c.execute("BEGIN")
            n=self._novel(c,novel_id);p=self._part(c,novel_id,part_id)
            return self._long_snapshot(c,n,p)

    def _long_result(self,novel_id,part_id):
        return {**self.long_chapter_state(novel_id,part_id),"part":self.novel_part(novel_id,part_id)}

    def _long_insert_part(self,c,plan,scene):
        # Caller holds lock / write transaction and has validated the next slot.
        if scene["part_id"] is not None:
            raise ValueError("Сцена уже связана с частью")
        if c.execute("SELECT COUNT(*) FROM novel_parts WHERE novel_id=?",(plan["novel_id"],)).fetchone()[0]>=2000:
            raise ValueError("Лимит частей романа — 2000")
        latest=self._long_latest(c,plan["novel_id"])
        if latest and latest["status"]!="accepted":
            raise ValueError("Сначала прими текущую часть")
        if latest and latest["chapter"] not in (plan["chapter"]-1,plan["chapter"]):
            raise ValueError("План относится не к текущей главе")
        number=latest["part"]+1 if latest and latest["chapter"]==plan["chapter"] else 1
        now=int(time.time())
        id=c.execute("""INSERT INTO novel_parts(novel_id,chapter,part,title,intent,created,updated)
                        VALUES(?,?,?,?,?,?,?)""",
                     (plan["novel_id"],plan["chapter"],number,scene["title"],scene["intent"],now,now)).lastrowid
        if c.execute("UPDATE long_chapter_scenes SET part_id=? WHERE id=? AND part_id IS NULL",(id,scene["id"])).rowcount!=1:
            raise ValueError("Сцена уже изменена")
        return id

    def long_chapter_create(self,novel_id,part_id,target_words=10000,scene_count=20,intent=""):
        if type(target_words) is not int or not 9000<=target_words<=11000:
            raise ValueError("Цель главы — от 9000 до 11000 слов")
        if type(scene_count) is not int or not 15<=scene_count<=25:
            raise ValueError("Количество сцен — от 15 до 25")
        intent=_text(intent,"Замысел главы",4000,True)
        with self.lock:
            with self.db() as c:
                c.execute("BEGIN IMMEDIATE");n=self._novel(c,novel_id);p=self._part(c,novel_id,part_id)
                latest=self._long_latest(c,novel_id);chapter=p["chapter"]
                # If an earlier accepted anchor retried creation after a lost
                # response, only the immediate first linked draft may be returned.
                if latest["id"]!=part_id:
                    retry=c.execute("""SELECT l.* FROM long_chapters l JOIN long_chapter_scenes s ON s.plan_id=l.id
                        WHERE l.novel_id=? AND l.created_from_part_id=? AND l.chapter=? AND s.ordinal=1 AND s.part_id=?
                        AND l.status='active'""",(novel_id,part_id,latest["chapter"],latest["id"])).fetchone()
                    if not (retry and latest["status"]=="draft" and retry["target_words"]==target_words and retry["scene_count"]==scene_count
                            and (not intent or intent==retry["intent"])):
                        raise ValueError("Открой последнюю часть романа")
                    result_id=latest["id"]
                else:
                    existing=self._long_plan(c,novel_id,chapter)
                    if existing and existing["status"]=="active" and (p["status"]=="draft" or
                            any(s["status"]!="accepted" for s in self._long_scenes(c,existing))):
                        if existing["target_words"]!=target_words or existing["scene_count"]!=scene_count or (intent and existing["intent"]!=intent):
                            raise ValueError("У главы уже есть действующий план; новые параметры его не заменяют")
                        result_id=part_id
                    else:
                        if p["status"]=="draft":
                            if existing:
                                raise ValueError("У текущей главы уже есть остановленный план; пиши вручную или начни новую главу после принятия части.")
                            chapter_parts=list(c.execute("SELECT * FROM novel_parts WHERE novel_id=? AND chapter=? ORDER BY part",
                                                         (novel_id,chapter)))
                            cutoff=(chapter,p["part"])
                        elif p["status"]=="accepted":
                            chapter+=1;chapter_parts=[];cutoff=(chapter,1)
                        else:
                            raise ValueError("Неизвестное состояние части")
                        if chapter>2000:
                            raise ValueError("Лимит глав романа — 2000")
                        if len(chapter_parts)>scene_count:
                            raise ValueError("В главе уже больше частей, чем выбранных сцен; увеличь число сцен")
                        count=c.execute("SELECT COUNT(*) FROM novel_parts WHERE novel_id=?",(novel_id,)).fetchone()[0]
                        if count+scene_count-len(chapter_parts)>2000:
                            raise ValueError("В романе недостаточно свободных частей для всех сцен плана")
                        if self._long_plan(c,novel_id,chapter):
                            raise ValueError("Для этой главы уже существует план")
                        chosen_intent=intent or (p["intent"] if p["status"]=="draft" else "") or "Продолжи авторский замысел и последствия принятых сцен."
                        basis=self._long_basis(c,n,cutoff,chosen_intent)
                        outline=_outline(scene_count,target_words,any(x["kind"]=="accepted" for x in basis["sources"]))
                        # Existing accepted/draft parts are adopted safely, not
                        # rewritten. Their own text/title/intent always win.
                        now=int(time.time());label=next((x["title"] for x in basis["sources"] if x["kind"]=="arc"),"План главы")
                        plan_id=c.execute("""INSERT INTO long_chapters(novel_id,chapter,title,target_words,scene_count,intent,basis,
                                  created_from_part_id,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                                  (novel_id,chapter,label[:150],target_words,scene_count,chosen_intent,
                                   json.dumps(basis,ensure_ascii=False),part_id,now,now)).lastrowid
                        for i,s in enumerate(outline):
                            adopted=chapter_parts[i] if i<len(chapter_parts) else None
                            scene_title=adopted["title"] if adopted else s["title"]
                            scene_intent=adopted["intent"] or s["intent"] if adopted else s["intent"]
                            c.execute("""INSERT INTO long_chapter_scenes(plan_id,ordinal,title,intent,target_words,part_id)
                              VALUES(?,?,?,?,?,?)""",(plan_id,s["ordinal"],scene_title,scene_intent,s["target_words"],
                                                       adopted["id"] if adopted else None))
                        if chapter_parts:
                            result_id=part_id
                        else:
                            plan=self._long_plan(c,novel_id,chapter)
                            first=self._long_scenes(c,plan)[0]
                            result_id=self._long_insert_part(c,plan,first)
                        c.execute("UPDATE novels SET revision=revision+1,updated=? WHERE id=?",(now,novel_id))
            return self._long_result(novel_id,result_id)

    def long_chapter_next(self,novel_id,part_id,revision):
        revision=_id(revision)
        with self.lock:
            with self.db() as c:
                c.execute("BEGIN IMMEDIATE");n=self._novel(c,novel_id);p=self._part(c,novel_id,part_id)
                if p["revision"]!=revision:
                    raise ValueError("Часть изменена. Открой актуальную версию.")
                plan=self._long_plan(c,novel_id,p["chapter"])
                if not plan or plan["status"]!="active":
                    raise ValueError("Нет действующего плана главы")
                latest=self._long_latest(c,novel_id)
                state=self._long_snapshot(c,n,p,plan)
                if state["plan"]["source_stale"]:
                    raise ValueError("Опоры плана изменились. Обнови их перед продолжением.")
                scenes=state["scenes"]
                current=next((s for s in scenes if s["part_id"]==part_id),None)
                if not current:
                    raise ValueError("Часть не связана с планом")
                if p["id"]!=latest["id"]:
                    index=current["ordinal"]
                    following=scenes[index] if index<len(scenes) else None
                    if p["status"]=="accepted" and following and following["part_id"]==latest["id"] and following["status"]=="draft":
                        # Only the immediate next draft qualifies as retry.
                        result_id=latest["id"]
                    else:
                        raise ValueError("Открой последнюю часть романа")
                elif p["status"]=="draft":
                    if state["next_scene"] and state["next_scene"]["part_id"]!=part_id:
                        raise ValueError("Порядок связанных сцен нарушен; открой незавершённую часть")
                    result_id=part_id
                elif state["plan"]["status"]=="complete":
                    result_id=part_id
                else:
                    next_scene=state["next_scene"]
                    if not next_scene or next_scene["status"]!="planned" or next_scene["ordinal"]!=current["ordinal"]+1:
                        raise ValueError("Следующая сцена недоступна; проверь последовательность")
                    result_id=self._long_insert_part(c,plan,next_scene)
                    now=int(time.time())
                    c.execute("UPDATE long_chapters SET revision=revision+1,updated=? WHERE id=?",(now,plan["id"]))
                    c.execute("UPDATE novels SET revision=revision+1,updated=? WHERE id=?",(now,novel_id))
            return self._long_result(novel_id,result_id)

    def long_chapter_guard(self,c,novel_id,last,next_chapter):
        """Called inside ordinary part insertion to prevent bypassing the plan."""
        if last is None:
            return
        plan=self._long_plan(c,novel_id,last["chapter"])
        if not plan or plan["status"]=="stopped":
            return
        unfinished=any(s["status"]!="accepted" for s in self._long_scenes(c,plan))
        if unfinished:
            raise ValueError("Глава имеет незавершённый план. Выбери «Продолжить роман» либо явно останови план.")
        if not next_chapter:
            raise ValueError("Все сцены главы приняты. Начни новую главу или останови план, чтобы писать дополнительные части вручную.")

    def _long_editable_plan(self,c,novel_id,part_id,revision):
        n=self._novel(c,novel_id);p=self._part(c,novel_id,part_id)
        if p["revision"]!=_id(revision):
            raise ValueError("Часть изменена")
        latest=self._long_latest(c,novel_id)
        if latest["id"]!=p["id"]:
            raise ValueError("Открой последнюю часть романа")
        plan=self._long_plan(c,novel_id,p["chapter"])
        if not plan:
            raise ValueError("План главы не найден")
        return n,p,plan

    def long_chapter_stop(self,novel_id,part_id,revision):
        with self.lock:
            with self.db() as c:
                c.execute("BEGIN IMMEDIATE")
                n,p,plan=self._long_editable_plan(c,novel_id,part_id,revision)
                if plan["status"]!="stopped":
                    now=int(time.time())
                    c.execute("UPDATE long_chapters SET status='stopped',revision=revision+1,updated=? WHERE id=?",(now,plan["id"]))
                    c.execute("UPDATE novels SET revision=revision+1,updated=? WHERE id=?",(now,novel_id))
            return self._long_result(novel_id,part_id)

    def long_chapter_refresh(self,novel_id,part_id,revision):
        with self.lock:
            with self.db() as c:
                c.execute("BEGIN IMMEDIATE");n,p,plan=self._long_editable_plan(c,novel_id,part_id,revision)
                if plan["status"]!="active":
                    raise ValueError("Остановленный план не меняется")
                cutoff=(p["chapter"],p["part"]+(1 if p["status"]=="accepted" else 0))
                basis=self._long_basis(c,n,cutoff,plan["intent"])
                now=int(time.time())
                c.execute("UPDATE long_chapters SET basis=?,revision=revision+1,updated=? WHERE id=?",
                          (json.dumps(basis,ensure_ascii=False),now,plan["id"]))
                c.execute("UPDATE novels SET revision=revision+1,updated=? WHERE id=?",(now,novel_id))
            return self._long_result(novel_id,part_id)

    def long_chapter_scene_save(self,novel_id,part_id,id,revision,title,intent):
        title=_text(title,"Название сцены",150);intent=_text(intent,"Задание сцены",1500)
        revision=_id(revision);id=_id(id)
        with self.lock:
            with self.db() as c:
                c.execute("BEGIN IMMEDIATE");self._novel(c,novel_id);p=self._part(c,novel_id,part_id)
                if self._long_latest(c,novel_id)["id"]!=part_id:
                    raise ValueError("Открой последнюю часть романа")
                plan=self._long_plan(c,novel_id,p["chapter"])
                if not plan or plan["status"]!="active" or plan["revision"]!=revision:
                    raise ValueError("План изменён")
                row=c.execute("SELECT * FROM long_chapter_scenes WHERE id=? AND plan_id=?",(id,plan["id"])).fetchone()
                if not row or row["part_id"] is not None:
                    raise ValueError("Менять можно только ещё не начатую сцену")
                if (title,intent)!=(row["title"],row["intent"]):
                    now=int(time.time());c.execute("UPDATE long_chapter_scenes SET title=?,intent=? WHERE id=?",(title,intent,id))
                    c.execute("UPDATE long_chapters SET revision=revision+1,updated=? WHERE id=?",(now,plan["id"]))
                    c.execute("UPDATE novels SET revision=revision+1,updated=? WHERE id=?",(now,novel_id))
            return self._long_result(novel_id,part_id)

    def _long_context_sources(self,c,n,p,active,current,question):
        before=(p["chapter"],p["part"])
        eligible=[{k:v for k,v in s.items() if k not in ("active","reason")} for s in active["sources"]
                  if s["active"] and (s.get("chapter") is None or (s["chapter"],s["part"])<before)]
        # Historical anchors stay visible in the local plan, but only current
        # effective facts and still-open planning lines enter a generation.
        canon,_=self._canon(c,n,before)
        if any(s["kind"]=="hook" for s in eligible):
            life,_,_=self._life_project(c,n["id"],before)
            hook_ids={r["id"] for r in life.get("hook",[]) if r.get("active") and r["status"] in ("open","planned")}
        else:
            hook_ids=set()
        if any(s["kind"]=="arc" for s in eligible):
            arc_ids={r["id"] for r in self._world_rows(c,n["id"],before).get("arc",[]) if r.get("active") and
                     r["status"] in ("planned","active") and r["from_chapter"]<=p["chapter"]<=r["to_chapter"]}
        else:
            arc_ids=set()
        groups={kind:[] for kind in ("accepted","canon","arc","hook")}
        for source in eligible:
            kind=source["kind"]
            if kind=="canon":
                key=" ".join(source["title"].casefold().replace("ё","е").split());current_fact=canon.get(key)
                if (not current_fact or current_fact["part_id"]!=source.get("part_id") or
                    not current_fact["value"].startswith(source["excerpt"])):
                    continue
            if kind=="hook" and source["record_id"] not in hook_ids:
                continue
            if kind=="arc" and source["record_id"] not in arc_ids:
                continue
            groups[kind].append(source)
        query=set(sorted(set(_words(question+" "+p["intent"]+" "+current["intent"])))[:80])
        def rank(s):
            return (_rank(query,s["title"]+" "+s["excerpt"]),s.get("chapter") or 0,s.get("part") or 0,
                    s.get("record_id") or s.get("part_id") or 0)
        for group in groups.values():
            group.sort(key=rank,reverse=True)
        scene_label=current["title"].casefold().replace("ё","е")
        if "обещан" in scene_label:
            priority=("hook","accepted","arc","canon")
        elif any(x in scene_label for x in ("поворот","кульмина","нить","решающ")):
            priority=("arc","hook","accepted","canon")
        elif any(x in scene_label for x in ("провер","риска","условий","ставки")):
            priority=("canon","accepted","arc","hook")
        else:
            priority=("accepted","arc","hook","canon")
        # Give different source categories a chance before filling with several
        # summaries. Selection is bounded, validity was checked on full basis.
        selected=[groups[k].pop(0) for k in priority if groups[k]]
        more=sorted((r for group in groups.values() for r in group),key=rank,reverse=True)
        for source in (selected+more)[:4]:
            excerpt=source["excerpt"]
            if len(excerpt)>200:
                source["excerpt"]=excerpt[:200]
                source["truncated"]=True
        return (selected+more)[:4]

    def long_chapter_context(self,c,n,p,question):
        """Bounded current-scene projection. Future scene descriptions stay local."""
        plan=self._long_plan(c,n["id"],p["chapter"])
        if not plan:
            return {"status":"none","source_stale":False,"scene":None,"notice":"Нет плана текущей главы."}
        state=self._long_snapshot(c,n,p,plan)
        active=state["plan"]
        current=next((s for s in state["scenes"] if s["part_id"]==p["id"]),None)
        prefix=[s for s in state["scenes"] if current and s["ordinal"]<=current["ordinal"]]
        context_progress=_progress(prefix,plan["target_words"],plan["scene_count"])
        context_progress["scope"]="through_current_scene" if current else "no_linked_scene"
        context_status="stopped" if active["status"]=="stopped" else (
            "complete" if context_progress["accepted_scenes"]==plan["scene_count"] else "active")
        base={"status":context_status,"source_stale":active["source_stale"],"chapter":plan["chapter"],
              "scene_count":plan["scene_count"],"target_words":plan["target_words"],
              "scene":None,"progress":context_progress,"notice":NOTICE}
        if active["status"]=="stopped" or active["source_stale"] or current is None:
            base["notice"]="План остановлен, не связан с этой частью или его опоры устарели. Не используй его как контекст."
            return base
        sources=self._long_context_sources(c,n,p,active,current,question)
        base.update(scene={k:current[k] for k in ("ordinal","title","intent","target_words","actual_words","part_id")},
                    author_intent=plan["intent"][:700],sources=sources[:4])
        base["scene"]["intent"]=base["scene"]["intent"][:700]
        base["scene"]["remaining_words"]=max(0,current["target_words"]-current["actual_words"])
        # Keep payload small enough for existing exact preview budget.
        while len(json.dumps(base,ensure_ascii=False))>3600 and base["sources"]:
            base["sources"].pop()
        return base
