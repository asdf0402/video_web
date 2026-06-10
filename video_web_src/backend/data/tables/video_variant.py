from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


class VideoVariant(SQLModel, table=True):
    """한 영상의 화질별(rendition) 변형 파일. Video 1 : VideoVariant 다 관계."""

    __table_args__ = (
        UniqueConstraint("video_id", "resolution", name="uq_videovariant_video_resolution"),
    )

    id: int | None = Field(default=None, primary_key=True)
    # index=True 미지정: (video_id, resolution) 복합 unique 인덱스의 선두 컬럼이 video_id라
    # WHERE video_id=? ORDER BY resolution 조회를 그대로 커버한다(중복 인덱스 회피).
    video_id: str = Field(foreign_key="video.id")
    resolution: int  # 세로 픽셀 (1080, 720, 480, 360)
    minio_key: str  # 변환된 mp4의 MinIO 키 (videos/{video_id}/{resolution}p.mp4)
