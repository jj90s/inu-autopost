"""15분마다 한 번 실행됩니다. 하는 일:
1) 텔레그램 확인: '게시/건너뛰기' 버튼, 사용자가 보낸 글 번호·명령
2) 블로그 새 글을 찾아 '새 글 대기열'에 넣기
3) 게시하는 요일이면 다음 글로 카드를 만들어 미리보기 전송
   - 새 글 대기열(최신 글부터) → 없으면 직접 넣은 글 번호 대기열(넣은 순서대로)
4) 인스타 연결 상태 점검(주 1회)
"""
import os
import re
import traceback
from datetime import datetime, timedelta, timezone

from . import config, instagram, naver, planner, render, state, telegram

ROOT = os.path.dirname(os.path.dirname(__file__))
WEEK = 7 * 24 * 3600
KST = timezone(timedelta(hours=9))
DAY_NAMES = "월화수목금토일"


def kst_now():
    return datetime.now(KST)


def now_ts():
    return int(kst_now().timestamp())


def kst_date(ts=None):
    return (datetime.fromtimestamp(ts, KST) if ts else kst_now()).strftime("%Y-%m-%d")


def notify(text, buttons=None):
    try:
        telegram.send_text(text, buttons)
    except Exception:
        print("텔레그램 알림 실패:", text)


def schedule_text():
    days = "·".join(DAY_NAMES[d] for d in sorted(config.POST_WEEKDAYS))
    return f"매주 {days}요일 {config.PREVIEW_HOUR}시"


def slot_open_today(st):
    now = kst_now()
    today = kst_date()
    if now.weekday() not in config.POST_WEEKDAYS or now.hour < config.PREVIEW_HOUR:
        return False
    return not any(p.get("published_at") and kst_date(p["published_at"]) == today for p in st["posts"].values())


def next_post_day_text(st=None):
    if st is not None and slot_open_today(st):
        return "오늘 (곧 카드를 보내드려요)"
    now = kst_now()
    for i in range(0, 8):
        d = now + timedelta(days=i)
        if d.weekday() in config.POST_WEEKDAYS and (i > 0 or now.hour < config.PREVIEW_HOUR):
            return f"{d.month}/{d.day}({DAY_NAMES[d.weekday()]})"
    return "다음 게시일"


# ---------------------------------------------------------------- 텔레그램 처리

def queue_status(st):
    return f"새 글 {len(st['blog_queue'])}개 · 직접 넣은 글 {len(st['manual_queue'])}개 대기 중"


def handle_text(st, text):
    t = text.strip()
    if t in ("/now", "지금", "지금 만들어줘"):
        st["force_now"] = True
        notify("👌 바로 카드를 만들어 볼게요.")
        return
    if t in ("/queue", "대기열", "/start", "/help", "도움말"):
        lines = [f"📋 {queue_status(st)}", f"🗓 게시 일정: {schedule_text()}"]
        if st["blog_queue"]:
            lines.append("새 글: " + ", ".join(st["blog_queue"][:10]))
        if st["manual_queue"]:
            lines.append("직접 넣은 글: " + ", ".join(st["manual_queue"][:10]))
        lines.append("\n글 번호나 블로그 주소를 보내면 대기열에 넣어요.\n'지금'이라고 보내면 바로 만들어요.")
        notify("\n".join(lines))
        return
    nums = re.findall(r"logNo=(\d{9,})", t) + re.findall(r"/(\d{9,})", t) + re.findall(r"(?<![\d=/])(\d{9,})(?!\d)", t)
    added, dup = [], []
    for n in dict.fromkeys(nums):
        status = st["posts"].get(n, {}).get("status")
        if n in st["manual_queue"] or n in st["blog_queue"] or status in ("pending", "published"):
            dup.append(n)
            continue
        st["manual_queue"].append(n)
        added.append(n)
    if added or dup:
        msg = []
        if added:
            msg.append(f"✅ 대기열에 넣었어요: {', '.join(added)}")
        if dup:
            msg.append(f"ℹ️ 이미 대기 중이거나 게시한 글이에요: {', '.join(dup)}")
        msg.append(f"📋 {queue_status(st)}\n다음 게시: {next_post_day_text(st)}")
        notify("\n".join(msg))
    else:
        notify("글 번호(예: 224511399197)나 블로그 주소를 보내 주세요.\n'대기열'이라고 보내면 현황을 알려드려요.")


def publish(st, log_no, msg_id):
    post = st["posts"][log_no]
    try:
        urls = [config.raw_url(f"cards/{log_no}/card_{i:02d}.jpg") for i in range(1, post["n_cards"] + 1)]
        link = instagram.publish_carousel(urls, post["caption"])
        post.update(status="published", permalink=link, published_at=now_ts())
        telegram.edit_text(msg_id, f"✅ 인스타에 게시했어요\n{post.get('title', '')}\n{link}")
        notify(f"✅ 인스타에 게시했어요\n{post.get('title', '')}\n{link}")   # 수정된 메시지는 알림이 안 가서 새 메시지로도 알림
    except Exception as e:
        post["status"] = "failed_publish"
        notify(f"⚠️ 게시에 실패했어요: {e}\n잠시 뒤 다시 눌러 주세요.",
               [[{"text": "🔁 다시 게시", "callback_data": f"ok:{log_no}"},
                 {"text": "⏭ 건너뛰기", "callback_data": f"no:{log_no}"}]])


def handle_telegram(st):
    offset, decisions, texts = telegram.poll_updates(st["tg_offset"])
    st["tg_offset"] = offset
    for t in texts:
        handle_text(st, t)
    for action, log_no, msg_id in decisions:
        post = st["posts"].get(log_no)
        if not post or post.get("status") not in ("pending", "failed_publish"):
            continue
        if action == "no":
            post.update(status="skipped", decided_at=now_ts())
            telegram.edit_text(msg_id, f"⏭ 건너뛰었어요\n{post.get('title', '')}")
        else:
            publish(st, log_no, msg_id)


# ---------------------------------------------------------------- 블로그와 카드

def collect_new_posts(st):
    items = naver.rss_items(config.BLOG_ID)
    if not st["initialized"]:
        st["seen"] = [it["log_no"] for it in items]
        st["initialized"] = True
        notify(f"🔗 자동화를 연결했어요.\n🗓 게시 일정: {schedule_text()}\n"
               "새 블로그 글이 올라오면 다음 게시일에 카드를 만들어 보내드려요.\n"
               "예전 글을 올리고 싶으면 글 번호나 주소를 이 채팅으로 보내 주세요.")
        return
    new = [it for it in items if it["log_no"] not in st["seen"]]
    for it in new:
        st["seen"].append(it["log_no"])
        if it["log_no"] in st["manual_queue"]:
            st["manual_queue"].remove(it["log_no"])
        st["blog_queue"].append(it["log_no"])
    if new:
        st["blog_queue"].sort(key=int, reverse=True)          # 최신 글부터
        titles = "\n".join(f"· {it['title']}" for it in new[:5])
        notify(f"📝 새 블로그 글을 대기열에 넣었어요\n{titles}\n다음 게시: {next_post_day_text(st)}")


def make_preview(st, log_no):
    post = naver.fetch_post(config.BLOG_ID, log_no)
    plan = planner.make_plan(post)
    paths = render.render_cards(plan, post.photos, os.path.join(ROOT, "cards", log_no))
    caption = planner.full_caption(plan)
    msg_id = telegram.send_preview(log_no, post.title, post.url, paths, caption)
    st["posts"][log_no] = {"status": "pending", "title": post.title, "url": post.url,
                           "n_cards": len(paths), "caption": caption, "message_id": msg_id,
                           "created_at": now_ts()}


def try_make(st, log_no, title=""):
    st["preview_log"].append(now_ts())
    try:
        make_preview(st, log_no)
        return True
    except Exception as e:
        traceback.print_exc()
        st["posts"][log_no] = {"status": "failed", "title": title, "error": str(e)[:300]}
        notify(f"⚠️ 카드 만들기에 실패해서 다음 글로 넘어갈게요\n"
               f"https://blog.naver.com/{config.BLOG_ID}/{log_no}\n사유: {e}")
        return False


def next_candidate(st):
    for q in ("blog_queue", "manual_queue"):
        while st[q]:
            n = st[q].pop(0)
            if st["posts"].get(n, {}).get("status") not in ("pending", "published"):
                return n
    return None


def run_schedule(st):
    now = kst_now()
    today = kst_date()
    pending = [n for n, p in st["posts"].items() if p.get("status") in ("pending", "failed_publish")]
    published_today = any(kst_date(p["published_at"]) == today for p in st["posts"].values()
                          if p.get("published_at"))
    previews_today = sum(1 for ts in st["preview_log"] if kst_date(ts) == today)
    is_slot = now.weekday() in config.POST_WEEKDAYS and now.hour >= config.PREVIEW_HOUR
    force = st.pop("force_now", False)

    if pending:
        # 승인 안 한 미리보기가 있으면 새로 만들지 않고, 게시일에 한 번 알려 줍니다
        if is_slot and st.get("reminded_on") != today:
            st["reminded_on"] = today
            p = st["posts"][pending[0]]
            notify(f"⏰ 아직 고르지 않은 미리보기가 있어요\n{p.get('title', '')}\n위 메시지에서 게시 또는 건너뛰기를 눌러 주세요.")
        return
    if not force and (not is_slot or published_today or previews_today >= config.MAX_PREVIEWS_PER_DAY):
        return

    while True:
        n = next_candidate(st)
        if n is None:
            if force or st.get("empty_notice_on") != today:
                st["empty_notice_on"] = today
                notify("📭 이번 게시일에 올릴 글이 없어요.\n올리고 싶은 블로그 글 번호나 주소를 보내 주시면 바로 카드로 만들게요.\n(보낸 뒤 '지금'이라고 보내면 바로 만들어요)")
            return
        if try_make(st, n):
            return
        if sum(1 for ts in st["preview_log"] if kst_date(ts) == today) >= config.MAX_PREVIEWS_PER_DAY + 2:
            return


# ---------------------------------------------------------------- 실행

def main():
    st = state.load()
    for k, v in (("blog_queue", []), ("manual_queue", []), ("preview_log", [])):
        st.setdefault(k, v)
    st["preview_log"] = [ts for ts in st["preview_log"] if now_ts() - ts < WEEK]

    steps = [handle_telegram, collect_new_posts]
    test_no = os.environ.get("TEST_LOG_NO", "").strip()
    if test_no:
        steps.append(lambda s: try_make(s, test_no, "(시험 실행)"))
    else:
        steps.append(run_schedule)
    for step in steps:
        try:
            step(st)
        except Exception as e:
            traceback.print_exc()
            notify(f"⚠️ 실행 중 오류가 났어요 ({getattr(step, '__name__', '')}): {e}")

    if config.IG_ACCESS_TOKEN and state.now() - st["token_refreshed_at"] > WEEK:
        try:
            instagram.check_token()          # 주 1회 토큰 상태 점검
            st["token_refreshed_at"] = state.now()
        except Exception as e:
            notify(f"⚠️ 인스타 연결에 문제가 있어요. 토큰을 새로 발급해야 할 수 있어요.\n{e}")
            st["token_refreshed_at"] = state.now() - WEEK + 24 * 3600

    if state.now() - st["heartbeat_at"] > WEEK:
        st["heartbeat_at"] = state.now()
    state.save(st)


if __name__ == "__main__":
    main()
