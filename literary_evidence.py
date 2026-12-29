"""Local provenance and revision comparison for the studio.

An exact quotation match verifies only the quoted text, never the truth of a
model's interpretation. Author-approved facts stay separate from suggestions.
"""
from __future__ import annotations
import json,re,time

SOURCE_RE=re.compile(r'\[SRC:([A-Za-z0-9_:-]{1,60})\]\s*[«"]([^»"\n]{1,240})[»"]')
def clean_quote(s):return " ".join(s.split())

def build_review_sources(data):
    """Bounded, individually identifiable text actually shown to reviewers."""
    sources=[]
    def add(id,label,text,limit):
        if not isinstance(text,str) or not text.strip():return
        sources.append({"id":id,"label":label,"text":text[:limit],"truncated":len(text)>limit})
    add("DRAFT","Выдержка текущего черновика",data.get("draft_excerpt",""),1800)
    for i,x in enumerate(data.get("canon",[])[:12],1):
        add("C"+str(i),x["source"],x["key"]+": "+x["value"],500)
    # Include the actual structured world/first-contact records before elective
    # summaries, with an explicit distinction between author plans and evidence.
    for r in data.get("realism",{}).get("records",[])[:8]:
        source=r.get("source") or {}
        label=source.get("label","") if isinstance(source,dict) else str(source)
        if isinstance(source,dict) and source.get("chapter") is not None:
            label=label or f"Глава {source['chapter']}, часть {source['part']} · редакция {source.get('revision','?')}"
        provenance={"author_plan":"Авторский план (не событие)","author_baseline":"Авторская установка","author_hypothesis":"Гипотеза / неподтверждённое сведение","subjective_memory":"Субъективное воспоминание","accepted_annotation":"Авторская запись из принятой части"}
        label=(label+" · " if label else "")+provenance.get(r.get("provenance"),"Авторская запись")
        details={k:v for k,v in r.items() if k in ("label","kind","values","provenance","character_names","part_id")}
        add("R"+str(r.get("id","")),label or str(r.get("provenance") or "Авторская запись / план"),json.dumps(details,ensure_ascii=False),540)
    for kind in ("confirmed","hints"):
        for r in data.get("auto_memory",{}).get(kind,[])[:5]:
            src=r.get("source") or {};label=src.get("label") or ("Глава "+str(src.get("chapter","?"))+", часть "+str(src.get("part","?")))
            tag="Подтверждённая аннотация автора" if kind=="confirmed" else "Цитата-подсказка, не канон"
            add("AM"+str(r.get("id","")),tag+" · "+label,r.get("excerpt",""),480)
    for x in data.get("memory",[])[:4]:
        add("P"+str(x["id"]),f"Глава {x['chapter']}, часть {x['part']} · {x['title']}",x["summary"],800)
    for x in data.get("episodes",[])[:4]:
        add("E"+str(x["id"]),f"Рукопись · глава {x['chapter']}, часть {x['part']} · {x['title']}",x["excerpt"],780)
    world=data.get("world",{})
    for k in ("characters","relations","arcs","events","knowledge"):
        for x in world.get(k,[])[:4]:
            source=x.get("source") or {}
            label=source.get("label") if isinstance(source,dict) else str(source)
            if not label:label="Авторская карточка / план"
            useful={key:val for key,val in x.items() if key not in ("id","record_type","source","active")}
            add("W"+k+"_"+str(x.get("id","")),label,json.dumps(useful,ensure_ascii=False),480)
    for k in ("states","hooks","developments","relations"):
        for x in data.get("life",{}).get(k,[])[:3]:
            source=x.get("source") or x.get("opening_source") or {}
            label=source.get("label") if isinstance(source,dict) else str(source)
            useful={key:val for key,val in x.items() if key not in ("id","record_type","source","active")}
            add("L"+k+"_"+str(x.get("id","")),label or "Авторская установка / нить",json.dumps(useful,ensure_ascii=False),480)
    add("LAST","Конец предыдущей принятой части",data.get("previous_tail",""),1000)
    out=[];used=0;seen=set()
    for x in sources:
        if x["id"] in seen:continue
        chars=len(json.dumps(x,ensure_ascii=False))
        if used+chars>10500:continue
        used+=chars;seen.add(x["id"]);out.append(x)
    return out

def verify_quotes(report,sources,answer):
    mapped={r["id"]:r for r in sources}
    mapped["AYAME"]={"id":"AYAME","label":"Черновой результат Аямэ","text":answer}
    rows=[]
    for m in SOURCE_RE.finditer(report):
        id,quote=m.groups();src=mapped.get(id)
        exact=bool(src and clean_quote(quote) in clean_quote(src["text"]))
        rows.append({"source_id":id,"quote":quote,"source_label":src["label"] if src else "Источник отсутствует в переданном контексте","verified":exact})
        if len(rows)>=24:break
    return rows

class LiteraryEvidenceMixin:
    def init_literary_evidence(self,c):
        c.executescript("""
        CREATE TABLE IF NOT EXISTS literary_evidence(
            generation_id TEXT NOT NULL, agent TEXT NOT NULL, value TEXT NOT NULL,
            PRIMARY KEY(generation_id,agent)
        );
        CREATE TABLE IF NOT EXISTS literary_revision_bases(
            generation_id TEXT PRIMARY KEY,body TEXT NOT NULL,revision INTEGER NOT NULL
        );
        """)
    def store_review_evidence(self,c,id,agent,report,sources,answer):
        rows=verify_quotes(report,sources,answer)
        c.execute("INSERT OR REPLACE INTO literary_evidence(generation_id,agent,value) VALUES(?,?,?)",(id,agent,json.dumps(rows,ensure_ascii=False)))
    def editor_summary(self,id):
        if not isinstance(id,str) or not 1<=len(id)<=128:raise ValueError("Неверная генерация")
        with self.db() as c:
            g=c.execute("SELECT id,status,error FROM novel_generations WHERE id=?",(id,)).fetchone()
            if not g:raise ValueError("Генерация не найдена")
            steps=[x for x in self._literary_steps(c,id) if x["agent"]!="writer"]
            for x in steps:
                evidence=c.execute("SELECT value FROM literary_evidence WHERE generation_id=? AND agent=?",(id,x["agent"])).fetchone()
                x["evidence"]=json.loads(evidence["value"]) if evidence else []
            done=sum(x["status"]=="complete" for x in steps)
            matches=sum(e["verified"] for x in steps for e in x["evidence"])
            citations=sum(len(x["evidence"]) for x in steps)
            return {"status":g["status"],"error":g["error"],"reviewers":steps,"completed":done,"total":len(steps),
                    "citations":citations,"verified_quotes":matches,
                    "note":"Совпадение цитаты означает только наличие фрагмента в переданном контексте. Вывод модели требует авторской оценки; доклады не изменяют канон."}
    def generation_comparison(self,id,against="candidate"):
        if not isinstance(id,str) or not 1<=len(id)<=128 or against not in ("candidate","current"):raise ValueError("Неверный выбор сравнения")
        with self.db() as c:
            row=c.execute("SELECT g.*,b.body AS base_body FROM novel_generations g JOIN literary_revision_bases b ON b.generation_id=g.id WHERE g.id=? AND g.status='complete'",(id,)).fetchone()
            if not row or row["mode"]=="review":raise ValueError("Нет сохранённого черновика для сравнения")
            candidate=(row["base_body"]+"\n\n"+row["answer"]).strip() if row["mode"]=="continue" else row["answer"]
            p=self._part(c,row["novel_id"],row["part_id"])
            if against=="current":
                if not row["applied"]:raise ValueError("Сначала внеси результат в рукопись")
                before,after=candidate,p["body"]
            else:before,after=row["base_body"],candidate
            diff=self.scene_diff(before,after)
            return {"id":id,"against":against,"applied":bool(row["applied"]),"changed":before!=after,"before_label":"Авторский кандидат" if against=="current" else "Исходный черновик","after_label":"Текущая рукопись" if against=="current" else "Предложенная версия","diff":diff}
    def save_edit_lesson(self,id,text):
        if not isinstance(text,str) or not 1<=len(text.strip())<=600:raise ValueError("Сформулируй, какой приём сохранить")
        with self.lock:
            comparison=self.generation_comparison(id,"current")
            if not comparison["changed"]:raise ValueError("После применения кандидата правок ещё нет")
            changes=[op for op in comparison["diff"]["operations"] if op.get("type")!="equal"]
            snippets=[]
            for op in changes[:2]:
                before=str(op.get("before",""))[:90];after=str(op.get("after",""))[:90]
                snippets.append("Было: "+before+" → стало: "+after)
            note=text.strip()+"\nПодтверждённая правка: "+"; ".join(snippets)
            return self.save_literary_lesson(id,"helped",note[:1000])
