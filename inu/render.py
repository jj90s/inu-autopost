"""카드 이미지(1080x1350 JPEG)를 그립니다. 디자인은 샘플 캐러셀과 같습니다."""
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import config

W, H = 1080, 1350
NAVY = (12, 22, 38)
ACCENT = (79, 209, 197)
WHITE = (255, 255, 255)
SOFT = (225, 232, 240)
FONT_DIRS = ["/usr/share/fonts/opentype/noto/", "/usr/share/fonts/noto-cjk/",
             os.path.join(os.path.dirname(__file__), "fonts/")]


def font(weight: str, size: int) -> ImageFont.FreeTypeFont:
    for d in FONT_DIRS:
        p = os.path.join(d, f"NotoSansCJK-{weight}.ttc")
        if os.path.exists(p):
            return ImageFont.truetype(p, size, index=1)   # index 1 = KR
    raise FileNotFoundError("Noto Sans CJK 폰트가 없습니다 (fonts-noto-cjk 설치 필요)")


def cover(im, w, h, fx=0.5, fy=0.5):
    sw, sh = im.size
    s = max(w / sw, h / sh)
    im = im.resize((max(w, round(sw * s)), max(h, round(sh * s))), Image.LANCZOS)
    x = int((im.width - w) * fx)
    y = int((im.height - h) * fy)
    return im.crop((x, y, x + w, y + h))


def gradient(top, bottom, a0, a1):
    a = np.zeros((H, W), np.uint8)
    top, bottom = max(0, top), min(H, bottom)
    if bottom > top:
        a[top:bottom] = np.linspace(a0, a1, bottom - top).astype(np.uint8)[:, None]
    a[bottom:] = a1
    layer = Image.new("RGBA", (W, H), NAVY + (0,))
    layer.putalpha(Image.fromarray(a))
    return layer


def fit_size(d, lines, weight, size, max_w, min_size=40):
    """가장 긴 줄이 max_w 안에 들어가도록 글자 크기를 줄입니다."""
    while size > min_size and max((d.textlength(l, font=font(weight, size)) for l in lines), default=0) > max_w:
        size -= 2
    return size


def page_chip(d, n, total, dark=True):
    p = f"{n}/{total}"
    f = font("Medium", 28)
    pw = d.textlength(p, font=f)
    d.rounded_rectangle((W - 56 - pw - 36, 60, W - 56, 108), 24, fill=(0, 0, 0) if dark else (30, 42, 60))
    d.text((W - 56 - 18 - pw, 84), p, font=f, fill=WHITE, anchor="lm")


def brand_chip(d):
    f = font("Bold", 30)
    tw = d.textlength(config.BRAND_NAME, font=f)
    d.rounded_rectangle((SAFE_X, 64, SAFE_X + tw + 44, 120), 28, fill=(255, 255, 255))
    d.text((SAFE_X + 22, 92), config.BRAND_NAME, font=f, fill=NAVY, anchor="lm")


def _text_block(d, x, y, label, head, body, hs, bs, max_w, draw=True, ls=34):
    hs = fit_size(d, head, "Black", hs, max_w)
    bs = fit_size(d, body, "Medium", bs, max_w, 28) if body else bs
    if label:
        if draw:
            d.text((x, y), label, font=font("Bold", ls), fill=ACCENT)
        y += int(ls * 1.8)
    for line in head:
        if draw:
            d.text((x, y), line, font=font("Black", hs), fill=WHITE)
        y += int(hs * 1.32)
    if body:
        y += 14
        for line in body:
            if draw:
                d.text((x, y), line, font=font("Medium", bs), fill=SOFT)
            y += int(bs * 1.5)
    return y


SAFE_BOTTOM = 1130     # 정사각형으로 잘려도(아래 135px) 글이 남도록
SAFE_X = 72            # 3:4 그리드로 잘려도(좌우 34px) 여백이 남도록


def full_card(photo, n, total, label, head, body, focus=(0.5, 0.5)):
    cover_card = n == 1
    hs, bs, ls = (104, 42, 42) if cover_card else (76, 40, 36)
    bg = cover(photo, W, H, *focus).convert("RGBA")
    bg = Image.alpha_composite(bg, gradient(0, 260, 130, 0))
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    th = _text_block(probe, 0, 0, label, head, body, hs, bs, W - 2 * SAFE_X, draw=False, ls=ls)
    top = SAFE_BOTTOM - th
    bg = Image.alpha_composite(bg, gradient(top - 420, top + 60, 0, 225 if cover_card else 215))
    d = ImageDraw.Draw(bg)
    brand_chip(d)
    _text_block(d, SAFE_X, top, label, head, body, hs, bs, W - 2 * SAFE_X, ls=ls)
    return bg.convert("RGB")


def _chip(d, x, y, t, color, tc):
    f = font("Black", 28)
    tw = d.textlength(t, font=f)
    d.rounded_rectangle((x, y, x + tw + 36, y + 52), 26, fill=color)
    d.text((x + 18, y + 26), t, font=f, fill=tc, anchor="lm")


def split_card(before, after, n, total, label, head, body,
               focus_before=(0.5, 0.5), focus_after=(0.5, 0.5)):
    bg = Image.new("RGB", (W, H), NAVY)
    d = ImageDraw.Draw(bg)
    brand_chip(d)
    y = _text_block(d, SAFE_X, 170, label, head, body, 62, 34, W - 2 * SAFE_X)
    top = y + 30
    gap, m = 16, 40
    pw = (W - 2 * m - gap) // 2
    ph = H - top - 60
    for k, (im, f, t) in enumerate(((before, focus_before, "BEFORE"), (after, focus_after, "AFTER"))):
        crop = cover(im, pw, ph, *f)
        mask = Image.new("L", (pw, ph), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, pw - 1, ph - 1), 28, fill=255)
        x = m + k * (pw + gap)
        bg.paste(crop, (x, top), mask)
        _chip(d, x + 20, top + 20, t, (40, 48, 60) if k == 0 else ACCENT, WHITE if k == 0 else NAVY)
    return bg


def brand_card(n, total):
    bg = Image.new("RGB", (W, H), NAVY)
    d = ImageDraw.Draw(bg)
    C = W // 2
    d.text((C, 400), config.BRAND_NAME, font=font("Black", 112), fill=WHITE, anchor="mm")
    d.line((C - 40, 500, C + 40, 500), fill=ACCENT, width=6)
    d.text((C, 618), "우리집 에어컨, 세탁기, 건조기", font=font("Regular", 42), fill=(200, 210, 222), anchor="mm")
    d.text((C, 698), "사진 보내고 견적 받아 보세요!", font=font("Bold", 56), fill=WHITE, anchor="mm")
    t = "프로필 링크에서 견적 문의"
    f = font("Bold", 38)
    bw = d.textlength(t, font=f) + 128
    d.rounded_rectangle((C - bw / 2, 860, C + bw / 2, 968), 20, fill=ACCENT)
    d.text((C, 914), t, font=f, fill=NAVY, anchor="mm")
    d.text((C, 1018), "카카오톡 오픈채팅으로 바로 연결돼요", font=font("Medium", 30), fill=(150, 164, 182), anchor="mm")
    d.rectangle((0, 1236, W, H), fill=(26, 40, 62))
    d.line((0, 1236, W, 1236), fill=ACCENT, width=3)
    a, b = "전화 상담  ", config.PHONE
    fa, fb = font("Medium", 40), font("Black", 50)
    wa, wb = d.textlength(a, font=fa), d.textlength(b, font=fb)
    x0 = C - (wa + wb) / 2
    d.text((x0, 1294), a, font=fa, fill=WHITE, anchor="lm")
    d.text((x0 + wa, 1294), b, font=fb, fill=ACCENT, anchor="lm")
    return bg


def _focus(card, key="focus"):
    f = card.get(key) or [0.5, 0.5]
    try:
        return (min(1, max(0, float(f[0]))), min(1, max(0, float(f[1]))))
    except Exception:
        return (0.5, 0.5)


def render_cards(plan: dict, photos: list, out_dir: str) -> list[str]:
    """plan['cards'] 를 그려서 out_dir/card_01.jpg ... 로 저장하고 경로 목록을 돌려줍니다."""
    os.makedirs(out_dir, exist_ok=True)
    cards = plan["cards"][: config.MAX_CONTENT_CARDS]
    total = len(cards) + 1
    images = []
    for i, c in enumerate(cards, 1):
        head = [l for l in c.get("head", []) if l][:2]
        body = [l for l in (c.get("body") or []) if l][:2]
        label = c.get("label", "")
        if c.get("type") == "split":
            images.append(split_card(photos[c["before"]], photos[c["after"]], i, total, label, head, body,
                                     _focus(c, "focus_before"), _focus(c, "focus_after")))
        else:
            images.append(full_card(photos[c["photo"]], i, total, label, head, body, _focus(c)))
    images.append(brand_card(total, total))
    paths = []
    for i, im in enumerate(images, 1):
        p = os.path.join(out_dir, f"card_{i:02d}.jpg")
        im.save(p, quality=90, subsampling=0)
        paths.append(p)
    return paths
