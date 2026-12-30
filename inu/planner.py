"""Claude API로 블로그 글과 사진을 보고 카드 구성(문구, 사진 배치)과 캡션을 정합니다."""
import base64
import io
import json
import re

import anthropic

from . import config

MAX_PHOTOS_TO_AI = 24

SYSTEM = f"""당신은 '{config.BRAND_NAME}'(서울/경기 에어컨·세탁기·건조기 분해 청소 업체)의 인스타그램 카드뉴스 편집자입니다.
블로그 글과 사진을 보고, 인스타 캐러셀 카드 구성과 캡션을 JSON으로만 답합니다.

[카드 규칙]
- 카드는 {config.MIN_CONTENT_CARDS}~{config.MAX_CONTENT_CARDS}장. (업체 소개 마지막 장은 자동으로 붙으니 만들지 마세요.)
- 1장은 표지: type "full". label에 '지역 · 가전 + 작업', head에 궁금증을 부르는 두 줄. 표지 head는 크게 들어가니 각 줄 9자 이내(공백 포함)로 짧게.
- 흐름 예: 표지 → 왜 청소가 필요한지 → 분해 후 오염 상태 → 전후 비교 1~3장 → 관리 팁(글에 있을 때만).
- type "full": 사진 한 장을 배경으로. photo = 사진 번호.
- type "split": 같은 부품의 세척 전(before)과 후(after) 사진을 나란히. 반드시 같은 부품·비슷한 각도인 사진끼리 짝지으세요. 확실한 짝이 없으면 split을 만들지 마세요.
- 글씨나 스티커가 크게 얹힌 사진, 사람 얼굴이 알아보이는 사진, 흐린 사진은 쓰지 마세요.
- 같은 사진을 두 번 쓰지 마세요.
- label: 16자 이내. head: 1~2줄, 각 줄 12자 이내(공백 포함). body: 0~2줄, 각 줄 18자 이내. split 카드는 body를 비우세요.
- 문장은 친근한 해요체. 글에 없는 사실(가격, 시간, 효과 수치, 약속)은 절대 지어내지 마세요.
- focus(선택): 사진에서 중요한 부분의 위치 [x, y] (0~1). 세로로 잘릴 때 그 부분이 남습니다.

[캡션 규칙]
- 3~6문장, 해요체, 이모지 2~4개. 지역과 가전 이름을 자연스럽게 넣기.
- 캡션 끝에 반드시 아래 두 줄을 그대로:
💬 카톡 상담은 프로필 링크에서
📞 전화 상담 {config.PHONE}
- hashtags: 최대 5개 ('#{config.BRAND_NAME}' 포함). 글에 나온 구체적인 지역(시·구·동 단위, 예: 남양주, 다산, 노원, 성동구) + 가전 + 청소 조합으로.
- '#가전청소' 같은 포괄적인 태그와 경기·수도권 같은 넓은 지역 태그는 쓰지 마세요. (서울·인천은 괜찮아요)

[출력 형식] JSON 하나만, 설명 없이:
{{"cards":[{{"type":"full","photo":0,"label":"","head":["",""],"body":[""],"focus":[0.5,0.5]}},
{{"type":"split","before":1,"after":5,"label":"","head":["",""],"focus_before":[0.5,0.5],"focus_after":[0.5,0.5]}}],
"caption":"","hashtags":["#..."]}}"""


def _thumb_b64(im, side=768):
    t = im.copy()
    t.thumbnail((side, side))
    buf = io.BytesIO()
    t.save(buf, "JPEG", quality=80)
    return base64.b64encode(buf.getvalue()).decode()


def build_messages(post) -> list:
    lines = [f"제목: {post.title}", "", "본문 (사진 위치는 [사진 n]):"]
    for kind, val in post.blocks:
        if kind == "text":
            lines.append(val)
        elif val < MAX_PHOTOS_TO_AI:
            lines.append(f"[사진 {val}]")
    content = [{"type": "text", "text": "\n".join(lines)}]
    for i, im in enumerate(post.photos[:MAX_PHOTOS_TO_AI]):
        content.append({"type": "text", "text": f"사진 {i}"})
        content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                    "data": _thumb_b64(im)}})
    return [{"role": "user", "content": content}]


def _extract_json(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("AI 응답에 JSON이 없습니다")
    return json.loads(m.group(0))


def validate(plan: dict, n_photos: int) -> dict:
    n = min(n_photos, MAX_PHOTOS_TO_AI)
    used, cards = set(), []
    for c in plan.get("cards", []):
        if c.get("type") == "split":
            b, a = c.get("before"), c.get("after")
            if not (isinstance(b, int) and isinstance(a, int) and 0 <= b < n and 0 <= a < n and a != b):
                continue
            if b in used or a in used:
                continue
            used |= {a, b}
        else:
            p = c.get("photo")
            if not (isinstance(p, int) and 0 <= p < n) or p in used:
                continue
            c["type"] = "full"
            used.add(p)
        if not c.get("head"):
            continue
        cards.append(c)
    if len(cards) < config.MIN_CONTENT_CARDS:
        raise ValueError(f"쓸 수 있는 카드가 {len(cards)}장뿐입니다")
    if cards[0]["type"] != "full":
        raise ValueError("표지 카드가 사진 한 장 카드가 아닙니다")
    plan["cards"] = cards[: config.MAX_CONTENT_CARDS]
    plan.setdefault("caption", "")
    plan.setdefault("hashtags", [])
    return plan


def make_plan(post) -> dict:
    if len(post.photos) < 2:
        raise ValueError("글에 쓸 만한 사진이 2장 미만입니다")
    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    last_err = None
    for _ in range(2):
        resp = client.messages.create(model=config.ANTHROPIC_MODEL, max_tokens=3000,
                                      system=SYSTEM, messages=build_messages(post))
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
        try:
            return validate(_extract_json(text), len(post.photos))
        except Exception as e:
            last_err = e
    raise ValueError(f"카드 구성 실패: {last_err}")


MAX_TAGS = 5
BANNED_TAG_WORDS = ["가전청소"]                         # 들어가면 빼는 태그
BROAD_REGIONS = ["경기", "수도권", "전국"]  # 이걸로 시작하는 태그는 빼기


def clean_tags(tags) -> list[str]:
    out = []
    brand = "#" + config.BRAND_NAME
    for t in tags or []:
        t = "#" + str(t).strip().lstrip("#").replace(" ", "")
        word = t[1:]
        if len(word) < 2 or t in out or t == brand:
            continue
        if any(b in word for b in BANNED_TAG_WORDS) or any(word.startswith(r) for r in BROAD_REGIONS):
            continue
        out.append(t)
    return out[: MAX_TAGS - 1] + [brand]


def full_caption(plan: dict) -> str:
    tags = " ".join(clean_tags(plan.get("hashtags", [])))
    return (plan.get("caption", "").strip() + "\n\n" + tags).strip()[:2200]
