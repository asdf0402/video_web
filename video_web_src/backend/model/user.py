from pydantic import BaseModel, EmailStr, field_validator


class user_login(BaseModel):
    username: str
    password: str


class user_signin(BaseModel):
    username: str
    password: str
    name: str
    email: EmailStr

    @field_validator("password")
    @classmethod
    def password_within_bcrypt_limit(cls, v: str) -> str:
        # bcrypt는 72바이트 초과분을 조용히 잘라내므로 입력 단계에서 차단한다.
        if len(v.encode()) > 72:
            raise ValueError("비밀번호는 72바이트를 초과할 수 없습니다.")
        return v


class UserOut(BaseModel):
    username: str
    email: EmailStr
    full_name: str | None = None


class UserInDB(BaseModel):
    username: str
    hashed_password: str
    email: EmailStr
    full_name: str | None = None
