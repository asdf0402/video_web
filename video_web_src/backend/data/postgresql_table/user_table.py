from sqlmodel import Field, SQLModel


class User(SQLModel, table=True):
    id: str = Field(primary_key=True)
    password: str
    name: str
    email: str = Field(unique=True)
    avatar_url: str | None = Field(default=None)
