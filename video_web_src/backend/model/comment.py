from pydantic import BaseModel, Field, field_validator


class CommentCreateForm(BaseModel):
    text: str = Field(max_length=1000)

    @field_validator("text")
    @classmethod
    def not_blank(cls, v: str) -> str:
        # 공백만 입력한 댓글은 막는다(목록에서 빈 줄로만 보이는 댓글 방지).
        v = v.strip()
        if not v:
            raise ValueError("빈 값일 수 없습니다.")
        return v
