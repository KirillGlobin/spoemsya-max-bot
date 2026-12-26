from dataclasses import dataclass


@dataclass(frozen=True)
class Event:
    key: str
    user_id: int
    text: str = ""
    action: str = ""
    callback_id: str = ""
    audio: str = ""


def parse_event(update):
    audio = ""
    kind = update.get("update_type")
    message = update.get("message") or {}
    recipient = message.get("recipient") or {}
    if kind == "bot_started":
        user = update.get("user") or {}
        identifier = update.get("timestamp")
        payload = update.get("payload")
        action = (
            "launch." + payload if isinstance(payload, str) and payload else "start"
        )
        text, callback_id = "", ""
    elif kind == "message_callback" and recipient.get("chat_type") == "dialog":
        callback = update.get("callback") or {}
        user = callback.get("user") or {}
        identifier = callback.get("callback_id")
        action, text, callback_id = callback.get("payload") or "", "", identifier
    elif kind == "message_created" and recipient.get("chat_type") == "dialog":
        body = message.get("body") or {}
        user = message.get("sender") or {}
        identifier = body.get("mid")
        for item in body.get("attachments") or []:
            if (
                isinstance(item, dict)
                and item.get("type") == "audio"
                and isinstance(item.get("payload"), dict)
            ):
                audio = item["payload"].get("url") or ""
                if not isinstance(audio, str) or len(audio) > 8192:
                    return None
                break
        action, text, callback_id = "", body.get("text") or "", ""
    else:
        return None
    user_id = user.get("user_id")
    if type(user_id) is not int or user_id <= 0 or user.get("is_bot") or not identifier:
        return None
    if not isinstance(text, str) or not isinstance(action, str):
        return None
    return Event(
        f"{kind}:{user_id}:{identifier}", user_id, text, action, callback_id, audio
    )
