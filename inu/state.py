"""처리 상태를 state.json에 저장합니다. 워크플로가 실행 후 이 파일을 커밋합니다."""
import json
import os
import time

PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "state.json")


def load() -> dict:
    if os.path.exists(PATH):
        with open(PATH, encoding="utf-8") as f:
            st = json.load(f)
    else:
        st = {}
    st.setdefault("initialized", False)
    st.setdefault("seen", [])            # 이미 확인한 글 번호
    st.setdefault("posts", {})           # 글 번호 -> {status, title, cards, caption, ...}
    st.setdefault("tg_offset", 0)
    st.setdefault("token_refreshed_at", 0)
    st.setdefault("heartbeat_at", 0)
    return st


def save(st: dict) -> None:
    st["seen"] = st["seen"][-300:]
    with open(PATH, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=2)


def now() -> int:
    return int(time.time())
