from pydantic import BaseModel, Field, field_validator


class PlaylistCreateForm(BaseModel):
    name: str = Field(max_length=100)
    is_public: bool = False

    @field_validator("name")
    @classmethod
    def not_blank(cls, v: str) -> str:
        # 공백만으로 된 재생목록 이름은 막는다(목록에서 빈 카드로 보이는 것 방지).
        v = v.strip()
        if not v:
            raise ValueError("빈 값일 수 없습니다.")
        return v
