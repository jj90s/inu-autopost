"""네이버 블로그: RSS로 새 글을 찾고, 글 본문(문단+사진 순서)과 사진을 가져옵니다."""
import io
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

import requests
from bs4 import BeautifulSoup
from PIL import Image, ImageOps

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
HEADERS = {"User-Agent": UA, "Referer": "https://blog.naver.com/"}
MIN_SIDE = 500          # 이보다 작은 이미지는 스티커/아이콘으로 보고 버립니다


@dataclass
class Post:
    log_no: str
    title: str
    url: str
    blocks: list = field(default_factory=list)   # [("text", str) | ("image", index)]
    photos: list = field(default_factory=list)   # PIL.Image 목록 (blocks의 index와 대응)


def rss_items(blog_id: str) -> list[dict]:
    """최신 글 목록 [{log_no, title, url}] (최신순)."""
    r = requests.get(f"https://rss.blog.naver.com/{blog_id}.xml", headers=HEADERS, timeout=20)
    r.raise_for_status()
    root = ET.fromstring(r.content)
    items = []
    for it in root.iter("item"):
        link = (it.findtext("link") or "").strip()
        m = re.search(r"/(\d{9,})", link) or re.search(r"logNo=(\d+)", link)
        if not m:
            continue
        items.append({"log_no": m.group(1), "title": (it.findtext("title") or "").strip(),
                      "url": f"https://blog.naver.com/{blog_id}/{m.group(1)}"})
    return items


def _img_src(tag) -> str:
    for k in ("data-lazy-src", "data-src", "src"):
        v = tag.get(k)
        if v and not v.startswith("data:"):
            return v
    return ""


def _skip_src(src: str) -> bool:
    s = src.lower()
    return (not s or "storep-phinf" in s or "sticker" in s or s.split("?")[0].endswith(".gif")
            or ("map" in s and "static" in s))


def parse_post_html(html: str) -> tuple[str, list]:
    """HTML에서 (제목, [("text", 문단) | ("img", 주소)]) 를 순서대로 뽑습니다."""
    soup = BeautifulSoup(html, "html.parser")
    title = ""
    t = soup.select_one(".se-title-text, .se_title, .pcol1, .htitle")
    if t:
        title = t.get_text(" ", strip=True)
    if not title:
        og = soup.find("meta", property="og:title")
        title = og["content"].strip() if og and og.get("content") else ""

    blocks = []
    main = soup.select_one(".se-main-container")
    if main:   # 스마트에디터 ONE
        for comp in main.select(".se-component"):
            cls = " ".join(comp.get("class", []))
            if "se-image" in cls or "se-imageStrip" in cls or "se-imageGroup" in cls:
                for img in comp.select("img"):
                    src = _img_src(img)
                    if not _skip_src(src):
                        blocks.append(("img", src))
            elif "se-sticker" in cls or "se-oglink" in cls or "se-map" in cls:
                continue
            else:
                for p in comp.select(".se-text-paragraph"):
                    txt = p.get_text(" ", strip=True)
                    if txt:
                        blocks.append(("text", txt))
    else:      # 구 에디터
        area = soup.select_one("#postViewArea, .post-view, #viewTypeSelector")
        if area:
            for el in area.descendants:
                if getattr(el, "name", None) == "img":
                    src = _img_src(el)
                    if not _skip_src(src):
                        blocks.append(("img", src))
                elif isinstance(el, str) and el.strip() and el.parent.name not in ("script", "style"):
                    blocks.append(("text", el.strip()))
    return title, blocks


def _big_variants(src: str) -> list[str]:
    base = src.split("?")[0]
    if "pstatic.net" in base:
        return [base + "?type=w2", base + "?type=w966", src]
    return [src]


def download_image(src: str) -> Image.Image | None:
    for url in _big_variants(src):
        try:
            r = requests.get(url, headers=HEADERS, timeout=30)
            if r.status_code != 200 or not r.headers.get("content-type", "").startswith("image"):
                continue
            im = ImageOps.exif_transpose(Image.open(io.BytesIO(r.content))).convert("RGB")
            return im
        except Exception:
            continue
    return None


def fetch_post(blog_id: str, log_no: str) -> Post:
    url = f"https://blog.naver.com/PostView.naver?blogId={blog_id}&logNo={log_no}"
    r = requests.get(url, headers=HEADERS, timeout=30)
    r.raise_for_status()
    title, raw = parse_post_html(r.text)
    post = Post(log_no=log_no, title=title, url=f"https://blog.naver.com/{blog_id}/{log_no}")
    for kind, val in raw:
        if kind == "text":
            post.blocks.append(("text", val))
            continue
        im = download_image(val)
        if im is None or min(im.size) < MIN_SIDE:
            continue
        post.photos.append(im)
        post.blocks.append(("image", len(post.photos) - 1))
    return post
