"""텔레그램 채팅 ID 확인용.
1) 만든 봇에게 텔레그램에서 아무 메시지나 보냅니다.
2) 아래처럼 실행합니다.
   TELEGRAM_BOT_TOKEN=봇토큰 python tools/get_chat_id.py
"""
import os

import requests

token = os.environ["TELEGRAM_BOT_TOKEN"]
data = requests.get(f"https://api.telegram.org/bot{token}/getUpdates", timeout=30).json()
seen = set()
for u in data.get("result", []):
    chat = (u.get("message") or {}).get("chat")
    if chat and chat["id"] not in seen:
        seen.add(chat["id"])
        print("채팅 ID:", chat["id"], "/", chat.get("first_name", ""), chat.get("username", ""))
if not seen:
    print("메시지를 찾지 못했어요. 봇에게 먼저 메시지를 보낸 뒤 다시 실행해 주세요.")
