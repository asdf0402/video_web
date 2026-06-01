from sqlmodel import Field, SQLModel


class VideoVariant(SQLModel, table=True):
    """한 영상의 화질별(rendition) 변형 파일. Video 1 : VideoVariant 다 관계."""

    id: int | None = Field(default=None, primary_key=True)
    video_id: str = Field(foreign_key="video.id", index=True)
    resolution: int  # 세로 픽셀 (1080, 720, 480, 360)
    minio_key: str  # 변환된 mp4의 MinIO 키 (videos/{video_id}/{resolution}p.mp4)
