"""MongoDB 문서 스토리지 접근 로직.

도메인별 모듈로 나뉘어 있으며, 기존 호출부
(`from ..data import mongodb_logic as mongodb` → `mongodb.xxx()`) 호환을 위해
여기서 전부 re-export 한다.
"""

from .video import delete_video_documents
from .watch_history import get_position, get_recent_history, upsert_watch_history

__all__ = [
    "delete_video_documents",
    "get_position",
    "get_recent_history",
    "upsert_watch_history",
]
