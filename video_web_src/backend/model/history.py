from pydantic import BaseModel, Field


class WatchProgressForm(BaseModel):
    position_sec: int = Field(ge=0)
