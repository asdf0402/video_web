from pydantic import BaseModel, EmailStr

class user_login(BaseModel):
    username: str
    password: str

class user_signin(BaseModel):
    username: str
    password: str
    name: str
    email: EmailStr
    

class UserOut(BaseModel):
    username: str
    email: EmailStr
    full_name: str | None = None


class UserInDB(BaseModel):
    username: str
    hashed_password: str
    email: EmailStr
    full_name: str | None = None