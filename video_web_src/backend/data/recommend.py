"""recommend 도메인 데이터 접근 — PostgreSQL 전용(추천 프로필 + 가중치).

데이터 계층은 HTTP를 모른다(검증/예외 매핑은 services/recommend.py 책임). 가중치 벡터는
RecommendProfile.weights(JSON 칼럼)에 정규 순서로 저장된다.
"""

from sqlmodel import Session, col, select

from .tables.recommend import RecommendProfile, _default_weights
from .tables.video import Video
from .tables.video_like import VideoLike


def get_active_profile(session: Session, user_id: str) -> RecommendProfile | None:
    return session.exec(
        select(RecommendProfile)
        .where(RecommendProfile.user_id == user_id, RecommendProfile.is_active == True)  # noqa: E712
    ).first()


def get_or_create_active_profile(session: Session, user_id: str) -> RecommendProfile:
    """유저의 활성 추천 프로필을 가져오거나, 없으면 균등 기본값으로 생성한다."""
    profile = get_active_profile(session, user_id)
    if profile is None:
        profile = RecommendProfile(user_id=user_id, weights=_default_weights())
        session.add(profile)
        session.commit()
        session.refresh(profile)
    return profile


def set_weights(session: Session, user_id: str, weights: list[int]) -> RecommendProfile:
    """활성 프로필의 가중치를 갱신(upsert)한다. 입력은 검증된 것으로 가정한다(서비스 책임)."""
    profile = get_or_create_active_profile(session, user_id)
    profile.weights = list(weights)
    session.add(profile)
    session.commit()
    session.refresh(profile)
    return profile


def get_like_category_counts(session: Session, user_id: str) -> dict[int, int]:
    """유저가 좋아요한 영상들을 category_id별로 집계한다(추천 user 피처용).

    category_id → 좋아요 수. 서비스가 category_index_by_id로 15차원 히스토그램으로 변환한다.
    """
    rows = session.exec(
        select(Video.category_id)
        .join(VideoLike, col(VideoLike.video_id) == col(Video.id))
        .where(VideoLike.user_id == user_id, col(VideoLike.is_like).is_(True))
    ).all()
    counts: dict[int, int] = {}
    for cid in rows:
        counts[cid] = counts.get(cid, 0) + 1
    return counts
