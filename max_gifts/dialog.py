"""MAX conversation. All actions are scoped to the current screen revision."""

import os
from dataclasses import dataclass, field, replace


def full_songs():
    return os.getenv("APP_ENV") == "dev" and os.getenv("FULL_SONGS") == "1"


STYLES = {
    "acoustic": "Шансон",
    "ballad": "Нежная баллада",
    "pop": "Праздничный поп",
    "rock": "Рок",
    "folk": "Народная",
    "retro": "Ретро",
    "dance": "Танцевальная",
    "auto": "Выбрать за меня",
}
MORE = {
    "jazz": "Джаз",
    "rap": "Рэп",
    "disco": "Диско",
    "romance": "Романс",
    "blues": "Блюз",
    "country": "Кантри",
    "reggae": "Регги",
    "indie": "Инди",
    "waltz": "Вальс",
    "lullaby": "Колыбельная",
    "orchestral": "Оркестровая",
    "retro80": "Поп 80-х",
}
MOODS = {
    "warm": "💛 Душевная",
    "party": "🎉 Праздничная",
    "sad": "🌧 Грустная",
    "grand": "✨ Торжественная",
    "funny": "😄 С доброй подколкой",
    "romantic": "💕 Романтичная",
    "calm": "🌙 Спокойная",
    "auto": "🎲 Выберите за меня",
}
MORE.update({
    "skablend": "Ска-панк", "punk": "Панк-рок", "metal": "Метал", "synth": "Синти-поп",
    "soul": "Соул", "rnb": "R&B", "funk": "Фанк", "house": "Хаус", "techno": "Техно",
    "latino": "Латино", "tango": "Танго", "bossa": "Босанова", "swing": "Свинг",
    "gospel": "Госпел", "opera": "Опера", "ska": "Ска", "dnb": "Драм-н-бейс",
    "classical": "Классика", "hardrock": "Хард-рок", "musical": "Мюзикл",
    "salsa": "Сальса", "lofi": "Лоу-фай", "phonk": "Фонк", "wedding": "Свадебный поп",
})
VOICE_FIELDS = {
    "story", "who", "occasion", "memory", "wish", "song_feedback", "sound_brief",
    "card", "poem", "rewrite", "suggest",
}
VOICE = {"auto": "На ваш выбор", "male": "Мужской", "female": "Женский"}
MUSIC = {
    "auto": "На ваш выбор",
    "piano": "Фортепиано",
    "guitar": "Гитара",
    "strings": "Струнные",
}
OCCASIONS = {
    "birthday": "День рождения",
    "anniversary": "Юбилей",
    "wedding": "Свадьба",
    "newyear": "Новый год",
    "thanks": "Благодарность",
}
PRICE = 199
OFFER = f"Разовый платёж {PRICE} ₽ за два исполнения одной песни в MP3 и открытку JPG. Можно скачать и переслать. После оплаты доступна одна переделка. Файлы доступны 30 дней с момента оплаты."
FIELDS = {
    "suggest": (
        "Какую строку переписать? Например, «2 Добавь про воскресные пироги».",
        3,
        240,
    ),
    "story": (
        "🎁 Для кого песня? Расскажите своими словами, как другу. Добавьте повод, тёплое воспоминание, шутку или пожелание.\n\n🎶 Если уже знаете, как должно звучать, укажите жанр или опишите на примере: «Как тёплая песня у костра, под гитару». Например: «Маме Свете на юбилей. Мы пекли пироги по воскресеньям. Хочу тёплую песню с гитарой».",
        3,
        1800,
    ),
    "sound_brief": (
        "🎛 Как должна звучать песня? Например, «Бодрый шансон с гитарой и женским голосом».",
        3,
        350,
    ),
    "song_feedback": (
        "✨ Что изменить в песне? Например, «Сделайте бодрее, уберите шутку про окна, припев оставьте».",
        3,
        400,
    ),
    "who": (
        "👤 Как зовут человека и кем он вам приходится? Например, «Моя сестра Аня».",
        1,
        90,
    ),
    "occasion": ("🎁 Какой повод? Выберите или напишите свой.", 1, 90),
    "memory": ("📖 Какую историю про этого человека стоит спеть? Это может быть смешной случай, семейная традиция или момент, который вы до сих пор вспоминаете.", 1, 700),
    "wish": ("💛 Что хотите пожелать или за что поблагодарить?", 1, 500),
    "poem": (
        "Пришлите свои стихи одним сообщением. Сохраним строки как есть.",
        3,
        2600,
    ),
    "pronounce": (
        "Как произнести имя? Выделите ударную гласную. Например, «МарИна». Слова песни останутся прежними.",
        1,
        90,
    ),
    "rewrite": ("Пришлите исправленный текст песни целиком.", 3, 2600),
    "name": (
        "Как заменить имя? Напишите старое и новое через знак =. Например, «Аня = Анна». Заменим только точные совпадения. Результат можно проверить.",
        3,
        160,
    ),
    "line": (
        "Напишите номер и новую строку, например «2 Спасибо за наши рассветы».",
        3,
        220,
    ),
    "card": (
        "💌 Что написать на открытке? Например: «Мамочка, с юбилеем! Твоя Аня».",
        1,
        300,
    ),
}
WAIT = {
    "speech": "расшифровку голоса",
    "suggest": "вариант строки",
    "lyrics": "текст песни",
    "preview": "фрагмент",
    "image": "открытку",
}


class LimitReached(Exception):
    pass


@dataclass(frozen=True)
class Draft:
    stage: str = "menu"
    revision: int = 0
    history: str = ""
    style: str = ""
    data: dict = field(default_factory=dict)


def media(kind, token):
    return {"type": kind, "payload": {"token": token}}


def library(gifts, cards):
    return [gift for gift in gifts if ("audio1" not in gift) == cards]


def song_title(history, lyrics=""):
    """Use the dedication from the brief, or the first useful line of saved lyrics."""
    for text in (history, lyrics):
        for line in text.splitlines():
            title = line.strip().split(". ", 1)[0].strip(" .")
            if len(title) > 4 and not title.startswith("["):
                return title[:58].rstrip() + ("…" if len(title) > 58 else "")
    return "Песня для тебя"


def screen(d, gifts=(), samples=None, notice=""):
    s, x = d.stage, d.data
    samples = samples or {}
    buttons, attachments = [], []

    def add(label, action):
        buttons.append(
            [{"type": "callback", "text": label, "payload": f"{d.revision}:{action}"}]
        )

    def choices(options):
        for i, (key, label) in enumerate(options.items()):
            add(label, "pick." + key)
            if i % 2 and max(len(row[0]["text"]) for row in buttons[-2:]) <= 18:
                buttons[-2:] = [buttons[-2] + buttons[-1]]

    def sound():
        return " · ".join(
            [
                (STYLES | MORE)[d.style],
                "вокал — " + VOICE[x.get("voice", "auto")].lower(),
                "инструменты — " + MUSIC[x.get("music", "auto")].lower(),
            ]
        )

    if s == "menu":
        title = "🎵 Споёмся — песня в подарок\n\nРасскажите, кого хотите поздравить. Одного воспоминания, семейной шутки или пары слов о человеке хватит для начала. 💛\n\n🎶 Бот напишет слова и пришлёт два исполнения прямо в чат. Выберите любимое и перешлите близкому.\n🎙 Историю можно написать или надиктовать."
        if full_songs():
            title += "\n\n🎁 В тестовом боте оба исполнения бесплатны."
        add("🎵 Создать песню", "new")
        add("🎧 Мои песни", "gifts")
        add("💌 Создать открытку", "card")
        add("🖼 Мои открытки", "cards")
        if x.get("card"):
            add("Продолжить открытку", "card_resume")
        if x.get("resume") and (x["resume"] != "checkout" or not full_songs()):
            add("Продолжить черновик", "resume")
        if samples:
            add("Послушать примеры", "examples")
        add("Помощь", "help")
    elif s == "reset":
        title = (
            "Есть незаконченная песня. Продолжить её или начать новую?"
        )
        add("Начать новую", "reset")
        add("Продолжить черновик", "resume")
    elif s == "help":
        title = (
            ("Сейчас обе песни бесплатны. Отправьте историю, выберите стиль и нажмите «Создать песню»." if full_songs() else OFFER)
            + "\n\n/menu — вернуться в меню. Черновик сохранится. Для подарка не нужны телефон и адрес получателя. Музыка оригинальная, без копирования исполнителей."
        )
        add("Как переслать", "share")
    elif s == "share":
        title = "Выберите нужную запись или открытку в чате, откройте меню сообщения и нажмите «Переслать». Выберите получателя и подтвердите отправку. Бот никому не отправляет подарок сам."
    elif s in FIELDS:
        title, _, _ = FIELDS[s]
        if s in VOICE_FIELDS and x.get("voice_enabled"):
            title += "\n\n🎙 Напишите или надиктуйте ответ. Для голосового нажмите микрофон рядом с полем сообщения."
        if s == "story":
            if x.get("occasion"):
                title = "Повод — " + x["occasion"] + "\n" + title
                add("Изменить повод", "occasion")
            if d.history:
                title += "\n\nСейчас в черновике\n" + d.history
            add("Описать по шагам", "who")
            add("У меня есть стихи", "poem")
        if s == "occasion":
            choices(OCCASIONS)
        if s in ("memory", "wish"):
            add("Пропустить", "skip")
        if s in ("line", "suggest"):
            lines = x["lyrics"].split("\n")
            title += "\n\n" + "\n".join(
                f"{i}. {line}" for i, line in enumerate(lines, 1)
            )
        if s == "poem" and d.history:
            title += "\n\n" + d.history
        if s == "rewrite":
            title += "\n\n" + x["lyrics"]
            add("Исправить имя", "name")
            add("Заменить строку", "line")
            buttons[-2:] = [buttons[-2] + buttons[-1]]
            add("Предложить строку", "suggest")
            add("Новый текст", "regenerate")
    elif s in ("style", "more", "examples"):
        title = "🎼 Выберите жанр песни"
        if s == "examples":
            title = "Выберите пример. У вашей песни будет своя мелодия."
            choices({k: v for k, v in (STYLES | MORE).items() if k in samples})
        elif s == "style":
            add("✨ Выбрать за меня", "pick.auto")
            choices({k: v for k, v in STYLES.items() if k != "auto"})
            add("Ещё стили", "more")
            if samples:
                add("Послушать примеры", "examples")
        else:
            title = "🎶 Ещё музыкальные стили"
            page = min(x.get("genre_page", 0), (len(MORE) - 1) // 9)
            title = f"🎶 Ещё жанры · {page + 1} из {(len(MORE) + 8) // 9}"
            choices(dict(list(MORE.items())[page * 9:page * 9 + 9]))
            if page:
                add("← Предыдущие жанры", f"genres.{page - 1}")
            if (page + 1) * 9 < len(MORE):
                add("Следующие жанры →", f"genres.{page + 1}")
    elif s == "sample":
        title = (STYLES | MORE)[x["sample"]]
        if x["sample"] in samples:
            attachments.append(media("audio", samples[x["sample"]]))
            add("Хочу так", "choose")
    elif s == "mood":
        title = "🎈 Выберите настроение для вашей песни"
        choices(MOODS)
    elif s in ("voice", "music"):
        title = (
            "Выберите голос" if s == "voice" else "Какой инструмент выделить в песне?"
        )
        choices(VOICE if s == "voice" else MUSIC)
    elif s == "adapt":
        title = "Звучание изменилось. Подстроить слова под новый ритм?"
        add("Оставить слова", "keep")
        add("Предложить правки", "adapt")
    elif s == "review":
        lyrics = x.get("lyrics")
        if x.get("settings"):
            title = "Настройки песни\n\n" + sound()
            add("Стиль", "style")
            add("Голос", "voice")
            buttons[-2:] = [buttons[-2] + buttons[-1]]
            add("Инструменты", "music")
            add("Готово", "settings")
        elif not lyrics:
            parts = ["Мелодичный поп" if d.style == "auto" else (STYLES | MORE)[d.style]]
            if x.get("voice", "auto") != "auto":
                parts.append(VOICE[x["voice"]].lower() + " голос")
            if x.get("music", "auto") != "auto":
                parts.append(MUSIC[x["music"]].lower())
            title = "🎶 " + " · ".join(parts) + "\n\n" + d.history
            title += "\n\n" + ("Два полных исполнения бесплатно." if full_songs() else f"Два отрывка бесплатно. Обе песни целиком — {PRICE} ₽.")
            add("🎵 Создать песню", "song")
            if x.get("sound_brief"):
                title += "\n\nПожелания к звучанию — " + x["sound_brief"]
            add("🎛 Изменить звучание" if x.get("sound_brief") else "🎛 Описать звучание", "sound_brief")
            add("Изменить историю", "story")
            add("Настройки", "settings")
            buttons[-2:] = [buttons[-2] + buttons[-1]]
        else:
            title = "Слова песни\n\n" + lyrics
            if x.get("facts"):
                title += (
                    "\n\nИз вашей истории — "
                    + " · ".join(x["facts"])
                    + ". Проверьте имена и детали."
                )
            add("🎵 Спеть эти слова" if full_songs() else "Утвердить слова", "approve")
            if x.get("sound_brief"):
                title += "\n\nПожелания к звучанию — " + x["sound_brief"]
            add("🎛 Изменить звучание" if x.get("sound_brief") else "🎛 Описать звучание", "sound_brief")
            add("Новый текст", "regenerate")
            add("Править текст", "rewrite")
            buttons[-2:] = [buttons[-2] + buttons[-1]]
            add("Настройки", "settings")
    elif s == "transcript":
        title = (
            "Проверьте, как распознано голосовое. Можно прислать исправленный ответ текстом.\n\n"
            + x["transcript"]
        )
        add("Всё верно", "confirm_voice")
        add("Записать заново", "retry_voice")
    elif s == "proposal":
        title = "Проверьте изменения. Сохранить эту версию?\n\n" + x["proposal"]
        add("Сохранить", "save")
        add("Оставить прежнюю", "discard")
    elif s == "approved":
        title = "Слова утверждены.\n" + sound() + "\n\n" + OFFER
        if full_songs():
            title = "Слова сохранены. Попробуем записать песню ещё раз?"
            add("Записать песню", "preview")
        elif x.get("redo_source"):
            title = "После нажатия вы используете одну переделку по заказу.\n" + sound()
            add("Сделать переделку", "preview")
        else:
            title += "\nФрагменты бесплатны. Выкупить песню можно в течение 48 часов."
            add("Получить фрагмент", "preview")
        add("🎛 Изменить звучание", "sound_brief")
        add("Вернуться к словам", "review")
    elif s == "waiting":
        title = (
            "Готовим "
            + WAIT.get(x["task"], "новую версию текста")
            + ". Можно выйти в меню. Черновик сохранён."
        )
        if x["task"] == "speech":
            title = "Подождите немного. Черновик сохранён."
        if x["task"] == "preview" or x.get("auto_song") and x["task"] == "lyrics":
            if x["task"] == "lyrics":
                title = "💛▫️▫️  1 из 3 · Пишем слова\n\nСобираем тепло из вашей истории и превращаем его в куплеты и припев."
            elif x.get("music_step"):
                title = "💛💜💚  3 из 3 · Готовим записи\n\nОба исполнения записаны. Осталось подготовить файлы, чтобы их было удобно послушать и переслать."
            else:
                title = "💛💜▫️  2 из 3 · Записываем песню\n\nПодбираем мелодию и голос. Готовим два исполнения, чтобы вы могли выбрать любимое."
            title += "\n\n⏱ Обычно весь процесс занимает 2–4 минуты."
    elif s == "checkout":
        attachments.append(media("audio", x["clip"]))
        title = "Послушайте два исполнения подряд, по 20 секунд каждое.\n\n" + OFFER
        if full_songs() and x.get("second_audio"):
            attachments.clear()
            title = "🎉 Песня готова\n\nОба исполнения сохранены в «Моих песнях»."
            add("🎧 Мои песни", "gifts")
            add("🎵 Создать песню", "another")
            add("Переделать песню", "song_feedback")
        elif x.get("remade"):
            title = "Переделка готова. Послушайте оба варианта."
        elif x.get("redo_source"):
            title = "Заказ оплачен. Можно один раз изменить слова или звучание."
            add("Переделать песню", "song_feedback")
        elif x.get("payment_url"):
            buttons.append(
                [
                    {
                        "type": "link",
                        "text": f"Оплатить {PRICE} ₽",
                        "url": x["payment_url"],
                    }
                ]
            )
        else:
            title = "🎧 Два варианта вашей песни в одной записи. Второй начинается с 0:20.\n\nПока доступны только фрагменты."
            add("Изменить слова", "review")
    elif s == "card_review":
        title = "💌 Черновик открытки\n\n" + x["card"]
        if x.get("cards_enabled"):
            add("✨ Создать бесплатно", "image")
        else:
            title += "\n\nСоздание картинки пока недоступно. Текст сохранён."
        add("Исправить надпись", "card")
    elif s == "gifts":
        cards = bool(x.get("cards"))
        gifts = library(gifts, cards)
        title = "🖼 Мои открытки" if cards else "🎧 Мои песни"
        if not gifts:
            title += "\n\nЗдесь появятся готовые открытки." if cards else "\n\nЗдесь появятся готовые песни."
            if cards:
                add("💌 Создать открытку", "card")
            else:
                add("🎵 Создать песню", "new")
        for gift in gifts[x.get("page", 0) : x.get("page", 0) + 5]:
            add(f'{gift["label"][:48]} · №{gift["id"]}', "gift." + str(gift["id"]))
        if x.get("page", 0) + 5 < len(gifts):
            add("Дальше", "next")
        if x.get("page", 0):
            add("Предыдущие", "prev")
    elif s == "gift":
        gift = next((g for g in gifts if g["id"] == x["gift"]), None)
        if gift:
            title = f"{gift['label']} · №{gift['id']}\nДоступно до {gift['expires']}."
            if "audio1" in gift:
                for i in ("1", "2"):
                    if gift.get("audio" + i):
                        add("▶ Слушать исполнение " + i, "file.audio" + i)
                    if gift.get("mp3" + i):
                        add("Скачать MP3 · " + i, "file.mp3" + i)
            if gift.get("song") and full_songs():
                add("Переделать песню", "revise_gift")
            if gift.get("image"):
                add("Открытка JPG", "file.image")
            key = x.get("listen")
            if key and gift.get(key):
                attachments.append(media("audio", gift[key]))
            add("Как переслать", "share")
        else:
            title = "Срок выдачи истёк. Проверьте сохранённые файлы."
    else:
        raise ValueError(s)
    if s != "menu":
        if x.get("back") and x["back"][-1] != "menu" and s not in ("checkout", "review"):
            add("Назад", "back")
        add("В меню", "menu")
    attachments.append({"type": "inline_keyboard", "payload": {"buttons": buttons}})
    return {
        "text": (notice + "\n\n" if notice else "") + title,
        "attachments": attachments,
    }


def valid_lyrics(text):
    return 3 <= len(text) <= 2600 and text.count("\n") < 100


def first_track(x):
    return {"text": "1 из 2 · Первое исполнение", "attachments": [media("audio", x["clip"])]}


def transition(
    d, *, text="", action="", gifts=(), samples=None, services=None, audio=""
):
    """Return next draft and ordered MAX messages. Services run only when explicitly wired."""
    samples, services = samples or {}, services or {}
    s, x = d.stage, d.data.copy()
    if "speech" in services:
        x["voice_enabled"] = True
    else:
        x.pop("voice_enabled", None)

    if "image" in services:
        x["cards_enabled"] = True
    else:
        x.pop("cards_enabled", None)
    text = text.strip()

    def show(state, note="", before=()):
        return state, [*before, screen(state, gifts, samples, note)]

    def stay(note=""):
        return show(d, note)

    def go(target, *, push=True, note="", before=(), **changes):
        if push and target != s:
            x["back"] = [*x.get("back", []), s][-12:]
        new = replace(d, stage=target, revision=d.revision + 1, data=x, **changes)
        return show(new, note, before)

    def menu():
        if s not in (
            "menu",
            "reset",
            "help",
            "share",
            "gifts",
            "gift",
            "card",
            "card_review",
        ) and not x.get("browse"):
            if s == "checkout" and full_songs():
                x.pop("resume", None)
            else:
                x["resume"] = "style" if s in ("sample", "examples") else s
            x["trail"] = (
                x.get("back", [])[:1]
                if s in ("sample", "examples")
                else x.get("back", [])
            )
        for key in ("back", "browse", "sample", "page", "gift", "listen", "cards"):
            x.pop(key, None)
        return go("menu", push=False)

    def resume():
        target = x.pop("resume", "story")
        x.pop("browse", None)
        if d.style or d.history:
            x.pop("preferred", None)
        x["back"] = x.pop("trail", [])
        if target == "transcript" and x.pop("auto_voice", False):
            field = x.pop("speech_target", "story")
            transcript = x.pop("transcript")
            return transition(replace(d, stage=field, data=x), text=transcript,
                              gifts=gifts, samples=samples, services=services)
        return go(target, push=False)

    def start():
        occasion, preferred = x.get("campaign"), x.get("preferred")
        card = x.get("card")
        x.clear()
        if "speech" in services:
            x["voice_enabled"] = True
        if card:
            x["card"] = card
        if occasion:
            x["occasion"] = occasion
        if preferred:
            x["preferred"] = preferred
        x["back"] = ["menu"]
        return go("story", push=False, history="", style="")

    def story_done(history, poem=False):
        for key in (
            "lyrics",
            "facts",
            "transcript",
            "proposal",
            "redo_source",
            "remade",
            "music_revision",
            "second_audio",
            "clip",
            "payment_url",
            "pronounce",
            "arrangement",
            "revision_arrangement",
            "song_title",
            "mood",
        ):
            x.pop(key, None)
        if poem:
            x["lyrics"] = history
        style = x.pop("preferred", d.style)
        x["back"] = ["poem" if poem else "story"] if not style else []
        return go(
            "review" if style else "mood", push=False, history=history, style=style
        )

    def choose_style(key):
        if x.pop("browse", False):
            x["preferred"] = key
            x["back"] = []
            return go("reset", push=False) if x.get("resume") and not (full_songs() and x["resume"] == "checkout") else start()
        x.pop("sample", None)
        x["back"] = [] if d.style else [*x.get("back", [])[:1], "style"]
        if d.style and key != d.style and x.get("lyrics"):
            x["pending"] = key
            x["back"] = ["review", "style"]
            return go("adapt", push=False)
        return go("review", push=False, style=key)

    if text in ("/menu", "/start") or action == "start":
        return menu()
    if action.startswith("launch."):
        if action[7:] not in OCCASIONS:
            return menu()
        if s == "menu" and not x.get("resume"):
            x["campaign"] = OCCASIONS[action[7:]]
            return start()
        return menu()
    if s == "menu" and not action and not x.get("resume") and (text or audio):
        return transition(start()[0], text=text, audio=audio, services=services, samples=samples, gifts=gifts)
    if audio and not text and not action and (s in VOICE_FIELDS or s == "transcript"):
        target = x.get("speech_target", "story") if s == "transcript" else s
        if "speech" not in services:
            return stay("Сейчас голосовой ввод недоступен. Напишите историю текстом.")
        waiting = begin_task(replace(d, data={**x, "speech_target": target}), "speech")
        services["speech"](waiting, audio)
        return waiting, []
    if audio and not text and not action:
        return stay("Голосовые можно отправлять там, где бот просит рассказать историю или пожелание. Здесь выберите кнопку ниже.")
    if s == "transcript" and text and not action:
        if len(text) > FIELDS[x.get("speech_target", "story")][2]:
            return stay("Сократите ответ и пришлите его ещё раз.")
        x["transcript"] = text
        return go(s)
    if action:
        rev, _, a = action.partition(":")
        if rev != str(d.revision):
            if a == "menu":
                return menu()
            if a != "revise_gift":
                return d, []
            return stay("Эта кнопка относится к предыдущему шагу. Продолжите здесь.")
        if s == "transcript" and a == "confirm_voice":
            target = x.pop("speech_target", "story")
            transcript = x.pop("transcript")
            return transition(replace(d, stage=target, data=x), text=transcript,
                              gifts=gifts, samples=samples, services=services)
        if s == "transcript" and a == "retry_voice":
            x.pop("transcript", None)
            return go(x.pop("speech_target", "story"), push=False)
        if s == "approved" and a == "sound_brief":
            return go("sound_brief")
        if s == "review" and a == "settings":
            x["settings"] = not x.get("settings")
            return go("review", push=False)
        if s == "review" and a == "song" and not x.get("lyrics"):
            if "song" not in services:
                return stay("Генерация временно недоступна. История сохранена.")
            waiting = begin_task(replace(d, data={**x, "auto_song": True, "settings": False}), "lyrics")
            services["song"](waiting)
            return show(waiting)
        if a == "menu":
            return menu()
        if a == "back" and x.get("back") and s != "checkout":
            trail = x["back"]
            target = trail[-1]
            x["back"] = trail[:-1]
            if target == "menu":
                return menu()
            return go(target, push=False)
        if s == "menu" and a == "card_resume" and x.get("card"):
            return go("card_review")
        if s == "checkout" and a == "another" and full_songs() and x.get("second_audio"):
            return start()
        if s == "menu" and a == "poem" and not x.get("resume"):
            return go("poem")
        if s in ("menu", "gifts") and a == "new":
            x.pop("preferred", None)
            return go("reset") if x.get("resume") and not (full_songs() and x["resume"] == "checkout") else start()
        if s == "reset" and a == "reset":
            return start()
        if a == "resume" and s in ("menu", "reset") and x.get("resume"):
            return resume()
        if a == "examples" and samples and s in ("menu", "style"):
            x["browse"] = s == "menu"
            return go(a)
        if s == "menu" and a == "cards":
            x["cards"] = True
            return go("gifts")
        if s == "checkout" and a == "song_feedback" and (
            x.get("redo_source") or full_songs() and x.get("second_audio")
        ):
            return go("song_feedback")
        routes = {
            "menu": ("gifts", "help", "card"),
            "checkout": ("gifts",),
            "gifts": ("card",),
            "help": ("share",),
            "gift": ("share",),
            "story": ("who", "poem", "occasion"),
            "style": ("more",),
            "review": ("style", "voice", "music", "sound_brief"),
            "card_review": ("card",),
        }
        if a in routes.get(s, ()):
            if a == "who":
                x.pop("who", None)
            if a == "occasion":
                x.pop("who", None)
            return go(a)
        if s in ("review", "rewrite") and a == "regenerate" and x.get("lyrics"):
            if not d.history or not d.style or "lyrics" not in services:
                return stay("Сейчас не могу переписать текст. Ваши слова сохранены.")
            waiting = begin_task(d, "lyrics")
            services["lyrics"](waiting)
            return show(waiting)
        if s == "rewrite" and a in ("name", "line", "suggest"):
            return go(a)
        if s == "review":
            if x.get("lyrics") and a in ("name", "line", "rewrite", "suggest"):
                return go(a)
            if not x.get("lyrics") and a == "story":
                return go(a)
            if a == "approve" and x.get("lyrics"):
                if full_songs() and services.get("preview"):
                    waiting = begin_task(d, "preview")
                    services["preview"](waiting)
                    return show(waiting)
                return go("approved")
        if (
            (s == "approved" or (s == "checkout" and not x.get("remade")))
            and a == "review"
            and not x.get("payment_url")
        ):
            x["back"] = []
            x.pop("music_revision", None)
            x.pop("second_audio", None)
            x.pop("clip", None)
            return go("review", push=False)
        if s == "proposal" and a in ("save", "discard"):
            proposal = x.pop("proposal")
            if a == "save":
                x["lyrics"] = proposal
            x["back"] = []
            proposed_style = x.pop("proposal_style", d.style)
            return go(
                "review", push=False, style=proposed_style if a == "save" else d.style
            )
        if s == "adapt" and a == "keep":
            x["back"] = []
            return go("review", push=False, style=x.pop("pending"))
        if s == "more" and a.startswith("genres."):
            page = a[7:]
            if page.isdigit() and int(page) * 9 < len(MORE):
                x["genre_page"] = int(page)
                return go("more", push=False)
        if a.startswith("pick."):
            key = a[5:]
            if s == "mood" and key in MOODS:
                x["mood"] = key
                x.pop("genre_page", None)
                return go("style")
            if s == "examples" and key in samples and key in STYLES | MORE:
                x["sample"] = key
                return go("sample")
            if (s == "style" and key in STYLES) or (s == "more" and key in MORE):
                return choose_style(key)
            if (s == "voice" and key in VOICE) or (s == "music" and key in MUSIC):
                x[s] = key
                x["back"] = x["back"][:-1]
                return go("review", push=False)
            if s == "occasion" and key in OCCASIONS:
                text = OCCASIONS[key]
        if s == "sample" and a == "choose" and x["sample"] in samples:
            return choose_style(x["sample"])
        if s == "gifts":
            visible_gifts = library(gifts, bool(x.get("cards")))
            page = x.get("page", 0)
            if (a == "next" and page + 5 < len(visible_gifts)) or (a == "prev" and page >= 5):
                x["page"] = page + (5 if a == "next" else -5)
                return go(s)
            for gift in visible_gifts:
                if a == "gift." + str(gift["id"]):
                    x.pop("listen", None)
                    x["gift"] = gift["id"]
                    return go("gift")
        if s == "gift" and a == "revise_gift" and full_songs():
            gift = next((g for g in gifts if g["id"] == x.get("gift")), None)
            if not gift or not gift.get("song"):
                return stay("Песня больше недоступна для переделки.")
            if x.get("resume") and x["resume"] != "checkout":
                return stay("Сначала завершите текущую песню. Черновик доступен через меню.")
            song = gift["song"].copy()
            history, style = song.pop("history"), song.pop("style")
            for key in ("lyrics", "voice", "music", "pronounce", "sound_brief", "arrangement", "mood",
                        "redo_source", "remade", "music_revision", "payment_url", "resume", "trail"):
                x.pop(key, None)
            x.update(song, clip=gift["audio1"], second_audio=gift["audio2"], song_title=gift["label"])
            x.pop("listen", None)
            return go("song_feedback", history=history, style=style)
        if s == "gift" and a.startswith("file."):
            key = a[5:]
            kind = {
                "audio1": "audio",
                "audio2": "audio",
                "mp31": "file",
                "mp32": "file",
                "image": "image",
            }.get(key)
            gift = next((g for g in gifts if g["id"] == x["gift"]), None)
            if gift and kind and gift.get(key):
                if kind == "audio":
                    x["listen"] = key
                    return go(s)
                return go(s, before=[{"attachments": [media(kind, gift[key])]}])
            return stay("Файл недоступен.")
        if (s, a) in {
            ("review", "lyrics"),
            ("adapt", "adapt"),
            ("approved", "preview"),
            ("card_review", "image"),
        }:
            if a == "lyrics" and x.get("lyrics"):
                return stay()
            if a not in services:
                name = WAIT.get(a, "новый текст")
                return stay(
                    f"Сейчас нельзя подготовить {name}. Черновик сохранён. Деньги не списаны."
                )
            if a == "image":
                services[a](d)
                x["back"] = []
                return go(
                    "menu", push=False, note="Готовим открытку. Она появится в чате."
                )
            waiting = begin_task(d, a)
            services[a](waiting)
            return show(waiting)
        if not text and not (a == "skip" and s in ("memory", "wish")):
            return stay("Продолжите с помощью кнопок ниже.")
    if s not in FIELDS:
        return stay("Выберите действие ниже.")
    _, minimum, maximum = FIELDS[s]
    if not action and not text:
        return stay("Пока нужен текст. Отправьте обычное сообщение.")
    if not action and not minimum <= len(text) <= maximum:
        return stay("Расскажите чуть подробнее." if len(text) < minimum else "Сократите ответ и пришлите его ещё раз.")
    if s == "sound_brief":
        x["sound_brief"] = text
        x.pop("arrangement", None)
        x.pop("revision_arrangement", None)
        return go("approved" if x.get("back", [])[-1:] == ["approved"] else "review", push=False)
    if s == "song_feedback":
        if "song" not in services:
            return stay("Генерация временно недоступна. Попробуйте позже.")
        x.update(song_feedback=text, feedback_previous_lyrics=x.get("lyrics"), auto_song=True)
        waiting = begin_task(replace(d, data=x), "lyrics")
        services["song"](waiting)
        return show(waiting)
    if s == "suggest":
        n, _, instruction = text.partition(" ")
        if (
            not n.isdecimal()
            or not 1 <= int(n) <= len(x["lyrics"].split("\n"))
            or not instruction.strip()
        ):
            return stay("Укажите номер строки и пожелание.")
        if "suggest" not in services:
            return stay("Подсказки пока недоступны. Можно заменить строку вручную.")
        x.update(line_number=int(n), instruction=instruction.strip())
        waiting = begin_task(replace(d, data=x), "suggest")
        services["suggest"](waiting)
        return show(waiting)
    if s == "story":
        if x.get("occasion") and text.startswith(x["occasion"] + "\n"):
            return story_done(text)
        return story_done((x["occasion"] + "\n" if x.get("occasion") else "") + text)
    if s in ("poem", "rewrite") and not valid_lyrics(text):
        return stay("Разделите текст максимум на 100 строк.")
    if s == "poem":
        return story_done(text, True)
    if s == "who":
        x["who"] = text
        return go("memory" if x.get("campaign") and x.get("occasion") else "occasion")
    if s == "occasion":
        x["occasion"] = text
        if not x.get("who"):
            x["back"] = x["back"][:-1]
            return go("story", push=False)
        return go("memory")
    if s == "memory":
        x["memory"] = text
        return go("wish")
    if s == "wish":
        x["wish"] = text
        return story_done(
            "\n".join(x[k] for k in ("who", "occasion", "memory", "wish") if x[k])
        )
    if s == "pronounce":
        x["pronounce"] = text
        x["back"] = x["back"][:-1]
        return go("review", push=False)
    if s == "card":
        x["card"] = text
        return go("card_review")
    if s == "name":
        import re

        old, _, new = text.partition("=")
        old, new = old.strip(), new.strip()
        if not old or not new or "=" in new or "\n" in text:
            return stay("Введите два имени через знак =.")
        text = re.sub(
            r"(?<!\w)" + re.escape(old) + r"(?!\w)", lambda _: new, x["lyrics"]
        )
        if text == x["lyrics"] or not valid_lyrics(text):
            return stay(
                "Не получилось заменить имя. Проверьте написание или измените строку."
            )
    if s == "line":
        number, _, value = text.partition(" ")
        lines = x["lyrics"].split("\n")
        if not (
            number.isdecimal()
            and 1 <= int(number) <= len(lines)
            and value.strip()
            and "\n" not in value
        ):
            return stay("Укажите номер существующей строки и новые слова через пробел.")
        lines[int(number) - 1] = value.strip()
        text = "\n".join(lines)
        if not valid_lyrics(text):
            return stay("Не удалось сохранить замену. Попробуйте сократить текст или заполнить пропуски.")
    x["proposal"] = text
    return go("proposal")


def begin_task(d, task):
    """The injected service only enqueues work. Never wait for a model inside a webhook."""
    return replace(
        d,
        stage="waiting",
        revision=d.revision + 1,
        data={**d.data, "music_step": False, "back": [] if task != "speech" else d.data.get("back", []), "task": task, "task_id": d.revision + 1},
    )


def restore_feedback(d):
    x = d.data.copy()
    previous = x.pop("feedback_previous_lyrics", None)
    if previous is not None:
        x["lyrics"] = previous
    x.pop("song_feedback", None)
    x.pop("revision_arrangement", None)
    x.pop("auto_song", None)
    if x.get("resume"):
        x["resume"] = "checkout"
        return replace(d, data=x)
    return replace(d, stage="checkout", data=x)


def finish_song_task(d, task_id, result, payment_url=None):
    """Apply a trusted worker result to this user's active or paused draft. None means failure."""
    x = d.data.copy()
    paused = x.get("resume") == "waiting"
    if not (paused or d.stage == "waiting") or x.get("task_id") != task_id:
        return d
    task = x.get("task")
    if task not in {"adapt", "lyrics", "preview", "suggest", "speech"}:
        return d
    x.pop("task_id")
    x.pop("task")
    target = "approved" if task == "preview" else "review"
    if task == "speech":
        target = "transcript" if result else x.pop("speech_target", "story")
        if result:
            x["transcript"] = result
    elif result:
        if task == "preview":
            if payment_url and not payment_url.startswith("https://"):
                raise ValueError("HTTPS required")
            target = "checkout"
            x["clip"] = result
            x["payment_url"] = payment_url
        elif valid_lyrics(result):
            if task == "lyrics":
                x["lyrics"] = result
            else:
                target = "proposal"
                x["proposal"] = result
                if task == "adapt":
                    x["proposal_style"] = x.pop("pending")
        else:
            raise ValueError("Invalid lyrics")
    if task == "preview":
        x.pop("style_retry", None)
    if task == "preview" and result:
        x.pop("song_feedback", None)
        x.pop("feedback_previous_lyrics", None)
        if arrangement := x.pop("revision_arrangement", None):
            x["arrangement"] = arrangement
    if paused:
        x["resume"] = target
        new = replace(d, data=x)
    else:
        new = replace(d, stage=target, revision=d.revision + 1, data=x)
    if not result and x.get("song_feedback"):
        return restore_feedback(new)
    return new
