from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)

# rate limit 값은 여기서 한곳에 모아 관리한다(IP당 제한, slowapi get_remote_address 기준).
# 로그인/가입은 자격증명 무차별·CPU 소모형 남용을, refresh는 토큰 갱신 폭주를 막는다.
LOGIN_RATE_LIMIT = "10/minute"
SIGNIN_RATE_LIMIT = "5/minute"    # bcrypt 해싱 + 아바타 렌더링을 유발하므로 더 엄격하게.
REFRESH_RATE_LIMIT = "30/minute"
# 계정 변경류는 bcrypt 검증을 유발하고(현재 비밀번호 무차별 대입 표적), 탈퇴는 저장소
# 전반의 삭제 작업을 일으키므로 보수적으로 제한한다.
PASSWORD_CHANGE_RATE_LIMIT = "5/minute"
EMAIL_CHANGE_RATE_LIMIT = "5/minute"
ACCOUNT_DELETE_RATE_LIMIT = "3/minute"
# 업로드는 건당 백그라운드 트랜스코드(공유 스레드풀을 최대 FFMPEG_TIMEOUT_SEC 점유)를,
# 댓글은 Mongo 쓰기를, 카테고리 가중치 변경은 요청 내 동기 torch 재계산(CPU)을 유발하므로
# 남용/DoS를 막기 위해 제한한다.
UPLOAD_RATE_LIMIT = "10/minute"
COMMENT_RATE_LIMIT = "20/minute"
CATEGORY_WEIGHTS_RATE_LIMIT = "10/minute"
