"""Instagram API (페이스북 로그인 방식, graph.facebook.com)로 캐러셀을 게시합니다.

토큰은 페이스북 페이지 액세스 토큰(만료 없음)을 씁니다.
"""
import time

import requests

from . import config


def _base():
    return f"https://graph.facebook.com/{config.IG_API_VERSION}"


def _check(r):
    data = r.json()
    if r.status_code != 200 or "error" in data:
        raise RuntimeError(f"Instagram API 오류: {data.get('error', data)}")
    return data


def _wait_ready(container_id, tries=30):
    for _ in range(tries):
        d = _check(requests.get(f"{_base()}/{container_id}",
                                params={"fields": "status_code", "access_token": config.IG_ACCESS_TOKEN},
                                timeout=30))
        status = d.get("status_code")
        if status == "FINISHED":
            return
        if status in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"미디어 처리 실패: {status}")
        time.sleep(5)
    raise RuntimeError("미디어 처리 시간이 초과됐습니다")


def publish_carousel(image_urls: list[str], caption: str) -> str:
    """이미지 주소들로 캐러셀을 올리고 게시물 주소를 돌려줍니다."""
    tok = config.IG_ACCESS_TOKEN
    uid = config.IG_USER_ID
    children = []
    for url in image_urls[:10]:
        d = _check(requests.post(f"{_base()}/{uid}/media",
                                 data={"image_url": url, "is_carousel_item": "true", "access_token": tok},
                                 timeout=60))
        children.append(d["id"])
    for c in children:
        _wait_ready(c)
    d = _check(requests.post(f"{_base()}/{uid}/media",
                             data={"media_type": "CAROUSEL", "children": ",".join(children),
                                   "caption": caption, "access_token": tok}, timeout=60))
    carousel = d["id"]
    _wait_ready(carousel)
    d = _check(requests.post(f"{_base()}/{uid}/media_publish",
                             data={"creation_id": carousel, "access_token": tok}, timeout=60))
    media_id = d["id"]
    try:
        info = _check(requests.get(f"{_base()}/{media_id}",
                                   params={"fields": "permalink", "access_token": tok}, timeout=30))
        return info.get("permalink", "")
    except Exception:
        return ""


def check_token() -> bool:
    """토큰이 아직 유효한지 확인합니다 (계정 정보 조회)."""
    r = requests.get(f"{_base()}/{config.IG_USER_ID}",
                     params={"fields": "username", "access_token": config.IG_ACCESS_TOKEN}, timeout=30)
    _check(r)
    return True
