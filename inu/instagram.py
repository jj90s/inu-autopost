"""Instagram API (Instagram 로그인 방식)로 캐러셀을 게시합니다."""
import os
import subprocess
import time

import requests

from . import config


def _base():
    return f"https://graph.instagram.com/{config.IG_API_VERSION}"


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


def refresh_token() -> bool:
    """장기 토큰(60일)을 연장하고, GH_PAT가 있으면 GitHub Secret도 새 값으로 바꿉니다."""
    r = requests.get("https://graph.instagram.com/refresh_access_token",
                     params={"grant_type": "ig_refresh_token", "access_token": config.IG_ACCESS_TOKEN},
                     timeout=30)
    new = _check(r).get("access_token")
    if not new:
        return False
    if new != config.IG_ACCESS_TOKEN and config.GH_PAT and config.GITHUB_REPOSITORY:
        env = dict(os.environ, GH_TOKEN=config.GH_PAT)
        subprocess.run(["gh", "secret", "set", "IG_ACCESS_TOKEN", "--repo", config.GITHUB_REPOSITORY,
                        "--body", new], check=True, env=env, capture_output=True)
    config.IG_ACCESS_TOKEN = new
    return True
