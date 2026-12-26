"""Chat entry points for the mini-app."""
import os
from urllib.parse import urlencode


def navigation_only():
    return os.getenv("APP_ENV") == "dev" and os.getenv("MINIAPP_ENABLED") == "1"


def navigation_message(move=False, *, welcome=False):
    base = os.getenv("MAX_MINIAPP_BOT_URL", "https://max.ru/example_bot")
    buttons = [
        [{"type": "link", "text": label, "url": base + "?" + urlencode({"startapp": section})}]
        for label, section in (("✨ Открыть", "create"), ("🎁 Мои подарки", "gifts"))
    ]
    bonus = "🎁 Первый комплект бесплатно. Вы получите два исполнения песни и открытку.\n\n" if welcome else ""
    text = (
        "🎶 «Споёмся» — здесь из вашей истории делают песню и открытку для близкого человека. "
        "Вспомните, как вы познакомились, или расскажите любимую семейную шутку. "
        "Получится подарок, в котором человек сразу узнает себя.\n\n"
        + bonus
        + "Нажмите «Открыть» под сообщением. Выберите подарок и напишите или надиктуйте свою историю. "
        "Готовые подарки придут в этот чат."
    )
    return {"text": text, "attachments": [{"type": "inline_keyboard", "payload": {"buttons": buttons}}],
            "_move_screen": move}
