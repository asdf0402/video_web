import re

from pydantic import BaseModel, EmailStr, field_validator

# 아이디는 PK(User.id)·JWT sub·MinIO 아바타 키(avatars/{id})로 그대로 쓰이므로,
# 과도한 길이(토큰/인덱스 비대화)와 키 조작 문자(슬래시·공백·제어문자)를 막기 위해
# 길이/문자셋을 엄격히 제한한다.
_USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,32}$")

# bcrypt는 72바이트 초과분을 조용히 잘라내므로 상한을 둔다. 최소 길이는 빈/사소한
# 비밀번호(자격증명 추측·크리덴셜 스터핑에 취약)를 입력 단계에서 차단하기 위한 것.
PASSWORD_MAX_BYTES = 72
PASSWORD_MIN_LENGTH = 8


def _check_password(v: str) -> str:
    if len(v.encode()) > PASSWORD_MAX_BYTES:
        raise ValueError("비밀번호는 72바이트를 초과할 수 없습니다.")
    if len(v.strip()) < PASSWORD_MIN_LENGTH:
        raise ValueError(f"비밀번호는 최소 {PASSWORD_MIN_LENGTH}자 이상이어야 합니다.")
    return v


class UserLogin(BaseModel):
    username: str
    password: str


class UserSignup(BaseModel):
    username: str
    password: str
    name: str
    email: EmailStr

    @field_validator("password")
    @classmethod
    def password_valid(cls, v: str) -> str:
        return _check_password(v)

    @field_validator("username")
    @classmethod
    def username_valid(cls, v: str) -> str:
        v = v.strip()
        if not _USERNAME_RE.match(v):
            raise ValueError("아이디는 3~32자의 영문/숫자/._- 만 사용할 수 있습니다.")
        return v

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, v: str) -> str:
        # 공백만 입력하면 아바타 이니셜 생성 등에서 빈 문자열 오류가 난다. 입력 단계에서 차단.
        v = v.strip()
        if not v:
            raise ValueError("빈 값일 수 없습니다.")
        return v


class PasswordChangeForm(BaseModel):
    current_password: str
    new_password: str

    @field_validator("new_password")
    @classmethod
    def new_password_valid(cls, v: str) -> str:
        return _check_password(v)


class EmailChangeForm(BaseModel):
    new_email: EmailStr
    password: str


class AccountDeleteForm(BaseModel):
    password: str
