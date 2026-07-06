"""응답(response) Pydantic 모델.

요청 모델(model/의 *Form/*Login 등)과 대칭으로, 라우터가 내려주는 JSON 응답의
계약을 한곳에 고정한다. 라우터에 `response_model=`로 붙이면 (1) OpenAPI 문서에
응답 스키마가 잡히고, (2) 서비스가 만든 dict의 필드/타입이 검증되어 드리프트를
조기에 잡는다. 손으로 만든 dict를 반환하던 기존 방식의 약점(문서/타입 부재)을 보완.

서비스는 계속 dict를 반환하고, FastAPI가 이 모델로 직렬화/검증한다(서비스 시그니처
변경 없음). datetime 필드는 FastAPI가 ISO 8601 문자열로 직렬화한다.
"""
from datetime import datetime

from pydantic import BaseModel


# ── 공용 ────────────────────────────────────────────────────
class MessageOut(BaseModel):
    message: str


# ── auth ────────────────────────────────────────────────────
class MeOut(BaseModel):
    username: str
    email: str
    name: str
    avatar_url: str | None = None
    channel_id: str | None = None


# ── 계정(account) ───────────────────────────────────────────
class EmailChangeOut(BaseModel):
    message: str
    email: str  # 변경된 이메일 — 프론트가 프로필 카드를 즉시 갱신하는 데 쓴다.


# ── 카테고리 ────────────────────────────────────────────────
class CategoryOut(BaseModel):
    id: int
    name: str


class CategoryListOut(BaseModel):
    categories: list[CategoryOut]


# ── 홈 피드 ─────────────────────────────────────────────────
class VideoCardOut(BaseModel):
    id: str
    title: str
    channel_id: str
    channel_name: str
    channel_avatar: str | None = None
    thumbnail_url: str | None = None
    views: int
    uploaded_at: str  # 서비스가 isoformat()으로 직렬화한 문자열


class FeedOut(BaseModel):
    videos: list[VideoCardOut]
    total: int
    page: int


# ── 재생(playback) ──────────────────────────────────────────
class QualityOut(BaseModel):
    resolution: int
    url: str


class PlaybackOut(BaseModel):
    """단일 엔드포인트가 상태에 따라 형태가 달라진다(polymorphic).

    processing/failed: id·title·status·default_url(None)·qualities([])만 채워지고
    나머지는 None(기본값)으로 내려간다. ready: 전체 메타가 채워진다. 일관된 키 집합을
    유지하기 위해 모든 부가 필드는 Optional로 둔다.
    """
    id: str
    title: str
    status: str
    default_url: str | None = None
    qualities: list[QualityOut] = []
    description: str | None = None
    views: int | None = None
    uploaded_at: datetime | None = None
    duration_sec: int | None = None
    channel_id: str | None = None
    channel_name: str | None = None
    channel_avatar: str | None = None
    like_count: int | None = None
    liked: bool | None = None
    resume_position_sec: int | None = None


class LikeStateOut(BaseModel):
    liked: bool
    like_count: int


# ── 채널 ────────────────────────────────────────────────────
class ChannelCreateOut(BaseModel):
    id: str
    name: str
    owner_id: str


class ChannelUpdateOut(BaseModel):
    id: str
    name: str
    description: str
    avatar_url: str | None = None


class ChannelVideoOut(BaseModel):
    id: str
    title: str
    thumbnail_url: str | None = None
    views: int
    uploaded_at: datetime | None = None
    status: str
    # 채널 관리 탭의 수정 모달 프리필용(추가 fetch 없이) — 기본값이라 기존 응답과 호환.
    description: str = ""
    visibility: str = "public"


class ChannelDetailOut(BaseModel):
    id: str
    name: str
    description: str | None = None
    owner_id: str
    created_at: datetime | None = None
    video_count: int
    total_views: int = 0  # 채널 전체 조회수 합(소개 탭) — 기본값이라 기존 응답과 호환.
    avatar_url: str | None = None
    subscribe_num: int
    is_owner: bool
    is_subscribed: bool
    videos: list[ChannelVideoOut]
    total: int
    page: int


class SubscriptionOut(BaseModel):
    subscribed: bool
    subscribe_num: int


class VideoUpdateOut(BaseModel):
    id: str
    title: str
    description: str
    visibility: str
    status: str


# ── 재생목록(playlist) ──────────────────────────────────────
class PlaylistOut(BaseModel):
    id: int
    name: str
    is_public: bool
    video_count: int
    contains_video: bool | None = None  # GET /playlists?video= 로 요청했을 때만 채워진다.


class PlaylistListOut(BaseModel):
    playlists: list[PlaylistOut]


class PlaylistDetailOut(BaseModel):
    id: int
    name: str
    is_public: bool
    is_owner: bool
    video_count: int
    videos: list[VideoCardOut]


class PlaylistVideoStateOut(BaseModel):
    playlist_id: int
    video_id: str
    contains: bool
    video_count: int


# ── 댓글(comment) ───────────────────────────────────────────
class CommentOut(BaseModel):
    id: str
    text: str
    user_id: str
    author_name: str
    author_avatar: str | None = None
    likes: int
    created_at: str | None = None


class CommentListOut(BaseModel):
    comments: list[CommentOut]
    total: int


# ── 시청기록(watch history) ─────────────────────────────────
class HistoryItemOut(BaseModel):
    id: str
    title: str
    channel_id: str
    channel_name: str
    channel_avatar: str | None = None
    thumbnail_url: str | None = None
    uploaded_at: str
    duration_sec: int
    position_sec: int
    watched_at: str | None = None


class HistoryListOut(BaseModel):
    history: list[HistoryItemOut]


# ── 추천 카테고리 가중치 ─────────────────────────────────────
class CategoryWeightItem(BaseModel):
    category_index: int
    category_name: str
    weight: int


class CategoryWeightsOut(BaseModel):
    weights: list[int]                       # 정규 순서(DEFAULT_CATEGORIES)의 15-int 벡터
    categories: list[CategoryWeightItem]     # 슬라이더 렌더용 (이름+값)
    temperature: float                       # 재랭킹 softmax 온도 T
