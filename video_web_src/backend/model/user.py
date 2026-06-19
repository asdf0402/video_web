from pydantic import BaseModel, EmailStr, field_validator


def _check_bcrypt_limit(v: str) -> str:
    # bcrypt는 72바이트 초과분을 조용히 잘라내므로 입력 단계에서 차단한다.
    if len(v.encode()) > 72:
        raise ValueError("비밀번호는 72바이트를 초과할 수 없습니다.")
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
    def password_within_bcrypt_limit(cls, v: str) -> str:
        return _check_bcrypt_limit(v)

    @field_validator("username", "name")
    @classmethod
    def not_blank(cls, v: str) -> str:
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
        if not v.strip():
            raise ValueError("빈 값일 수 없습니다.")
        return _check_bcrypt_limit(v)


class EmailChangeForm(BaseModel):
    new_email: EmailStr
    password: str


class AccountDeleteForm(BaseModel):
    password: str
