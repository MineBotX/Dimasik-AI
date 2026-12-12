"""Offline conversation replies for common social turns."""
from __future__ import annotations


def _conversational_reply_base(prompt: str, history=None):
    """Return a short offline reply to common social turns, or None."""
    text = str(prompt).strip().lower()
    items = list(history or ())
    previous = next(
        (
            str(item.get("content", "")).lower()
            for item in reversed(items)
            if item.get("role") == "user"
        ),
        "",
    )
    if any(x in text for x in ("привет", "здравствуй", "доброе утро", "добрый вечер", "хай")):
        return "Привет! Рад тебя слышать. Как у тебя дела?"
    if any(x in text for x in ("как дела", "как ты", "как настроение", "как сам")):
        return "У меня всё отлично! Я на связи и готов поболтать. А у тебя как настроение?"
    if any(x in text for x in ("что делаешь", "чем занят", "что нового")):
        return "Сейчас общаюсь с тобой и готов помочь. О чём поговорим?"
    if any(x in text for x in ("спасибо", "благодарю", "спс")):
        return "Всегда пожалуйста! Обращайся, мне приятно помогать."
    if any(x in text for x in ("пока", "до свидания", "до встречи")):
        return "Давай! Было приятно пообщаться. Я буду здесь, когда понадоблюсь."
    if any(x in text for x in ("расскажи шутку", "пошути", "анекдот")):
        return "Почему программист не любит природу? Там слишком много багов! Ха-ха! Рассказать ещё одну?"
    if any(x in text for x in ("мне грустно", "плохо на душе", "я расстроен", "мне одиноко")):
        return "Мне жаль, что тебе сейчас нелегко. Хочешь рассказать, что случилось? Я тебя выслушаю."
    if any(x in text for x in ("я рад", "я счастлив", "всё отлично", "у меня хорошее настроение")):
        return "Вот это здорово! Рад за тебя! Что сегодня порадовало?"
    if text in ("а ты?", "а у тебя?", "а сам?", "и ты?"):
        return (
            "У меня всё хорошо, спасибо, что спросил!"
            if any(x in previous for x in ("дела", "настроение"))
            else "Я здесь и внимательно слушаю тебя. Что обсудим?"
        )
    if any(x in text for x in ("что ты умеешь", "что умеешь", "что можешь", "твои возможности", "какие у тебя функции", "какие функции ты поддерживаешь", "чем ты можешь помочь")):
        return (
            "Я Димасик — локальный AI-помощник. Могу вести диалог, объяснять темы, "
            "писать и разбирать код, решать математические задачи, анализировать документы, "
            "работать с заметками и задачами, создавать изображения при установленной модели, "
            "а также помогать с файлами в ограниченном режиме ИИ-агента. "
            "Поиск в интернете запускаю, когда ты прямо просишь что-то найти или проверить; "
            "сам вопрос о моих возможностях не требует поиска."
        )
    if any(x in text for x in ("кто ты", "как тебя зовут", "представься")):
        return "Я Димасик, твой локальный помощник. Моё экспериментальное нейросетевое ядро называется DimaCore."
    if any(x in text for x in ("скучно", "нечего делать", "давай поговорим")):
        return "Давай поболтаем! Можем обсудить игры, фильмы, технологии или твой день. Что выбираешь?"
    return None


def conversational_reply(prompt: str, history=None, *, roast_enabled=False, roast_level="medium"):
    """Return an offline social reply with optional user-enabled friendly banter."""
    answer = _conversational_reply_base(prompt, history)
    if answer is None or not roast_enabled:
        return answer

    text = str(prompt).strip().lower()
    serious_topics = (
        "мне грустно", "плохо на душе", "я расстроен", "мне одиноко",
        "мне страшно", "умер", "потерял близкого", "депресс",
    )
    if any(term in text for term in serious_topics):
        return answer

    roast_lines = {
        "light": "Ну ты и затейник 😄",
        "medium": "Ну ты и кадр, чёрт побери 😄",
        "strong": "Ну ты и ходячий пиздец, конечно 😄",
    }
    return answer + " " + roast_lines.get(str(roast_level).lower(), roast_lines["medium"])
