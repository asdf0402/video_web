from pydantic import BaseModel, Field, field_validator

ALLOWED_VISIBILITIES = {"public", "unlisted", "private"}


class VideoUpdateForm(BaseModel):
    """영상 메타데이터 부분 수정 — None인 필드는 건드리지 않는다(PATCH 시맨틱)."""
    title: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=5000)
    visibility: str | None = None

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip()
        if not v:
            raise ValueError("빈 값일 수 없습니다.")
        return v

    @field_validator("visibility")
    @classmethod
    def visibility_allowed(cls, v: str | None) -> str | None:
        if v is not None and v not in ALLOWED_VISIBILITIES:
            raise ValueError("허용되지 않는 공개 범위입니다.")
        return v
