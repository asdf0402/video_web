"""피처 빌더 — 학습(ml/)과 서빙이 공유. 피처의 차원·순서 계약을 한곳에 고정한다.

벡터 빌더는 순수 파이썬(math)이라 torch 없이도 import/사용할 수 있다(웹 서비스·피드가 재사용).
torch는 to_tensor에서만 지연 import한다 — 서빙 fallback이 torch 없이 동작해야 하기 때문.
config의 ITEM_FEATURE_DIM / USER_BASE_FEATURE_DIM / CATEGORY_WEIGHT_DIM과 정확히 맞아야 한다.
"""

import math

from . import config


def item_feature_vector(category_index: int, duration_sec: float, view_count: float) -> list[float]:
    """단일 아이템 피처: 카테고리 one-hot(15) ⊕ log1p(duration) ⊕ log1p(views).

    길이 == config.ITEM_FEATURE_DIM.
    """
    one_hot = [0.0] * config.ACTIVE_CATEGORY_COUNT
    if 0 <= category_index < config.ACTIVE_CATEGORY_COUNT:
        one_hot[category_index] = 1.0
    return one_hot + [math.log1p(max(duration_sec, 0.0)), math.log1p(max(view_count, 0.0))]


def user_base_feature_vector(like_category_counts: list[int]) -> list[float]:
    """유저 기본 피처: 좋아요 카테고리 히스토그램(15, 합=1로 정규화) ⊕ log1p(총 좋아요 수).

    길이 == config.USER_BASE_FEATURE_DIM. 좋아요가 없으면 균등(0 벡터 + 0)로 둔다.
    PostgreSQL의 VideoLike만으로 학습/서빙 모두 동일하게 계산할 수 있다.
    """
    total = sum(like_category_counts)
    if total > 0:
        hist = [c / total for c in like_category_counts]
    else:
        hist = [0.0] * config.ACTIVE_CATEGORY_COUNT
    return hist + [math.log1p(total)]


def user_tower_input(user_base: list[float], weights: list[int]) -> list[float]:
    """UserTower 입력 = user_base ⊕ 정규화 가중치. 길이 == config.USER_TOWER_INPUT_DIM."""
    return list(user_base) + config.normalize_weights(weights)


def ranking_input(item_feats: list[float], user_base: list[float], weights: list[int]) -> list[float]:
    """RankingDNN 입력 = item ⊕ user_base ⊕ 정규화 가중치. 길이 == config.RANKING_INPUT_DIM."""
    return list(item_feats) + list(user_base) + config.normalize_weights(weights)


def to_tensor(rows: list[list[float]]):
    import torch  # 지연 import — 순수 피처 빌더는 torch 없이 쓰이므로

    return torch.tensor(rows, dtype=torch.float32)
