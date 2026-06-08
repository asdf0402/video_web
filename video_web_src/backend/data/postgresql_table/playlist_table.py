from sqlmodel import Field, SQLModel


class Playlist(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: str = Field(foreign_key="user.id")
    name: str
    is_public: bool = False
