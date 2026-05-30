from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


class PlaylistVideo(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint("playlist_id", "video_id", name="uq_playlistvideo"),
    )
    playlist_id: int = Field(foreign_key="playlist.id", primary_key=True)
    video_id: int = Field(foreign_key="video.id", primary_key=True)
    sort_order: int = 0
