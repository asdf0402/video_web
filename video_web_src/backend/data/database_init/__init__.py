"""저장소별 클라이언트/엔진 초기화 모듈(postgresql/mongodb/minio) 모음.

자주 쓰는 이름은 여기서 re-export 해 호출부가
`from ..data.database_init import SessionDep`처럼 짧게 가져올 수 있게 한다.
"""

from .minio import BUCKET_NAME, ensure_bucket, get_minio_client
from .mongodb import create_indexes, get_database
from .postgresql import SessionDep, create_db_and_tables, get_session, postgresql_engine

__all__ = [
    "BUCKET_NAME",
    "SessionDep",
    "create_db_and_tables",
    "create_indexes",
    "ensure_bucket",
    "get_database",
    "get_minio_client",
    "get_session",
    "postgresql_engine",
]
