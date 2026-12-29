"""Local, reversible character preferences and explicit fictional scene continuity."""
from __future__ import annotations
import hashlib, json, re, time
from core import kernel, PERSONA_STYLES

KINDS={"voice":"Манера речи","scene":"Подача сцен","habit":"Привычки общения"}
MODES={"auto","chat","scene"}

# Prefer a direct task over accidental roleplay keywords: a request about a
# scene in a novel isn't the user's interpersonal scene.
WORK=re.compile(r"\b(?:проект\w*|код\w*|файл\w*|документ\w*|репозитор\w*|ссылк\w*|тест\w*|ошиб\w*|проверь|найди|рассчитай|переведи|план\w*|роман\w*|глав[ауые]\w*|книг\w*|интернет\w*|дизайн\w*)\b",re.I)
SCENE=re.compile(r"^(?:\s*\*\s*)?(?:я\s+)?(?:(?:осторожно|нежно|мягко|тихо|медленно|легонько)\s+)?(?:подош[её]л\s+к\s+тебе|подхожу\s+к\s+тебе|обнял\s+тебя|обнимаю\s+тебя|(?:взял|беру)\s+(?:тебя\s+за\s+руку|твою\s+руку)|поцеловал\s+тебя|сажусь\s+рядом\s+с\s+тобой|сел\s+рядом\s+с\s+тобой|погладил\s+тебя|протянул\s+тебе\s+руку|улыбнулся\s+тебе)\b",re.I)
EXPLICIT=re.compile(r"^\s*(?:сцена\s*:|ролевая\s+сцена\s*:|продолжи\s+нашу\s+сцену\b|сыграем\s+сцену\b)",re.I)
CONTINUE=re.compile(r"^\s*(?:продолжай|дальше|и\s+что\s+дальше\??|что\s+ты\s+делаешь\??|что\s+ты\s+ответишь\??)[.!?\s]*$",re.I)

def digest(row):
    return hashlib.sha256(json.dumps([row[k] for k in ("id","agent","model","question","answer")],ensure_ascii=False,separators=(",",":")).encode()).hexdigest()

class PersonaMixin:
    def init_persona(self,c):
        c.executescript("""
        CREATE TABLE IF NOT EXISTS persona_messages(
          message_id INTEGER PRIMARY KEY, request_id TEXT NOT NULL, agent TEXT NOT NULL,
          mode TEXT NOT NULL CHECK(mode IN ('chat','scene')));
        CREATE INDEX IF NOT EXISTS persona_messages_request ON persona_messages(agent,request_id);
        CREATE TABLE IF NOT EXISTS persona_lessons(
          id INTEGER PRIMARY KEY, agent TEXT NOT NULL, request_id TEXT NOT NULL, source_hash TEXT NOT NULL,
          kind TEXT NOT NULL, text TEXT NOT NULL, created INTEGER NOT NULL, revoked INTEGER,
          UNIQUE(agent,request_id,kind,text));
        """)
    def persona_instruction(self,agent,mode):
        kernel(agent)
        if mode not in ("chat","scene"):raise ValueError("Неизвестный режим")
        if mode=="chat":return ""
        return ("Художественная сцена общения (не физическое событие). "+PERSONA_STYLES[agent][2]+
          " Описывай только свои вымышленные жесты и реплики, не решай за собеседника. "
          "Разделяй диалог и повествование абзацами, используй конкретные детали и естественный ритм. "
          "Продолжай лишь известное из текущих реплик; не выдумывай прошлое и чужие решения. "
          "Не притворяйся, будто действия, прикосновения или чувства произошли в реальности. "
          "Если пользователь возвращается к работе, отвечай по делу.")
    def persona_mode(self,c,agent,question,mode,include_history,model):
        if mode not in MODES:raise ValueError("Неверный режим общения")
        if mode!="auto":return mode,"Явный выбор хозяина"
        if EXPLICIT.search(question):return "scene","Явное приглашение к художественной сцене"
        if WORK.search(question):return "chat","Рабочий запрос или обсуждение текста"
        if SCENE.search(question):return "scene","Описан художественный жест"
        if include_history and (CONTINUE.fullmatch(question) or re.fullmatch(r"\s*продолжи\s+сцену[.!?\s]*",question,re.I)):
            last=c.execute("""SELECT pm.mode FROM messages m LEFT JOIN persona_messages pm ON pm.message_id=m.id
                               WHERE m.agent=? AND m.model=? AND m.role='assistant' ORDER BY m.id DESC LIMIT 1""",(agent,model)).fetchone()
            if last and last[0]=="scene":return "scene","Продолжение предыдущей выбранной сцены"
        return "chat","Обычное общение"
    def _persona_source(self,c,agent,request_id):
        row=c.execute("SELECT id,agent,model,question,answer FROM requests WHERE id=? AND agent=? AND status='complete'",(request_id,agent)).fetchone()
        if not row or not c.execute("""SELECT 1 FROM persona_messages pm JOIN messages m ON m.id=pm.message_id
                     WHERE pm.agent=? AND pm.request_id=? AND m.role='assistant' AND m.agent=? AND m.text=?""",
                     (agent,request_id,agent,row["answer"])).fetchone():
            raise ValueError("Нужен подтверждённый завершённый ответ личного чата")
        return row
    def _persona_rows(self,c,agent):
        rows=[]
        for r in c.execute("SELECT * FROM persona_lessons WHERE agent=? ORDER BY id DESC LIMIT 200",(agent,)):
            item=dict(r)
            try:valid=digest(self._persona_source(c,agent,r["request_id"]))==r["source_hash"]
            except ValueError:valid=False
            item["active"]=r["revoked"] is None and valid
            item.pop("source_hash",None)
            rows.append(item)
        return rows
    def persona_state(self,agent):
        kernel(agent);label,voice,scene=PERSONA_STYLES[agent]
        with self.db() as c: lessons=self._persona_rows(c,agent)
        return {"agent":agent,"style":{"label":label,"voice":voice,"scene":scene},"lessons":lessons,
          "notice":"Личный стиль устойчив. Уроки — только явные поправки к завершённому ответу; их можно отменить. Это локальные настройки, не переобучение модели."}
    def persona_lesson_save(self,agent,request_id,kind,text):
        kernel(agent)
        if kind not in KINDS or not isinstance(text,str) or not 1<=len(text.strip())<=500 or not isinstance(request_id,str) or len(request_id)>100:
            raise ValueError("Выберите вид урока и поправку (1–500 символов)")
        with self.lock,self.db() as c:
            c.execute("BEGIN IMMEDIATE");row=self._persona_source(c,agent,request_id)
            if c.execute("SELECT COUNT(*) FROM persona_lessons WHERE agent=?",(agent,)).fetchone()[0]>=200:
                raise ValueError("Лимит личных уроков — 200")
            c.execute("""INSERT INTO persona_lessons(agent,request_id,source_hash,kind,text,created)
                       VALUES(?,?,?,?,?,?) ON CONFLICT(agent,request_id,kind,text)
                       DO UPDATE SET revoked=NULL,source_hash=excluded.source_hash,created=excluded.created""",
                       (agent,request_id,digest(row),kind,text.strip(),int(time.time())))
        return self.persona_state(agent)
    def persona_lesson_revoke(self,agent,id):
        kernel(agent)
        if type(id) is not int or id<1:raise ValueError("Неверный урок")
        with self.lock,self.db() as c:
            if c.execute("UPDATE persona_lessons SET revoked=? WHERE agent=? AND id=? AND revoked IS NULL",
                         (int(time.time()),agent,id)).rowcount!=1:raise ValueError("Активный урок не найден")
        return self.persona_state(agent)
    def persona_context(self,c,agent,mode,enabled):
        if not enabled:return None
        return [{k:r[k] for k in ("id","request_id","kind","text","created")} for r in
          self._persona_rows(c,agent) if r["active"] and (r["kind"]!="scene" or mode=="scene")][:4]
    def persona_lesson_candidate(self,agent,text):
        kernel(agent)
        if not isinstance(text,str) or len(text)>8000:raise ValueError("Неверное сообщение")
        m=re.fullmatch(r"\s*урок\s+(характера|сцены)\s*:\s*(.{1,500})\s*",text,re.I|re.S)
        if not m or not m[2].strip():return None
        with self.db() as c:
            if c.execute("SELECT 1 FROM requests WHERE status='pending'").fetchone():raise ValueError("Дождитесь завершения поручения")
            r=c.execute("""SELECT pm.request_id FROM messages m JOIN persona_messages pm ON pm.message_id=m.id
                        WHERE m.role='assistant' AND m.agent=? AND pm.agent=? ORDER BY m.id DESC LIMIT 1""",(agent,agent)).fetchone()
            if not r:raise ValueError("Сначала нужен завершённый ответ этого персонажа")
            src=self._persona_source(c,agent,r[0])
            return {"agent":agent,"request_id":src["id"],"question":src["question"],"kind":"scene" if m[1].casefold()=="сцены" else "voice","text":m[2].strip()}
