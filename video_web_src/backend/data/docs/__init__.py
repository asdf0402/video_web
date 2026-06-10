"""MongoDB 문서 스키마(Pydantic 모델).

PostgreSQL의 tables/(관계형 테이블)와 대칭으로, Mongo 컬렉션별 문서 형태를 한곳에
정의한다. 모델은 스키마/직렬화 정의만 담고, 실제 DB 접근(CRUD)은 data/의 도메인
모듈(comment/watch_history/video)이 담당한다.
"""

from .channel_post import ChannelPostDocument
from .comment import CommentDocument
from .user_feedback import UserFeedbackDocument
from .watch_history import WatchHistoryDocument

__all__ = [
    "ChannelPostDocument",
    "CommentDocument",
    "UserFeedbackDocument",
    "WatchHistoryDocument",
]
