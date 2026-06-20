import threading
import time
from typing import Any


class TTLCache:
    """프로세스 내 단일 인스턴스를 모든 요청이 공유하는 간단한 TTL 캐시.
    sync 라우트는 스레드풀에서 동시 실행되므로 Lock으로 보호한다."""

    def __init__(self, ttl_seconds: float):
        self._ttl = ttl_seconds
        self._store: dict[Any, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def get(self, key: Any) -> Any | None:
        now = time.monotonic()
        with self._lock:
            hit = self._store.get(key)
            if hit and now - hit[0] < self._ttl:
                return hit[1]
            return None

    def set(self, key: Any, value: Any) -> None:
        with self._lock:
            self._store[key] = (time.monotonic(), value)

    def invalidate(self, key: Any) -> None:
        """단일 키만 무효화한다(없으면 no-op). 유저별 캐시에서 한 유저만 비울 때 쓴다."""
        with self._lock:
            self._store.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()
