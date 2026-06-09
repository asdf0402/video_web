# 현재 구현된 기능에 대응하는 테이블만 등록한다(create_db_and_tables가 이 메타데이터를
# 기준으로 테이블을 만든다). 아직 구현되지 않은 플레이리스트/추천 스키마는 docs/FUTURE_SCHEMA.md에
# 설계로 보존하고, 기능을 실제로 붙일 때 테이블을 되살린다.
from .user_table import User
from .channel_table import Channel
from .category_table import Category
from .video_table import Video
from .video_variant_table import VideoVariant
from .subscription_table import Subscription
from .video_like_table import VideoLike
