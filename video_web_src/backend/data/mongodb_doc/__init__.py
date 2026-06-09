"""MongoDB 문서 스키마(Pydantic 모델).

PostgreSQL의 postgresql_table/(관계형 테이블)과 대칭으로, Mongo 컬렉션별 문서
형태를 한곳에 정의한다. 모델은 스키마/직렬화 정의만 담고, 실제 DB 접근(CRUD)은
mongodb_logic/이 담당한다.
"""

# 현재 읽기/쓰기 로직이 있는 컬렉션 문서만 정의한다. 아직 구현 전인 채널 게시판
# (channel_posts)·유저 피드백(user_feedback) 문서 설계는 docs/FUTURE_SCHEMA.md에 보존한다.
from .comment import CommentDocument
from .watch_history import WatchHistoryDocument

__all__ = [
    "CommentDocument",
    "WatchHistoryDocument",
]
