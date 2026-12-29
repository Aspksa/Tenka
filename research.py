"""Public, explicit, bounded research. No keys, cookies or arbitrary URLs."""
from html import unescape
import json, re, urllib.parse, urllib.request, urllib.error

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

SOURCES = {"wiki_ru":"Русская Википедия","wiki_en":"English Wikipedia","crossref":"Crossref","github":"GitHub"}
def clean(s):
    return unescape(re.sub(r"<[^>]*>","",str(s or ""))).strip()[:900]

class ResearchMixin:
    def research(self, query, source):
        if not isinstance(query,str) or not 1<=len(query.strip())<=300 or source not in SOURCES:
            raise ValueError("Укажи запрос (до 300 символов) и источник")
        if hasattr(self, 'court_require_permission'):
            self.court_require_permission('public_web_search')
        q=query.strip()
        if source.startswith("wiki"):
            lang=source[-2:]
            url="https://"+lang+".wikipedia.org/w/api.php?"+urllib.parse.urlencode(dict(action="query",list="search",srsearch=q,srlimit=5,format="json",utf8=1))
        elif source=="crossref":
            url="https://api.crossref.org/works?"+urllib.parse.urlencode({"query":q,"rows":5})
        else:
            url="https://api.github.com/search/repositories?"+urllib.parse.urlencode({"q":q,"per_page":5})
        try:
            data=self._research_fetch(url)
            results=[]
            if source.startswith("wiki"):
                for r in data["query"]["search"][:5]:
                    name=clean(r["title"]);link="https://"+lang+".wikipedia.org/wiki/"+urllib.parse.quote(name.replace(" ","_"),safe="")
                    results.append({"title":name,"url":link,"snippet":clean(r.get("snippet")),"date":str(r.get("timestamp",""))[:10]})
            elif source=="crossref":
                for r in data["message"]["items"][:5]:
                    doi=r.get("DOI","")
                    if not isinstance(doi,str) or not re.fullmatch(r"10\.\d{4,9}/[^\s]+",doi):continue
                    title=clean((r.get("title") or ["Без заголовка"])[0])
                    parts=(r.get("published",{}).get("date-parts") or [[]])[0]
                    results.append({"title":title,"url":"https://doi.org/"+urllib.parse.quote(doi,safe="/"),"snippet":clean(r.get("abstract") or (r.get("container-title") or [""])[0]),"date":"-".join(map(str,parts))})
            else:
                for r in data["items"][:5]:
                    name=r.get("full_name","")
                    if not isinstance(name,str) or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+",name):continue
                    results.append({"title":name,"url":"https://github.com/"+name,"snippet":clean(r.get("description")),"date":str(r.get("updated_at",""))[:10]})
            return {"source":SOURCES[source],"query":q,"results":results,"note":"Поисковые выдержки, не полные тексты. Проверяй первоисточники."}
        except (urllib.error.URLError,TimeoutError,OSError,ValueError,TypeError,KeyError,AttributeError,IndexError):
            raise ValueError("Источник недоступен или вернул неподходящий ответ. Автоповтора нет.") from None
    def _research_fetch(self,url):
        req=urllib.request.Request(url,headers={"User-Agent":"TenkaLocal/0.8 (public research)","Accept":"application/json"})
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=12) as res:
            raw=res.read(1_500_001)
        if len(raw)>1_500_000:raise ValueError("Ответ слишком большой")
        return json.loads(raw)
    def guard_report(self):
        # Actual checks of local app's configuration, not a fictional security audit.
        with self.lock:
            connected=bool(self.key)
            model=self.model
        with self.db() as c:
            pending=c.execute("SELECT COUNT(*) FROM requests WHERE status='pending'").fetchone()[0]
            unknown=c.execute("SELECT COUNT(*) FROM requests WHERE status='unknown'").fetchone()[0]
        return {"connected":connected,"model":model,"pending":pending,"unknown":unknown,
                "rules":["Ключ хранится только в памяти сервера","Сервер принимает HTTP на 127.0.0.1 и проверяет токен запроса","Сетевой поиск по явному запросу; только белый список источников","Вызовы модели требуют подтверждения, автоматического повтора и замены модели нет"],
                "note":"Проверка состояния приложения, не антивирусная проверка компьютера."}
