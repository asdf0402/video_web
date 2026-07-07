"""데이터 계층 도메인 예외.

data/ 계층은 HTTP를 알지 않는다(HTTPException 금지). 대신 여기 정의한 도메인
예외를 던지고, HTTP 상태코드로의 매핑은 services/ 또는 main.py의 예외 핸들러가
담당한다. 이렇게 해야 같은 로직을 배치 작업·CLI·큐 워커에서 FastAPI 없이 재사용할
수 있다.
"""


class UserAlreadyExists(Exception):
    def __init__(self, field: str):
        self.field = field
        super().__init__(f"User with this {field} already exists")


class ChannelAlreadyExists(Exception):
    """한 사용자당 채널은 하나 — 이미 채널이 있는데 또 만들려 할 때 발생."""


class ObjectTooLarge(Exception):
    """업로드 스트림이 허용 상한(max_bytes)을 초과했을 때 발생(HTTP 매핑은 services가 담당)."""


class VideoDeletionError(Exception):
    """영상 삭제 중 한 저장소(MinIO/MongoDB/PostgreSQL) 정리가 실패했을 때 발생.

    store에 실패한 저장소명을 담아, 서비스가 사용자용 메시지로 매핑한다.
    """

    def __init__(self, store: str):
        self.store = store
        super().__init__(f"{store} cleanup failed during video deletion")


class AccountDeletionError(Exception):
    """계정 탈퇴 중 한 저장소 정리가 실패했을 때 발생(VideoDeletionError와 같은 계약)."""

    def __init__(self, store: str):
        self.store = store
        super().__init__(f"{store} cleanup failed during account deletion")
