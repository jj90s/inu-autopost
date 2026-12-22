"""설정값. 비밀값은 모두 환경변수(GitHub Secrets)에서 읽습니다."""
import os

# 업체 정보 (마지막 장과 캡션에 들어갑니다)
BRAND_NAME = "이누홈케어"
PHONE = "010-5042-8680"
BLOG_ID = os.environ.get("BLOG_ID", "inuhomecare")

# 카드 구성
MAX_CONTENT_CARDS = 7          # 마지막 업체 카드를 빼고 최대 7장 (총 8장)
MIN_CONTENT_CARDS = 3

# 게시 일정 (한국 시간). 요일: 0=월 1=화 2=수 3=목 4=금 5=토 6=일
POST_WEEKDAYS = [int(x) for x in os.environ.get("POST_WEEKDAYS", "0,2,4").split(",") if x.strip()]
PREVIEW_HOUR = int(os.environ.get("PREVIEW_HOUR", "9"))     # 이 시각 이후에 미리보기를 보냅니다
MAX_PREVIEWS_PER_DAY = 3                                    # 건너뛰기/실패가 반복될 때 하루 최대 횟수

# 외부 서비스 키 (GitHub Secrets)
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5")
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")
IG_USER_ID = os.environ.get("IG_USER_ID", "")
IG_ACCESS_TOKEN = os.environ.get("IG_ACCESS_TOKEN", "")
IG_API_VERSION = os.environ.get("IG_API_VERSION", "v23.0")
GH_PAT = os.environ.get("GH_PAT", "")              # 인스타 토큰 자동 연장용 (선택)

# 게시용 이미지 공개 주소: 이 저장소의 raw 주소
GITHUB_REPOSITORY = os.environ.get("GITHUB_REPOSITORY", "")   # 예: user/inu-autopost
GITHUB_BRANCH = os.environ.get("GITHUB_REF_NAME", "main")


def raw_url(path: str) -> str:
    return f"https://raw.githubusercontent.com/{GITHUB_REPOSITORY}/{GITHUB_BRANCH}/{path}"
