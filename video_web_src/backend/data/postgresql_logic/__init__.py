"""PostgreSQL 관계형 데이터 접근 로직.

도메인별 모듈(user/channel/category/video)로 나뉘어 있으며, 기존 호출부
(`from ..data import postgresql_logic as postgresql` → `postgresql.xxx()`) 호환을
위해 여기서 전부 re-export 한다.
"""

from .category import get_or_create_default_category
from .channel import (
    create_channel,
    get_channel_by_id,
    get_channel_by_owner_id,
    get_or_create_channel,
)
from .subscription import is_subscribed, subscribe, unsubscribe
from .user import create_user, get_user_by_id
from .video import (
    delete_video_rows,
    get_channel_videos_page,
    get_public_videos_page,
    get_video_by_id,
    get_video_variants,
    increment_view_count,
)
from .video_like import get_like_state, set_like

__all__ = [
    "create_channel",
    "create_user",
    "delete_video_rows",
    "get_channel_by_id",
    "get_channel_by_owner_id",
    "get_channel_videos_page",
    "get_like_state",
    "get_or_create_channel",
    "get_or_create_default_category",
    "get_public_videos_page",
    "get_user_by_id",
    "get_video_by_id",
    "get_video_variants",
    "increment_view_count",
    "is_subscribed",
    "set_like",
    "subscribe",
    "unsubscribe",
]
