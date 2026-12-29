"""Local scene planning, checkable editorial signals and bounded comparisons.

No model calls, no judgement scores, no automatic changes to the manuscript
or canon. Matching can identify literal repetition / stated-fact differences;
it cannot infer a character's motivation or validate the truth of a sentence.
"""
from __future__ import annotations

import difflib
import re

from novel import MAX_BODY, _facts, _text


WORD = re.compile(r"[^\W_]+(?:[-’'][^\W_]+)*", re.UNICODE)
SENTENCE = re.compile(r"[^.!?…\n]+(?:[.!?…]+|(?=\n|$))")
DIALOGUE = re.compile(r"^\s*[-–—]\s*\S")
QUOTE = re.compile(r"«([^»\n]+)»|“([^”\n]+)”")
MAX_FINDINGS = 24
MAX_EXCERPT = 260
MAX_DIFF_OPERATIONS = 30
MAX_DIFF_LINES = 1500
MAX_DIFF_WORDS = 6000

# The labels, prompts and beat/check lists are stable instructions; the actual
# manuscript is separately included in the novel preview as untrusted data.
APPROACHES = {
    "action": {
        "label": "Действие",
        "cues": ("драк", "бой", "боя", "сраж", "погон", "экшен", "преслед",
                 "напад", "спас", "побег", "атака", "action", "fight", "chase"),
        "beats": [
            "Задай ближайшую цель героя, обстановку и понятное препятствие.",
            "Проводи действие через наблюдение, решение и результат, а не перечисление движений.",
            "Оставь цену или последствие выбора: после действия положение должно измениться.",
        ],
        "checks": ["Понятно, кто что видит и где находится.",
                   "Последствия предыдущего действия не исчезают.",
                   "Темп меняется: между ускорениями у героя есть время понять происходящее."],
    },
    "dialogue": {
        "label": "Живой диалог",
        "cues": ("диалог", "бесед", "разговор", "реплик", "спор", "обсужд",
                 "переговор", "допрос", "dialogue", "conversation", "banter"),
        "beats": [
            "У каждого собеседника своя цель, степень осведомлённости и манера речи.",
            "Пусть реплики отвечают не только на слова, но и на намерение; добавляй паузы и недосказанность уместно.",
            "Заверши разговор изменением решения, доверия или ситуации.",
        ],
        "checks": ["Голоса различимы без постоянных пояснений, кто говорит.",
                   "Не повторяй одно признание или реакцию разными словами.",
                   "Жесты и мысли несут смысл, а не механически сопровождают каждую реплику."],
    },
    "romance": {
        "label": "Романтика",
        "cues": ("романтик", "любов", "влюб", "поцел", "нежн", "близост",
                 "ухаж", "свидан", "признан", "ревност", "взаимност",
                 "симпати", "romance", "kiss", "affection"),
        "beats": [
            "Начни с фактического состояния отношений; не перескакивай через уже пройденные этапы.",
            "Покажи небольшое действие, несовпадение ожиданий или выбор, который раскрывает отношение.",
            "Оставь естественную взаимность или осторожность: чувство не обязано стать признанием прямо сейчас.",
        ],
        "checks": ["Каждый персонаж сохраняет собственную инициативу и границы.",
                   "Чувства проявляются через конкретные поступки и индивидуальный голос.",
                   "Избегай повторяющихся покраснений, вздохов и одинаковых метафор."],
    },
    "tension": {
        "label": "Напряжение",
        "cues": ("напряж", "тревог", "страх", "угроз", "опасност", "конфликт",
                 "подозрен", "саспенс", "ожидани", "паник", "tension", "suspense", "threat"),
        "beats": [
            "Покажи конкретный источник риска, а не объявляй, что стало страшно.",
            "Дай герою неполную информацию и нарастающее препятствие, сохранив причинность.",
            "Пусть выбор имеет цену; разреши часть напряжения или оставь понятный открытый вопрос.",
        ],
        "checks": ["Угроза подтверждается событиями или явно обозначена как предположение.",
                   "Персонажи не знают того, чего ещё не могли узнать.",
                   "Нарастание напряжения не подменяется одним громким восклицанием."],
    },
    "twist": {
        "label": "Поворот сюжета",
        "cues": ("поворот", "неожидан", "предател", "разоблач", "раскрыт",
                 "откровен", "интриг", "тайн", "сюрприз", "twist", "reveal"),
        "beats": [
            "Определи прежнее ожидание героя и читателя, не меняя задним числом подтверждённый канон.",
            "Используй уже посеянную деталь или заложи ненавязчивую предпосылку; не выдавай новую придумку за прошлый факт.",
            "Покажи, как раскрытие меняет решение и создаёт дальнейшие последствия.",
        ],
        "checks": ["Поворот правдоподобен после раскрытия и имеет причину.",
                   "Не используй внезапное знание автора как знание героя.",
                   "Если предпосылки отсутствуют, предложи закладку, а не фальшивое воспоминание."],
    },
    "reflective": {
        "label": "Внутренний мир",
        "cues": ("размыш", "воспомин", "осознан", "осмысл", "мысл", "сомнен",
                 "сожал", "одиноч", "самоанализ", "внутрен", "монолог",
                 "reflect", "thought", "memory"),
        "beats": [
            "Привяжи воспоминание или мысль к конкретному событию, ощущению или вопросу.",
            "Покажи противоречие между намерением, страхом и личным опытом героя.",
            "Пусть размышление меняет действие, решение либо способ видеть другого человека.",
        ],
        "checks": ["Мысли принадлежат именно выбранному герою.",
                   "Не пересказывай читателю уже показанную сцену.",
                   "Внутренний монолог движет историю, а не заменяет её."],
    },
    "cinematic": {
        "label": "Кинематографическая сцена",
        "cues": ("кинематограф", "визуал", "кадр", "монтаж", "атмосфер",
                 "пейзаж", "панорам", "красочн", "описан", "cinematic", "visual"),
        "beats": [
            "Введи место одной выразительной деталью; затем выдели то, что замечает герой.",
            "Чередуй движение, речь, паузы и ощущение среды, сохраняя одну перспективу.",
            "Заверши на конкретном образе или изменении, которое ведёт к следующей сцене.",
        ],
        "checks": ["Образные детали связаны с происходящим и настроением героя.",
                   "Нет бессмысленной смены ракурса или знаний.",
                   "Пространство ясно без избыточных перечислений и клишированных описаний."],
    },
}

COMMON_INSTRUCTION = (
    "Пиши живую художественную сцену, а не конспект. Выбери ограниченную перспективу "
    "с учётом авторского задания; не приписывай герою чужие мысли и недоступное знание. "
    "Сохраняй установленные характеры, хронологию, силы и отношения. Голоса персонажей "
    "различай словарём, ритмом и намерением. Внутреннюю речь выделяй только там, где она "
    "меняет понимание или выбор; не комментируй уже очевидные реплики. Показывай эмоции "
    "через конкретное действие, реакцию и последствия. Не повторяй одинаковые жесты, "
    "начала абзацев и готовые формулы. Фразы и абзацы варьируй по смыслу, не искусственно. "
    "Уважай авторский замысел; новые предположения не выдавай за установленные факты. "
    "Не добавляй в художественный текст план или редакторский отчёт, если он не запрошен."
)


def _norm(s):
    return s.casefold().replace("ё", "е")


def _wordlist(text):
    return [_norm(x.group()) for x in WORD.finditer(text)]


def _excerpt(text, maximum=MAX_EXCERPT):
    return text if len(text) <= maximum else text[:maximum - 1] + "…"


def _source(part):
    return {"part_id": part["id"], "chapter": part["chapter"], "part": part["part"],
            "label": f"Глава {part['chapter']}, часть {part['part']}"}


def _line_preview(lines):
    return _excerpt("\n".join(lines))


def _matching_cues(text, cues):
    matches = list(WORD.finditer(text))
    words = [_norm(m.group()) for m in matches]
    found = []
    negations = {"без", "не", "исключи", "убери", "избегай", "никакой", "никаких", "no", "not", "without"}
    for index, word in enumerate(words):
        if not any(word.startswith(cue) for cue in cues):
            continue
        preceding = []
        # Negation only applies inside the same short phrase. A comma or
        # contrast conjunction often starts a new instruction.
        for j in range(index-1,max(-1,index-3),-1):
            if re.search(r"[,.!?;:—\n]",text[matches[j].end():matches[j+1].start()]) or words[j] in {"а","но","but"}:
                break
            preceding.insert(0,words[j])
        if any(w in negations for w in preceding) and preceding != ["не", "только"]:
            continue
        if word not in found:
            found.append(word)
    return found


def _find_approach(question, intent, body, title, premise):
    # Explicit request outranks stored part intent; manuscript and premise only
    # serve as tie-break/default signals when the author did not give a new aim.
    sources = ((question, "В задании"),
               (intent, "В замысле части"),
               (title, "В названии части"),
               (body[-3000:], "В конце черновика"),
               (premise, "В замысле романа"))
    candidates = []
    for pos, (key, item) in enumerate(APPROACHES.items()):
        best = [(prefix, _matching_cues(text, item["cues"]))
                for text, prefix in sources]
        # Lexicographic per-source cue counts: intent cannot outweigh one
        # explicit term in a later, deliberate request.
        counts = tuple(min(5, len(hits)) for _, hits in best)
        if not any(counts):
            continue
        first = next((prefix, hits) for prefix, hits in best if hits)
        candidates.append((tuple(-x for x in counts), pos, key, first))
    if not candidates:
        return "cinematic", "Явных признаков другого режима нет; выбран общий образный подход."
    _, _, key, (prefix, hits) = min(candidates)
    return key, prefix + " найдены признаки: «" + "», «".join(hits[:3]) + "»."


def _metrics(text):
    lines = [line for line in text.splitlines() if line.strip()]
    words = _wordlist(text)
    sentences = [m.group().strip() for m in SENTENCE.finditer(text) if _wordlist(m.group())]
    lengths = [len(_wordlist(s)) for s in sentences]
    paragraphs = [len(_wordlist(s)) for s in lines]
    dialogue_lines = 0
    dialogue_words = 0
    for line in lines:
        if DIALOGUE.match(line):
            # This marker counts the entire dialogue line, including attribution;
            # quoted speech in otherwise unmarked lines is counted inside quotes.
            dialogue_lines += 1
            dialogue_words += len(_wordlist(line))
        else:
            quoted = [a or b for a,b in QUOTE.findall(line)]
            if quoted:
                dialogue_lines += 1
                dialogue_words += sum(len(_wordlist(s)) for s in quoted)
    return {
        "characters": len(text),
        "words": len(words),
        "sentences": len(sentences),
        "paragraphs": len(lines),
        "dialogue_lines": dialogue_lines,
        "dialogue_words": dialogue_words,
        "dialogue_share": round(dialogue_words / len(words), 3) if words else 0,
        "avg_sentence_words": round(sum(lengths) / len(lengths), 1) if lengths else 0,
        "max_sentence_words": max(lengths, default=0),
        "avg_paragraph_words": round(sum(paragraphs) / len(paragraphs), 1) if paragraphs else 0,
        "max_paragraph_words": max(paragraphs, default=0),
    }, lines, sentences, lengths, paragraphs


def _fact_excerpt(raw, key):
    for line in raw.splitlines():
        if ":" in line and " ".join(_norm(line.split(":",1)[0]).split()) == key:
            return _excerpt(line)
    return ""


def _canon_findings(c, app, novel, part):
    findings = []
    try:
        proposed = _facts(part["facts"])
    except ValueError as exc:
        # Drafts may hold incomplete literal facts by design; explain instead of
        # blocking all other scene checks or falsely interpreting partial data.
        dubious = next((s for s in part["facts"].splitlines() if s.strip() and
                       (":" not in s or not all(v.strip() for v in s.split(":",1)))), "")
        return [{"kind":"canon-format","severity":"warning","excerpt":_excerpt(dubious or part["facts"]),
                 "reason":str(exc)}]
    canon, _ = app._canon(c,novel,(part["chapter"],part["part"]))
    for key, value in proposed.items():
        previous = canon.get(key)
        if previous is None or value["value"] == previous["value"]:
            continue
        source_part = c.execute("SELECT id,chapter,part FROM novel_parts WHERE id=? AND novel_id=?",
                                (previous["part_id"],novel["id"])).fetchone() if previous["part_id"] is not None else None
        source = {"part_id":previous["part_id"],"label":previous["source"],
                  "chapter":source_part["chapter"] if source_part else None,
                  "part":source_part["part"] if source_part else None,
                  "key":previous["key"],"expected":previous["value"],"proposed":value["value"]}
        findings.append({"kind":"canon-change","severity":"warning",
                         "excerpt":_fact_excerpt(part["facts"],key),
                         "reason":"Предложенный факт отличается от прямо записанного канона до сцены; "
                                  "это может быть намеренным изменением, требуется авторская проверка.",
                         "source":source})
        if len(findings) >= 10:
            break
    return findings


def _repeat_lines(lines):
    groups = {}
    for line in lines:
        normalized = " ".join(_wordlist(line))
        if len(normalized) < 20 or len(normalized.split()) < 4:
            continue
        groups.setdefault(normalized,[]).append(line)
    out = []
    for copies in groups.values():
        if len(copies) < 2:
            continue
        out.append({"kind":"repeat-line","severity":"hint","excerpt":_excerpt(copies[0]),
                    "reason":f"Эта строка с теми же словами встречается в сцене {len(copies)} раза. "
                             "Уместный повтор может быть художественным приёмом."})
        if len(out) >= 4:
            break
    return out


def _grams(words, length):
    result = {}
    for pos in range(len(words)-length+1):
        key = tuple(words[pos:pos+length])
        result.setdefault(key,[]).append(pos)
    return result


def _token_excerpt(text, matches, begin, end):
    return _excerpt(text[matches[begin].start():matches[end-1].end()])


def _repeat_phrases(text):
    matches = list(WORD.finditer(text))
    words = [_norm(x.group()) for x in matches]
    out, occupied = [], set()
    for phrase, occurrences in _grams(words,6).items():
        if len(" ".join(phrase)) < 25 or len(set(phrase)) < 3 or len(occurrences) < 2:
            continue
        first = occurrences[0]
        second = next((i for i in occurrences[1:] if i >= first+6),None)
        if second is None or any(i in occupied for i in range(first,first+6)):
            continue
        # Extend only a little; overlapping shifted windows are one finding.
        end = 6
        while end < 15 and second+end < len(words) and first+end < second and words[first+end] == words[second+end]:
            end += 1
        occupied.update(range(first,first+end))
        occupied.update(range(second,second+end))
        out.append({"kind":"repeat-phrase","severity":"hint",
                    "excerpt":_token_excerpt(text,matches,first,first+end),
                    "reason":"Последовательность из одних и тех же слов встречается как минимум дважды. "
                             "Проверь, не стала ли формула шаблоном."})
        if len(out) >= 4:
            break
    return out


def _prior_repeats(text, previous):
    matches = list(WORD.finditer(text))
    words = [_norm(x.group()) for x in matches]
    pmatches = list(WORD.finditer(previous["body"]))
    pwords = [_norm(x.group()) for x in pmatches]
    want = _grams(pwords,8)
    out, occupied = [], set()
    for pos in range(len(words)-7):
        phrase = tuple(words[pos:pos+8])
        locations = want.get(phrase)
        if not locations or len(" ".join(phrase)) < 35 or len(set(phrase)) < 4:
            continue
        if any(i in occupied for i in range(pos,pos+8)):
            continue
        start = locations[0]
        end = 8
        while end < 18 and pos+end < len(words) and start+end < len(pwords) and words[pos+end] == pwords[start+end]:
            end += 1
        occupied.update(range(pos,pos+end))
        out.append({"kind":"previous-repeat","severity":"hint",
                    "excerpt":_token_excerpt(text,matches,pos,pos+end),
                    "reason":"Эта последовательность слов уже встречалась в непосредственно предыдущей принятой части. "
                             "Повтор может быть цитатой или намеренной отсылкой.",
                    "source":{**_source(previous),"excerpt":_token_excerpt(previous["body"],pmatches,start,start+end)}})
        if len(out) >= 3:
            break
    return out


def _rhythm(metrics, lines, sentences, lengths, paragraphs):
    out = []
    for sentence, n in zip(sentences,lengths):
        if n >= 55:
            out.append({"kind":"sentence-rhythm","severity":"hint","excerpt":_excerpt(sentence),
                        "reason":f"Длинное предложение ({n} слов по локальному подсчёту). "
                                 "Проверь ясность и дыхание фразы."})
            break
    for paragraph, n in zip(lines,paragraphs):
        if n >= 130:
            out.append({"kind":"paragraph-rhythm","severity":"hint","excerpt":_excerpt(paragraph),
                        "reason":f"Абзац примерно из {n} слов. Если он затрудняет чтение, "
                                 "проверь естественное место для паузы."})
            break
    for i in range(max(0,len(lengths)-5)):
        if all(0 < n <= 4 for n in lengths[i:i+6]):
            out.append({"kind":"sentence-rhythm","severity":"hint","excerpt":_excerpt(" ".join(sentences[i:i+6])),
                        "reason":"Шесть коротких предложений подряд. Это может быть намеренный высокий темп; "
                                 "проверь, не стал ли он монотонным."})
            break
    if metrics["words"] >= 120 and metrics["dialogue_share"] >= .85:
        sample = next((line for line in lines if DIALOGUE.match(line) or QUOTE.search(line)), "")
        out.append({"kind":"dialogue-share","severity":"hint","excerpt":_excerpt(sample),
                    "reason":"Высокая доля слов в строках с прямой речью. Проверь место, паузы, действия и "
                             "реакции, если они нужны этой сцене."})
    return out


class SceneCraftMixin:
    def scene_plan(self, novel_id, part_id, question="", approach="auto"):
        question = _text(question,"Задание",4000,True)
        if not isinstance(approach,str) or approach not in ("auto",*APPROACHES):
            raise ValueError("Неизвестный подход к сцене")
        with self.db() as c:
            n = self._novel(c,novel_id)
            p = self._part(c,novel_id,part_id)
            if approach == "auto":
                approach, reason = _find_approach(question,p["intent"],p["body"],p["title"],n["premise"])
            else:
                reason = "Выбран автором вручную."
        item = APPROACHES[approach]
        beats, checks = list(item["beats"]), list(item["checks"])
        return {
            "approach":approach,"label":item["label"],"reason":reason,
            "instruction":COMMON_INSTRUCTION+"\nПодход: "+item["label"]+".\n"
                          +" ".join(beats)+"\nСамопроверка: "+" ".join(checks),
            "beats":beats,"checks":checks,
        }

    def scene_check(self, novel_id, part_id, text=None):
        with self.db() as c:
            n = self._novel(c,novel_id)
            p = self._part(c,novel_id,part_id)
            # None explicitly means the saved draft; empty unsaved input is valid.
            if text is None:
                text = p["body"]
            else:
                if not isinstance(text,str) or len(text)>MAX_BODY or "\0" in text:
                    raise ValueError("Рукопись: до 24000 символов")
            facts = _canon_findings(c,self,n,p)
            previous = c.execute(
                """SELECT id,chapter,part,body FROM novel_parts WHERE novel_id=? AND status='accepted'
                   AND (chapter<? OR (chapter=? AND part<?)) ORDER BY chapter DESC,part DESC LIMIT 1""",
                (novel_id,p["chapter"],p["chapter"],p["part"])).fetchone()
        metrics, lines, sentences, lengths, paragraphs = _metrics(text)
        findings = (facts + _repeat_lines(lines) + _repeat_phrases(text) +
                    (_prior_repeats(text,previous) if previous and text else []) +
                    _rhythm(metrics,lines,sentences,lengths,paragraphs))
        return {
            "metrics":metrics,"findings":findings[:MAX_FINDINGS],
            "note":"Локальные измерения и буквальные совпадения, не оценка художественного качества. "
                   "Диалоговые строки включают авторские ремарки; границы предложений приблизительны. "
                   "Факты проверены по сохранённым полям части и канону до неё, а не по смыслу прозы.",
        }

    def scene_diff(self,before,after):
        return scene_diff(before,after)


def scene_diff(before,after):
    # Accept at most the application's own scene length, no partial replacement.
    for value in (before,after):
        if not isinstance(value,str) or len(value)>MAX_BODY or "\0" in value:
            raise ValueError("Каждый сравниваемый текст — до 24000 символов")
    blines, alines = before.splitlines(), after.splitlines()
    bwords = [m.group() for m in WORD.finditer(before)]
    awords = [m.group() for m in WORD.finditer(after)]
    compared_b = min(MAX_DIFF_WORDS,len(bwords)); compared_a = min(MAX_DIFF_WORDS,len(awords))
    word_partial = compared_b < len(bwords) or compared_a < len(awords)
    changed_words = difflib.SequenceMatcher(None,bwords[:MAX_DIFF_WORDS],awords[:MAX_DIFF_WORDS],autojunk=True).get_opcodes()
    removed = sum(j-i for op,i,j,k,l in changed_words if op != "equal")
    added = sum(l-k for op,i,j,k,l in changed_words if op != "equal")
    limit_b = min(MAX_DIFF_LINES,len(blines)); limit_a = min(MAX_DIFF_LINES,len(alines))
    line_partial = limit_b < len(blines) or limit_a < len(alines)
    lineops = difflib.SequenceMatcher(None,blines[:MAX_DIFF_LINES],alines[:MAX_DIFF_LINES],autojunk=True).get_opcodes()
    changes = [(op,i,j,k,l) for op,i,j,k,l in lineops if op!="equal"]
    operations = [{
        "type":op,"before":_line_preview(blines[i:j]),"after":_line_preview(alines[k:l]),
        "before_line":i+1,"after_line":k+1,"before_count":j-i,"after_count":l-k
    } for op,i,j,k,l in changes[:MAX_DIFF_OPERATIONS]]
    truncated = word_partial or line_partial or len(changes)>MAX_DIFF_OPERATIONS or any(
        len("\n".join(blines[i:j]))>MAX_EXCERPT or len("\n".join(alines[k:l]))>MAX_EXCERPT
        for _,i,j,k,l in changes[:MAX_DIFF_OPERATIONS])
    return {"metrics":{
        "before_words":len(bwords),"after_words":len(awords),
        "before_lines":len(blines),"after_lines":len(alines),
        "before_characters":len(before),"after_characters":len(after),
        "added_words":added,"removed_words":removed,
        "compared_before_words":compared_b,"compared_after_words":compared_a,
        "compared_before_lines":limit_b,"compared_after_lines":limit_a,
        "word_counts_partial":word_partial,"line_counts_partial":line_partial,
        "changed_lines_before":sum(j-i for _,i,j,k,l in changes),
        "changed_lines_after":sum(l-k for _,i,j,k,l in changes),
    },"operations":operations,"truncated":truncated,
        "note":"Буквальное сравнение слов и строк, не минимальное число редакторских правок. Сравнение ограничено первыми 6000 словами, "
               "1500 строками и 30 группами правок; длинные выдержки обозначены многоточием. "
               "Авторский текст не меняется."}
