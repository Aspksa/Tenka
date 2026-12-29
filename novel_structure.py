"""Non-destructive volume ranges and manuscript scene separators."""
from __future__ import annotations
import re,time
from novel import _id,_text

SCENE_DIVIDER=re.compile(r"(?m)^[ \t]*(?:\*\*\*|---)[ \t]*$")

def scene_index(body):
    """Scenes are explicit author-inserted separators in the saved manuscript."""
    rows=[];start=0
    for m in list(SCENE_DIVIDER.finditer(body))+[None]:
        end=m.start() if m else len(body)
        chunk=body[start:end].strip()
        if chunk:
            preview=next((x.strip() for x in chunk.splitlines() if x.strip()),"")
            rows.append({"number":len(rows)+1,"start_line":body.count("\n",0,start)+1,"title":preview[:90],"words":len(re.findall(r"[^\W_]+(?:[-’'][^\W_]+)*",chunk,re.UNICODE))})
        start=m.end() if m else end
        if start<len(body) and body[start]=="\n":start+=1
    return rows

class NovelStructureMixin:
    def init_novel_structure(self,c):
        c.executescript("""
        CREATE TABLE IF NOT EXISTS novel_volumes(
          id INTEGER PRIMARY KEY AUTOINCREMENT,novel_id INTEGER NOT NULL REFERENCES novels(id),
          title TEXT NOT NULL,start_chapter INTEGER NOT NULL,end_chapter INTEGER NOT NULL,
          created INTEGER NOT NULL,updated INTEGER NOT NULL,
          CHECK(start_chapter>=1 AND end_chapter>=start_chapter)
        );
        CREATE INDEX IF NOT EXISTS novel_volumes_order ON novel_volumes(novel_id,start_chapter);
        """)
    def _volumes(self,c,novel_id):
        return [dict(r) for r in c.execute("SELECT id,title,start_chapter,end_chapter FROM novel_volumes WHERE novel_id=? ORDER BY start_chapter,id",(novel_id,))]
    def list_volumes(self,novel_id):
        with self.db() as c:self._novel(c,novel_id);return self._volumes(c,novel_id)
    def save_volume(self,novel_id,title,start_chapter,end_chapter,id=None):
        title=_text(title,"Название тома",120)
        if type(start_chapter) is not int or type(end_chapter) is not int or not 1<=start_chapter<=end_chapter<=2000:raise ValueError("Главы тома: от 1 до 2000, начало не позже конца")
        with self.lock,self.db() as c:
            c.execute("BEGIN IMMEDIATE");self._novel(c,novel_id)
            if id is not None and not c.execute("SELECT 1 FROM novel_volumes WHERE novel_id=? AND id=?",(novel_id,_id(id))).fetchone():raise ValueError("Том не найден в романе")
            if c.execute("SELECT 1 FROM novel_volumes WHERE novel_id=? AND id<>? AND start_chapter<=? AND end_chapter>=?",(novel_id,id or -1,end_chapter,start_chapter)).fetchone():raise ValueError("Диапазоны томов не должны пересекаться")
            now=int(time.time())
            if id is None:
                if c.execute("SELECT COUNT(*) FROM novel_volumes WHERE novel_id=?",(novel_id,)).fetchone()[0]>=200:raise ValueError("Лимит — 200 томов")
                c.execute("INSERT INTO novel_volumes(novel_id,title,start_chapter,end_chapter,created,updated) VALUES(?,?,?,?,?,?)",(novel_id,title,start_chapter,end_chapter,now,now))
            else:
                c.execute("UPDATE novel_volumes SET title=?,start_chapter=?,end_chapter=?,updated=? WHERE novel_id=? AND id=?",(title,start_chapter,end_chapter,now,novel_id,id))
            c.execute("UPDATE novels SET revision=revision+1,updated=? WHERE id=?",(now,novel_id))
        return self.novel_state(novel_id)
    def delete_volume(self,novel_id,id):
        # Only the grouping is removed. All chapters, parts and scenes survive.
        with self.lock,self.db() as c:
            c.execute("BEGIN IMMEDIATE");self._novel(c,novel_id)
            if c.execute("DELETE FROM novel_volumes WHERE novel_id=? AND id=?",(novel_id,_id(id))).rowcount!=1:raise ValueError("Том не найден")
            c.execute("UPDATE novels SET revision=revision+1,updated=? WHERE id=?",(int(time.time()),novel_id))
        return self.novel_state(novel_id)
