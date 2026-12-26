"""Offline, no database or paid API."""

import random

from max_gifts.dialog import Draft, finish_song_task, screen, transition

samples = {"pop": "sample"}
gifts = [
    {
        "id": i,
        "label": "Песня",
        "audio1": "a",
        "audio2": "b",
        "mp31": "a1",
        "mp32": "b1",
        "image": "img",
        "expires": "01.01",
    }
    for i in range(10)
]


def actions(d):
    body = screen(d, gifts, samples)
    assert len(body["text"]) <= 4000
    return [
        b["payload"].split(":", 1)[1]
        for row in body["attachments"][-1]["payload"]["buttons"]
        for b in row
        if b["type"] == "callback"
    ]


def step(d, value):
    if value.startswith("="):
        return transition(d, text=value[1:], samples=samples, gifts=gifts)[0]
    assert value in actions(d), (d, value)
    return transition(d, action=f"{d.revision}:{value}", samples=samples, gifts=gifts)[
        0
    ]


def run(d, *steps):
    for value in steps:
        d = step(d, value)
    return d


d = run(
    Draft(),
    "new",
    "who",
    "=Мама",
    "pick.anniversary",
    "skip",
    "=Счастья",
    "pick.warm",
    "more",
    "pick.jazz",
)
assert d.history == "Мама\nЮбилей\nСчастья"
assert (
    run(d, "settings", "voice", "pick.male", "music", "pick.guitar").data[
        "music"
    ]
    == "guitar"
)
assert actions(d) == ["song", "sound_brief", "story", "settings", "menu"]
assert run(d, "settings", "menu", "new", "resume").history == d.history
assert run(d, "settings", "menu", "new", "reset").history == ""
assert "сохранён" in transition(d, action=f"{d.revision}:lyrics")[1][0]["text"]
poem = run(
    Draft(), "examples", "pick.pop", "choose", "poem", "=Милая мама\nТы моё солнце"
)
assert poem.stage == "review" and poem.style == "pop"
p = run(
    poem, "rewrite", "line", "=2 Спасибо за тепло", "menu", "card", "=Поздравляю", "menu", "resume"
)
assert p.stage == "proposal" and p.data["card"] == "Поздравляю"
assert run(p, "discard").data["lyrics"] == poem.data["lyrics"]
p = run(p, "save", "settings", "style", "pick.ballad", "keep", "settings", "approve")
assert p.stage == "approved" and "тепло" in p.data["lyrics"]
assert run(p, "menu", "card_resume").stage == "card_review"
assert run(p, "menu", "=случайный текст", "resume").data["lyrics"] == p.data["lyrics"]
assert (
    run(Draft(), "gifts", "next", "gift.6", "share", "back", "back", "prev").stage
    == "gifts"
)
campaign = transition(Draft(), action="launch.wedding")[0]
assert "Свадьба" in run(campaign, "=Для друга").history
assert run(Draft(), "new", "=а" * 1).stage == "story"
assert run(Draft(), "new", "poem", "=" + "а" * 2601).stage == "poem"
assert run(poem, "rewrite", "line", "=0 нет").stage == "line"
assert (
    run(poem, "rewrite", "line", "=2 новая", "back", "back").data["lyrics"] == poem.data["lyrics"]
)
print("PASS: guided, reset, sample, own lyrics, card, approval, navigation, validation")
rng = random.Random(27)
for seed in (Draft(), poem, d, p, campaign):
    current = seed
    for _ in range(3000):
        options = actions(current) + ["=Тёплая история", "=1 новая строка"]
        current = step(current, rng.choice(options))
print("PASS: 15000 navigation steps")


jobs = []


def request(state, task):
    state, _ = transition(
        state, action=f"{state.revision}:{task}", services={task: jobs.append}
    )
    return state


waiting = request(d, "lyrics")
assert jobs[-1].stage == "waiting"
paused = run(waiting, "menu", "card", "=Маме")
done = finish_song_task(paused, waiting.revision, "Аня и Аняша\nСветлый день")
assert done.stage == "card_review"
edited = run(done, "menu", "resume", "rewrite", "name", "=Аня = Анна", "save", "approve")
assert edited.data["lyrics"].startswith("Анна и Аняша")
assert finish_song_task(edited, waiting.revision, "Поздний ответ") == edited
waiting = request(edited, "preview")
assert finish_song_task(waiting, waiting.revision, None).stage == "approved"
checkout = finish_song_task(
    waiting, waiting.revision, "sample", "https://example.invalid/order"
)
assert screen(checkout)["attachments"][1]["payload"]["buttons"][0][0]["type"] == "link"
assert run(checkout, "menu", "resume").stage == "checkout"
assert run(edited, "menu", "card_resume", "card", "=Привет").stage == "card_review"
print(
    "PASS: worker results, name replacement, confirmation, review, preview and checkout"
)
