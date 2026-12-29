"""Practical, source-based literary realism checks; never a quality score.

Writing and semantic-review prompts are pure functions. The local reviewer
looks for narrow lexical cues and structured continuity evidence. It does not
infer a character's real intentions, read minds or manufacture absent canon.
"""
from __future__ import annotations

import datetime as dt
import re
from collections import defaultdict

MAX_BODY=24000
MAX_FINDINGS=36
MAX_SEGMENT=360
WORD=re.compile(r"[^\W_]+(?:[-’'][^\W_]+)*",re.UNICODE)
FRAGMENT=re.compile(r"[^.!?…\n]+(?:[.!?…]+|(?=\n|$))")
ISO_DATE=re.compile(r"(?<!\d)(\d{4}-\d{2}-\d{2})(?!\d)")

# IDs preserve the author's selected list; genre (2) is intentionally omitted.
CRITERIA=(
    (1,"Главная идея и центральная тема","Веди сцену к авторской цели; тема раскрывается выбором героя и его последствиями, не назиданием."),
    (3,"Архитектура сюжета и кульминация","У каждой арки есть завязка, препятствие, поворот, отдача. Наращивай конфликт к кульминации, не разрешай все линии сразу."),
    (4,"Причины и последствия","Связывай событие с действием, мотивом, механизмом и ценой. Не заменяй причину совпадением; отмечай непроверенные гипотезы."),
    (5,"Законы магии и физики","Соблюдай установленные ограничения, цену, время и условия сил. Новое исключение требует причины; неизвестное не дополняй как готовый закон."),
    (6,"История мира, династии и легенды","Различай произошедшее, документированную историю, слух и легенду. Не придумывай прошлое держав или родословные как известные факты."),
    (7,"Экономика, торговля и жалованье","Учитывай единицы валюты, цены, бюджет, зарплату, редкость товара и торговые условия. Не изобретай цены и доходы вместо авторских данных."),
    (8,"Социальная иерархия и этикет","Различай титулы, права, обязанности и культурный контекст. Нарушение этикета вызывает правдоподобные реакции, не одинаковый страх у всех."),
    (9,"Культура, обычаи и быт","Показывай обычаи, одежду, пищу, ремёсла и повседневность действиями; чужая культура не тождественна Земле без подтверждения."),
    (10,"События вне сцен главного героя","Другие персонажи действуют по своим целям. Закадровое событие существует только при авторском основании; его последствия доходят через доступные каналы."),
    (11,"Различие знаний Земли и этого мира","Земные блюда, техника и термины не считаются известными местным автоматически. Даже похожая вещь может отличаться; проверяй индивидуальный опыт."),
    (12,"Страхи, слабости и убеждения","Страх, уязвимость и принципы влияют на выбор, но не диктуют один ответ. Персонажи могут ошибаться, сопротивляться и менять убеждения после события."),
    (13,"Личные воспоминания, переживания и обиды","Опыт проявляется через конкретный триггер и индивидуальную реакцию. Не придумывай забытое событие как память; переживание не исчезает без основания."),
    (14,"Получение и передача знаний","Отделяй услышал, увидел, попробовал, понял, приготовил и освоил. Сопоставляй датированные источники: позднее объяснение может уточнять прежнее незнание; персонаж не читает чужие мысли без установленной способности."),
    (15,"Постепенное психологическое развитие","Привычки и убеждения меняются цепочкой: событие → реакция → выбор → результат. Сохраняй противоречия и возможность отката."),
    (16,"Динамика доверия, любви и ревности","Доверие и любовь вырастают из поступков и взаимной инициативы. Ревность и обиды не обязаны быть взаимными; не форсируй чувства и не путай их с подчинением."),
    (17,"Первый контакт с неизвестной вещью","Например, блины: впервые услышать, увидеть, попробовать, приготовить, понять рецепт и научиться готовить — разные события. Повторный опыт меняет реакцию; не делай каждое знакомство первым."),
    (18,"Физическое состояние и восстановление","Раны, боль, усталость, одежда и ограничения действуют до подтверждённого изменения. Лечение и восстановление имеют время и цену; не исцеляй героя без перехода."),
    (19,"Эмоциональная последовательность","Настроение и стресс переносятся между сценами, если не произошло изменение. Покажи причину новой реакции; избегай одинаковых жестов и мгновенного забывания."),
    (20,"Календарь, время и расстояния","Сверяй порядок сцен, дату, время суток, место, продолжительность, путь и переходы; учитывай установленную телепортацию. Не утверждай скорость или календарь без данных."),
    (21,"Долговременные последствия","Сохраняй последствия поступков, обещаний, утрат и приобретений. Вовремя возвращай открытую нить либо отмечай, почему она пока остаётся открытой."),
    (22,"Уникальная речь, подтекст и диалоги","Различай лексикон, ритм и намерение собеседников. Реплики несут подтекст, паузы и выбор; не проговаривай за всех очевидные эмоции."),
    (23,"Погружение чувственными и кинодеталями","Используй выборочные детали звука, света, запаха, прикосновения и пространства, доступные текущей перспективе. Избегай перечислений и смены ракурса без причины."),
    (24,"Комплексная смысловая проверка правдоподобия","Перед ответом сверяй цели, причинность, правила, память, знания, состояние, отношения и календарь. Если сведения противоречат друг другу или отсутствуют, не выдумывай уверенность."),
)
LABELS={i:label for i,label,_ in CRITERIA}
MODE_LABELS={"heard":"услышал","witnessed":"увидел","tried":"попробовал","learned":"получил объяснение",
             "understood":"понял объяснение","prepared":"приготовил","mastered":"освоил",
             "partial":"понял частично","misunderstood":"понял неверно","not_transferred":"не получил объяснение"}


def _criteria_prompt():
    return "\n".join(f"{i}. {label}: {guidance}" for i,label,guidance in CRITERIA)


def realism_prompt():
    return ("ЛИТЕРАТУРНЫЙ РЕАЛИЗМ — рабочие правила для вымышленного мира. "
            "Опирайся на переданный авторский канон и источники строго до сцены; запланированное "
            "и непроверенное не равны уже произошедшему. Не вводи новый закон или память без "
            "авторского основания. Это ориентиры, не шаблон и не обязательные детали каждой сцены. "
            "Не выводи контрольный список вместо художественного текста.\n"+_criteria_prompt())


def realism_review_prompt():
    return ("ЛИТЕРАТУРНЫЙ РАЗБОР, а не переписывание рукописи. Проверь релевантные критерии ниже "
            "по фактически переданному фрагменту и подтверждённым источникам. Для каждого замечания "
            "приведи короткую точную цитату из текста, конкретный критерий, источник (идентификатор "
            "из данных, если есть) и объяснение. Различай: точное противоречие установленному факту; "
            "вероятный риск или художественное предположение; неизвестное / недостаточно данных. "
            "Отсутствие источника не доказывает ошибку, а новое событие и сознательная смена состояния "
            "могут быть допустимы. Не утверждай, что проверена вся книга, если передан только фрагмент. "
            "Не выдумывай цитаты, идентификаторы, сведения или оценку в баллах. "
            "Предложи краткие варианты исправления или уточняющий вопрос, решение оставь автору.\n"
            +_criteria_prompt())


def _norm(s):
    return s.casefold().replace("ё","е")


def _word_phrase(s):
    return " ".join(_norm(w.group()) for w in WORD.finditer(s))


def _literal(s):
    return " "+_word_phrase(s)+" "


def _contains(segment,phrase):
    return bool(phrase and (" "+phrase+" ") in segment["normalized"])


def _trim(text,n=MAX_SEGMENT):
    return text[:n]


def _segments(text):
    """Bounded contiguous excerpts; never concatenate a made-up passage."""
    out=[]
    for match in FRAGMENT.finditer(text):
        raw=match.group().strip()
        if not raw:
            continue
        step=MAX_SEGMENT-90
        windows=[raw] if len(raw)<=MAX_SEGMENT else (
            raw[start:start+MAX_SEGMENT] for start in range(0,len(raw),step))
        for window in windows:
            if not window.strip():
                continue
            excerpt=window.strip()
            out.append({"excerpt":excerpt,"normalized":_literal(excerpt)})
    return out


FIRST_RE=re.compile(r"\b(?:впервые|в\s+первый\s+раз|первый\s+раз|никогда\s+(?:раньше\s+|прежде\s+)?не\s+(?:пробова\w*|видел\w*|слыша\w*|зна\w*))\b",re.I)
REPEAT_RE=re.compile(r"\b(?:снова|опять|еще\s+раз|как\s+обычно|как\s+всегда|давно\s+зна\w*|привычн\w*|с\s+детства|любим\w*|помнил\w*)\b",re.I)
NEG_KNOW_RE=re.compile(r"\b(?:не\s+зна(?:л[аи]?|ет|ют)|не\s+понима(?:л[аи]?|ет|ют)|не\s+поня(?:л[аи]?)|не\s+знаком[аы]?|неизвестн\w*)\b",re.I)
POS_KNOW_RE=re.compile(r"\b(?:зна(?:л[аи]?|ет|ют)|понима(?:л[аи]?|ет|ют)|поня(?:л[аи]?)|знаком[аы]?|освои\w*)\b",re.I)
TRY_RE=re.compile(r"\b(?:пробова\w*|попроб\w*|отвед\w*|съе\w*|поел\w*|вкус\w*|угощ\w*)\b",re.I)
SEE_RE=re.compile(r"\b(?:увиде\w*|видел\w*|наблюда\w*|заметил\w*)\b",re.I)
HEAR_RE=re.compile(r"\b(?:услыша\w*|слыша\w*|назван\w*|слово)\b",re.I)
LEARN_RE=re.compile(r"\b(?:узна\w*|объяснен\w*|объяснили|объяснила|объяснил)\b",re.I)
UNDERSTAND_RE=re.compile(r"\b(?:поня(?:л[аи]?)|понима\w*)\b",re.I)
MASTER_RE=re.compile(r"\b(?:научи\w*|освои\w*)\b",re.I)
PREPARE_RE=re.compile(r"\b(?:приготов\w*|испе\w*|сготов\w*|сделал\w*)\b",re.I)
LIMIT_RE=re.compile(r"\b(?:не\s+(?:может|мог|могла)\s+(?:ходить|двигаться|бежать|встать|идти|передвигаться)|парализован\w*|неподвижен|неподвижна)\b",re.I)
MOVE_RE=re.compile(r"\b(?:побежа\w*|бежал\w*|прыгну\w*|поше\w*|пошла|встал\w*|поднял\w*|прошел|прошла)\b",re.I)
RECOVERY_RE=re.compile(r"\b(?:вылеч\w*|исцел\w*|восстанов\w*|опира\w*|поддерж\w*|помог\w*|понес\w*|воспомин\w*|приснил\w*|раньше|не\s+(?:мог|может|смог|встал|побежал))\b",re.I)
MIND_RE=re.compile(r"\b(?:прочита\w*|чита\w*|слыш\w*)\s+(?:чужие\s+|его\s+|ее\s+)?мысли\b",re.I)


def _modality(segment):
    text=_norm(segment["excerpt"])
    # Preparing a thing is not the same as tasting it or learning its name.
    if MASTER_RE.search(text):
        return "mastered"
    if PREPARE_RE.search(text) and not TRY_RE.search(text):
        return "prepared"
    modes=[]
    for mode,pattern in (("tried",TRY_RE),("witnessed",SEE_RE),("heard",HEAR_RE),("learned",LEARN_RE),("understood",UNDERSTAND_RE)):
        if pattern.search(text):
            modes.append(mode)
    return modes[0] if len(modes)==1 else None


def _term_variants(term):
    """Narrow lexical inflections for regular single-word Russian plurals.

    No fuzzy semantic matching or name guessing. The authored term remains
    the label; if two terms match the same segment it is treated as ambiguous.
    """
    variants={term}
    if re.fullmatch(r"[а-я]{5,}",term) and term.endswith("ы") and term[-2] in "бвгджзклмнпрстфхцчшщ":
        stem=term[:-1]
        variants.update(stem+suffix for suffix in ("ов","ам","ами","ах"))
    return variants


def _source(record,excerpt=None):
    ref=record.get("source") or {}
    fields={"record_id":record.get("id"),"label":ref.get("label") or record.get("label") or "Авторская запись",
            "part_id":ref.get("part_id"),"chapter":ref.get("chapter"),"part":ref.get("part"),
            "revision":ref.get("revision"),"provenance":record.get("provenance")}
    if excerpt is None:
        v=record.get("values",{})
        excerpt=next((v.get(k) for k in ("detail","description","concept","name","event","effect","date","place","limits")
                      if isinstance(v.get(k),str) and v.get(k)),None)
    if excerpt:
        fields["excerpt"]=_trim(excerpt)
    return fields


def _finding(kind,criterion,severity,excerpt,reason,source=None,evidence="lexical"):
    x={"kind":kind,"criterion":criterion,"criterion_label":LABELS.get(criterion,""),
       "severity":severity,"excerpt":_trim(excerpt),"reason":reason,"evidence":evidence}
    if source is not None:
        x["source"]=source
    return x


def _known_cue(text):
    text=_norm(text)
    negative=list(NEG_KNOW_RE.finditer(text))
    # Do not let a positive substring inside "не знала" count as agreement.
    positive=[m for m in POS_KNOW_RE.finditer(text) if not any(n.start()<=m.start()<n.end() for n in negative)]
    if bool(positive)==bool(negative):
        return None
    return bool(positive)


def _date(value):
    if not isinstance(value,str) or not ISO_DATE.fullmatch(value):
        return None
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        return None


def _exposure_mode(record):
    v=record["values"]
    if record["kind"]=="exposure":
        return v["mode"]
    return {"understood":"understood","heard":"heard","partial":"partial",
            "misunderstood":"misunderstood","not_transferred":"not_transferred"}[v["result"]]


def _positive_exposure(record):
    return _exposure_mode(record) in {"heard","witnessed","tried","learned","understood","prepared","mastered"}


def _part_order(record):
    source=record.get("source") or {}
    return source.get("chapter") or 0,source.get("part") or 0


def _encounter_checks(segments,records,world):
    out=[]
    names={x["id"]:x["name"] for x in world.get("character",[]) if x.get("active")}
    name_phrases={i:_word_phrase(name) for i,name in names.items()}
    terms=set()
    origins={}
    encounters=defaultdict(list)
    for r in records:
        v=r["values"]
        if r["kind"]=="concept":
            term=_word_phrase(v["name"])
            if term:
                terms.add(term);origins[term]=r
        if r["kind"] in ("exposure","transfer"):
            term=_word_phrase(v["concept"])
            who=v["character_id"] if r["kind"]=="exposure" else v["recipient_id"]
            if term and who in names:
                terms.add(term);encounters[(who,term)].append(r)
    for rows in encounters.values():
        rows.sort(key=lambda r:(*_part_order(r),r["id"]))
    knowledge={}
    for r in world.get("knowledge",[]):
        if r.get("active") and r.get("effective") and r["character_id"] in names:
            term=_word_phrase(r["topic"])
            if term:
                knowledge[(r["character_id"],term)]=r
                terms.add(term)
    stats={"concepts_checked":len(origins),"encounters_checked":sum(map(len,encounters.values())),
           "knowledge_records_checked":len(knowledge),"concept_mentions":0}
    seen=set()
    # Precompute token keys to avoid multiplying every authored concept by each
    # character in every sentence. Only the exact named character can trigger a
    # flag; ambiguous multiple character mentions intentionally don't.
    first_tokens=defaultdict(set)
    variants={term:_term_variants(term) for term in terms}
    for term,forms in variants.items():
        for form in forms:
            first_tokens[form.split()[0]].add(term)
    name_index=defaultdict(set)
    for char, phrase in name_phrases.items():
        if phrase:
            name_index[phrase.split()[0]].add(char)
    for s in segments:
        words=set(s["normalized"].split())
        possible_names=set().union(*(name_index.get(w,set()) for w in words)) if words else set()
        chars=[i for i in sorted(possible_names) if _contains(s,name_phrases[i])]
        if len(chars)!=1:
            continue
        who=chars[0]
        possible_terms=set().union(*(first_tokens.get(w,set()) for w in words)) if words else set()
        found_terms=[term for term in sorted(possible_terms) if any(_contains(s,form) for form in variants[term])]
        if len(found_terms)!=1:
            continue
        text=_norm(s["excerpt"]);first=bool(FIRST_RE.search(text));repeat=bool(REPEAT_RE.search(text))
        mode=_modality(s);cue=_known_cue(text)
        for term in found_terms:
            stats["concept_mentions"]+=1
            related=encounters.get((who,term),[])
            exact=[r for r in related if _exposure_mode(r)==mode] if mode else []
            prior=[r for r in related if _positive_exposure(r)]
            kr=knowledge.get((who,term))
            # Mixed first/repeat signals or multiple modalities are ambiguous.
            if first and not repeat:
                chosen=exact[-1] if exact else (prior[-1] if prior and mode is None else None)
                if chosen and ("first-contact",who,term) not in seen:
                    seen.add(("first-contact",who,term))
                    same=bool(exact)
                    src=_source(chosen)
                    src["mode"]=_exposure_mode(chosen)
                    out.append(_finding("first-contact",17,"warning" if same else "hint",s["excerpt"],
                        (f"У {names[who]} уже записан контакт с «{term}» того же типа ({MODE_LABELS.get(_exposure_mode(chosen),'неуточнённый контакт')}). "
                         "В цитате есть маркер первого раза. Проверь, не повторяется ли знакомство; "
                         "разный объект, навык или обстоятельство могут оправдать первое действие." if same else
                         f"У {names[who]} уже записан контакт с «{term}» ({MODE_LABELS.get(_exposure_mode(chosen),'неуточнённый контакт')}). "
                         "Уточни, какой именно опыт впервые: услышать, увидеть, попробовать и понять — разные события."),
                        src))
            if repeat and not first:
                # A mere record of hearing/witnessing cannot demonstrate tasting,
                # and a failed transfer cannot demonstrate understanding.
                known_repeat=bool(exact) if mode else bool(prior)
                if mode in ("learned","understood") and kr and kr["known"]:
                    known_repeat=True
                if not known_repeat and ("evidence-gap",who,term) not in seen:
                    seen.add(("evidence-gap",who,term))
                    src=_source(related[-1]) if related else None
                    if src and related:
                        src["mode"]=_exposure_mode(related[-1])
                    out.append(_finding("evidence-gap",11,"unknown",s["excerpt"],
                        f"Маркер привычки/повтора у {names[who]} рядом с «{term}», но подходящий прошлый "
                        "контакт не найден среди действующих записей. Это не ошибка: опыт мог быть вне сцены "
                        "или не внесён. Не считай знание автоматически установленным.",src,evidence="missing-record"))
            if kr and cue is not None and cue!=kr["known"] and ("knowledge-gap",who,term) not in seen:
                seen.add(("knowledge-gap",who,term))
                src=_source(kr,kr.get("detail") or kr["topic"])
                src["known"]=kr["known"]
                later=[r for r in related if _part_order(r)>_part_order(kr) and
                       _exposure_mode(r) in (("learned","understood","mastered","partial","misunderstood")
                                            if not kr["known"] else ("partial","misunderstood","not_transferred"))]
                if later:
                    latest=later[-1];contact=_source(latest)
                    contact["mode"]=_exposure_mode(latest);contact["previous_knowledge"]=src
                    out.append(_finding("knowledge-gap",14,"unknown",s["excerpt"],
                        f"Маркер знания у {names[who]} отличается от более ранней записи "
                        f"(«{term}»: {'знает' if kr['known'] else 'не знает'}), "
                        "но позднее есть датированный контакт или объяснение. Сопоставь оба источника: "
                        "новый опыт может уточнить знание, не обязательно означает освоение. "
                        "Это возможное обновление, не доказанное противоречие.",contact,evidence="chronological-clarification"))
                else:
                    out.append(_finding("knowledge-gap",14,"warning",s["excerpt"],
                        f"Лексический маркер знания в цитате отличается от явной записи о {names[who]} "
                        f"(«{term}»: {'знает' if kr['known'] else 'не знает'}). Проверь передачу сведений "
                        "или смену состояния в самой сцене; это не автоматический смысловой вердикт.",src))
            if len(out)>=12:
                return out,stats
    return out,stats


def _continuity_checks(segments,records,current,life,world):
    findings=[]
    times=[r for r in records if r["kind"]=="scene_time"]
    current_times=[r for r in current if r["kind"]=="scene_time"]
    # Ordered by exact source position, not insertion time.
    times.sort(key=lambda r:((r.get("source") or {}).get("chapter") or 0,
                            (r.get("source") or {}).get("part") or 0,r["id"]))
    previous=times[-1] if times else None
    here=current_times[-1] if current_times else None
    if previous:
        pd=_date(previous["values"].get("date"))
        prev_day=previous["values"].get("day_index")
        here_day=here["values"].get("day_index") if here else None
        ordinal_conflict=type(prev_day) is int and type(here_day) is int and here_day<prev_day
        if ordinal_conflict:
            findings.append(_finding("temporal-order",20,"warning",str(here_day),
                "Порядковый день текущей сцены меньше предыдущего принятого порядкового дня. "
                "Проверь, не является ли это сознательным возвратом во времени; единицы вымышленного "
                "календаря не пересчитываются.",_source(previous,str(prev_day)),evidence="structured-record"))
        if pd and here and not ordinal_conflict:
            cd=_date(here["values"].get("date"))
            if cd and cd<pd:
                findings.append(_finding("temporal-order",20,"warning",here["values"]["date"],
                    "Текущая авторская дата раньше предыдущей принятой даты. Это может быть флешбэк "
                    "или иной порядок повествования; проверь намеренность.",_source(previous,previous["values"]["date"]),
                    evidence="structured-record"))
        elif pd and not here:
            for s in segments:
                earlier=next((m.group() for m in ISO_DATE.finditer(s["excerpt"])
                              if _date(m.group()) and _date(m.group())<pd),None)
                if earlier:
                    findings.append(_finding("temporal-order",20,"hint",s["excerpt"],
                        "В тексте присутствует дата ISO раньше предыдущей принятой записи. Она может "
                        "относиться к воспоминанию или событию в прошлом; проверь хронологию.",_source(previous,previous["values"]["date"])))
                    break
        if here:
            pv,hv=previous["values"],here["values"]
            if pv.get("place") and hv.get("place") and _word_phrase(pv["place"])!=_word_phrase(hv["place"]) and not hv.get("transition") and hv.get("travel_minutes") is None:
                findings.append(_finding("spatial-transition",20,"unknown",hv["place"],
                    "Место изменилось, а переход или длительность пути в записи не указаны. "
                    "Это не доказательство ошибки: путь мог быть опущен или магически сокращён.",_source(previous,pv["place"]),
                    evidence="missing-record"))
    # Carry the latest nonempty health field forward, just as life context does.
    health={}
    def order(r):
        source=r.get("source") or {}
        return (source.get("chapter") or 0,source.get("part") or 0)
    for state in sorted(life.get("state",[]),key=lambda r:(*order(r),r["id"])):
        if state.get("active") and state.get("health"):
            health[state["character_id"]]=(state,state["health"])
    for row in sorted((r for r in records if r["kind"]=="physical_continuity"),key=lambda r:(*order(r),r["id"])):
        who=row["values"]["character_id"]
        # A later explicit state supersedes an older limitation; in the same
        # part the current health field describes the final state.
        if who not in health or order(row)>order(health[who][0]):
            health[who]=(row,row["values"]["limitation"])
    names={r["id"]:r["name"] for r in world.get("character",[]) if r.get("active")}
    checked=0
    for char,(s,limitation) in health.items():
        if char not in names or not LIMIT_RE.search(_norm(limitation)):
            continue
        checked+=1
        for frag in segments:
            txt=_norm(frag["excerpt"])
            if _contains(frag,_word_phrase(names[char])) and MOVE_RE.search(txt) and not RECOVERY_RE.search(txt):
                findings.append(_finding("physical-continuity",18,"hint",frag["excerpt"],
                    f"У {names[char]} в последнем известном состоянии есть явное ограничение движения. "
                    "В цитате найдено движение; проверь показанный переход к восстановлению, помощь или магию. "
                    "Смысл действия локально не доказан.",_source(s,limitation)))
                break
        if len(findings)>=6:
            break
    return findings,{"temporal_records_checked":len(times)+len(current_times),"physical_limits_checked":checked}


def _planning_checks(segments,records):
    out=[]
    for r in records:
        v=r["values"]
        if r["kind"]=="causality" and v["certainty"]!="evidenced":
            term=v.get("effect","");criterion=4;reason="Это последствие зарегистрировано как предложение или гипотеза, не как доказанная причинная связь."
        elif r["kind"]=="offstage" and not r.get("source"):
            term=v.get("event","");criterion=10;reason="Это закадровое событие записано без принятой сцены как авторский план, а не подтверждённое происшествие."
        elif r["kind"]=="history" and v["source_accuracy"]!="confirmed":
            term=v.get("event","");criterion=6;reason="Историческое событие записано как предание, слух или неизвестное, а не подтверждённая история."
        else:
            continue
        phrase=_word_phrase(term)
        if len(phrase.split())<2:
            continue
        s=next((s for s in segments if _contains(s,phrase)),None)
        if s:
            out.append(_finding("planning-evidence",criterion,"unknown",s["excerpt"],
                reason+" Проверь, следует ли сейчас установить его авторским решением.",_source(r,term),evidence="author-plan"))
        if len(out)>=3:
            break
    # Telepathy may be allowed in fantasy. Never assume a world law from a
    # lexical marker; the question is whether its use has an explicit basis.
    s=next((s for s in segments if MIND_RE.search(_norm(s["excerpt"]))),None)
    if s:
        out.append(_finding("perspective",14,"hint",s["excerpt"],
            "В цитате есть буквальный маркер чтения мыслей. Проверь, установлена ли такая способность, "
            "или это метафора/догадка персонажа. Само совпадение не доказывает нарушение перспективы."))
    return out


def _auto_contact_findings(text,candidates,prior,manual):
    """Only compare accepted literal cues with equally narrow present cues.

    Never turn an inferred subject or a quoted encounter into established knowledge.
    Author annotations and actual structured exposure remain separate.
    """
    found=[];seen=set()
    for kind,label,start,end,detail in candidates:
        if kind!='contact' or not detail.get('first_explicit'):continue
        quote=text[start:end]
        if any(f['kind']=='first-contact' and f.get('excerpt')==quote for f in manual):continue
        who=_word_phrase(detail.get('character_name',''));term=_word_phrase(detail.get('concept',''));mode=detail.get('mode')
        if not who or not term or not mode:continue
        matches=[]
        for old in prior:
            other=old.get('details',{});old_who=_word_phrase(other.get('character_name',''));old_term=_word_phrase(other.get('concept',''))
            id1,id2=detail.get('character_id'),other.get('character_id')
            same_person=id1==id2 if id1 is not None and id2 is not None else who==old_who
            if same_person and _term_variants(term)&_term_variants(old_term) and mode==other.get('mode'):
                matches.append(old)
        if not matches or (who,term,mode) in seen:continue
        seen.add((who,term,mode))
        # Prefer an explicit author decision and exact identity over an unresolved name.
        old=max(matches,key=lambda r:(bool(r.get('annotation_confirmed')),r.get('details',{}).get('character_id') is not None,*_part_order(r)))
        source=dict(old['source']);source.update(record_id=old['id'],label='Автопамять · '+source.get('label','Принятая часть'),excerpt=old['excerpt'],provenance='literal_hint')
        verified=bool(old.get('annotation_confirmed') and detail.get('character_id') is not None and old.get('details',{}).get('character_id')==detail.get('character_id'))
        message=(f"В ранее принятом тексте найдено буквальное совпадение участника «{detail['character_name']}», понятия «{detail['concept']}» и этапа знакомства ({MODE_LABELS.get(mode,'неуточнённый контакт')}). "
                 "Новая сцена снова содержит указание на первый раз. Проверь повтор: цитата является подсказкой памяти, а не установлением личности или знания.")
        found.append(_finding('auto-memory-first-contact',17,'warning' if verified else 'hint',quote,message,source,evidence='accepted-literal-hint'))
        if len(found)>=6:break
    return found


class RealismReviewMixin:
    def realism_review(self,novel_id,part_id,text=None):
        # Lazy import avoids the dependency cycle: novel's preview also imports
        # the two pure realism prompt builders.
        from scene_craft import (_canon_findings,_metrics,_repeat_lines,_repeat_phrases,
                                 _prior_repeats,_rhythm)
        with self.lock,self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            novel=self._novel(c,novel_id)
            p=self._part(c,novel_id,part_id)
            if text is None:
                text=p["body"]
            if not isinstance(text,str) or len(text)>MAX_BODY or "\0" in text:
                raise ValueError("Рукопись: до 24000 символов")
            before=(p["chapter"],p["part"])
            all_prior=self._realism_rows(c,novel_id,before)
            records=[r for r in all_prior if r.get("active") and r.get("effective",True)]
            # The current part's own structured time can only exist once it is
            # accepted. Do not select any subsequent part or include its content.
            current=[]
            if p["status"]=="accepted":
                current=[r for r in self._realism_rows(c,novel_id)
                         if r.get("active") and r.get("part_id")==part_id]
            life,world,_=self._life_project(c,novel_id,before)
            canon=_canon_findings(c,self,novel,p)
            self.auto_memory_backfill(c,novel,p,limit=5)
            auto_prior=self.auto_memory_contacts(c,novel,p)
            auto_vocab=self._auto_vocab(c,novel_id,before);raw_canon,_=self._canon(c,novel,before)
            auto_current=self._auto_lexical(text,auto_vocab,raw_canon) if auto_prior else []
            previous=c.execute("""SELECT id,chapter,part,body FROM novel_parts WHERE novel_id=?
                AND status='accepted' AND (chapter<? OR (chapter=? AND part<?))
                ORDER BY chapter DESC,part DESC LIMIT 1""",(novel_id,p["chapter"],p["chapter"],p["part"])).fetchone()
        metrics,lines,sentences,lengths,paragraphs=_metrics(text)
        segments=_segments(text)
        found,stats=_encounter_checks(segments,records,world)
        auto_found=_auto_contact_findings(text,auto_current,auto_prior,found)
        continuity,cts=_continuity_checks(segments,records,current,life,world)
        planned=_planning_checks(segments,records)
        style=(_repeat_lines(lines)+_repeat_phrases(text)+
               (_prior_repeats(text,previous) if previous and text else [])+
               _rhythm(metrics,lines,sentences,lengths,paragraphs))
        for row in canon:
            row.update(criterion=24,criterion_label=LABELS[24],evidence="exact-field")
        for row in style:
            criterion=22 if row["kind"] in ("repeat-line","repeat-phrase","previous-repeat","dialogue-share") else 23
            row.update(criterion=criterion,criterion_label=LABELS[criterion],evidence="lexical")
        criteria=[{"id":i,"label":label,"guidance":guidance,
                   "coverage":"буквальные признаки + смысловой разбор" if i in (4,6,10,11,14,17,18,20,22,23,24)
                   else "ориентир для смыслового разбора"}
                  for i,label,guidance in CRITERIA]
        record_categories={1:{"theme"},3:{"global_plot"},4:{"causality"},5:{"magic","physics"},
                           6:{"history"},7:{"economy"},8:{"hierarchy"},9:{"culture"},10:{"offstage"},
                           11:{"concept","exposure"},12:{"psychology"},13:{"memory"},14:{"transfer","exposure"},
                           15:{"psychology","emotional_continuity"},16:{"relationship_consequence"},
                           17:{"exposure","transfer"},18:{"physical_continuity"},19:{"emotional_continuity"},
                           20:{"calendar","scene_time","place"},21:{"causality","relationship_consequence"}}
        for item in criteria:
            item["records_available"]=sum(r["kind"] in record_categories.get(item["id"],set()) for r in records)
        total=canon+found+auto_found+continuity+planned+style
        return {"novel_id":novel_id,"part_id":part_id,"revision":p["revision"],
                "metrics":{**metrics,**stats,**cts,"records_checked":len(records),
                           "criteria_total":len(criteria),"auto_contacts_checked":len(auto_prior),"finding_count":len(total)},
                "findings":total[:MAX_FINDINGS],"criteria":criteria,
                "note":"Локальные сигналы по 23 ориентирам, не оценка художественного качества и не полная смысловая проверка. "
                       "Проверяются буквальные повторы, явные поля канона и доступные записи. Имя ищется буквально, термины — буквально и по ограниченным регулярным формам множественного числа; фрагменты с несколькими персонажами или понятиями пропускаются. "
                       "Автопамять ищет буквальные совпадения первого знакомства в принятых фрагментах; неподтверждённое — подсказка, а не факт. Прежний слух или наблюдение не равны первому вкусу или освоенному навыку. "
                       "Отсутствие сведений означает «не подтверждено», а не ошибку. Для смыслового разбора "
                       "используй существующий режим «Разбор» с явным подтверждением Cloud.ru."}
