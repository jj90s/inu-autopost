"""텔레그램 봇: 미리보기 전송, 승인 버튼 응답 읽기."""
import json

import requests

from . import config


def _api(method, **kw):
    r = requests.post(f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/{method}", timeout=60, **kw)
    data = r.json()
    if not data.get("ok"):
        raise RuntimeError(f"Telegram {method} 실패: {data}")
    return data["result"]


def send_text(text, buttons=None):
    payload = {"chat_id": config.TELEGRAM_CHAT_ID, "text": text[:4000], "disable_web_page_preview": True}
    if buttons:
        payload["reply_markup"] = json.dumps({"inline_keyboard": buttons})
    return _api("sendMessage", data=payload)


def send_album(paths):
    media, files = [], {}
    for i, p in enumerate(paths[:10]):
        key = f"f{i}"
        media.append({"type": "photo", "media": f"attach://{key}"})
        files[key] = open(p, "rb")
    try:
        return _api("sendMediaGroup", data={"chat_id": config.TELEGRAM_CHAT_ID, "media": json.dumps(media)},
                    files=files)
    finally:
        for f in files.values():
            f.close()


def send_preview(log_no, title, url, paths, caption):
    send_album(paths)
    text = (f"📝 새 블로그 글로 카드를 만들었어요\n{title}\n{url}\n\n"
            f"──── 캡션 미리보기 ────\n{caption}")
    buttons = [[{"text": "✅ 인스타에 게시", "callback_data": f"ok:{log_no}"},
                {"text": "⏭ 건너뛰기", "callback_data": f"no:{log_no}"}]]
    return send_text(text, buttons)["message_id"]


def edit_text(message_id, text):
    try:
        _api("editMessageText", data={"chat_id": config.TELEGRAM_CHAT_ID, "message_id": message_id,
                                      "text": text[:4000], "disable_web_page_preview": True})
    except Exception:
        send_text(text)


def poll_updates(offset):
    """버튼 응답과 메시지를 읽습니다. 반환: (새 offset, [(행동, 글번호, message_id)], [메시지 글])"""
    updates = _api("getUpdates", data={"offset": offset, "timeout": 0,
                                       "allowed_updates": json.dumps(["callback_query", "message"])})
    decisions, texts = [], []
    for u in updates:
        offset = max(offset, u["update_id"] + 1)
        msg = u.get("message")
        if msg and str(msg.get("chat", {}).get("id")) == str(config.TELEGRAM_CHAT_ID) and msg.get("text"):
            texts.append(msg["text"])
        cq = u.get("callback_query")
        if not cq:
            continue
        if str(cq.get("message", {}).get("chat", {}).get("id")) != str(config.TELEGRAM_CHAT_ID):
            continue   # 다른 사람이 누른 버튼은 무시
        try:
            _api("answerCallbackQuery", data={"callback_query_id": cq["id"], "text": "처리할게요"})
        except Exception:
            pass       # 오래된 버튼은 응답이 안 되지만 처리는 계속합니다
        action, _, log_no = (cq.get("data") or "").partition(":")
        if action in ("ok", "no") and log_no:
            decisions.append((action, log_no, cq["message"]["message_id"]))
    return offset, decisions, texts
