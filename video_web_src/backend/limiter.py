from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)

# rate limit 값은 여기서 한곳에 모아 관리한다(IP당 제한, slowapi get_remote_address 기준).
# 로그인/가입은 자격증명 무차별·CPU 소모형 남용을, refresh는 토큰 갱신 폭주를 막는다.
LOGIN_RATE_LIMIT = "10/minute"
SIGNIN_RATE_LIMIT = "5/minute"    # bcrypt 해싱 + 아바타 렌더링을 유발하므로 더 엄격하게.
REFRESH_RATE_LIMIT = "30/minute"
