"""피처 빌더 — 학습(training/)과 서빙이 공유. 피처의 차원·순서 계약을 한곳에 고정한다.

ID(video/channel/category)는 모델의 nn.Embedding이 담당하므로 여기서는 다루지 않는다.
이 모듈은 (1) 수치 피처(log1p), (2) 좋아요 히스토그램 기반 user_base, (3) 시청 시퀀스
padding 규칙만 책임진다 — 모두 순수 파이썬(math)이라 torch 없이 import/사용할 수 있다
(웹 서비스·피드가 재사용). torch는 to_tensor에서만 지연 import한다.
"""

import math

from . import config


def item_numeric(view_count: float, like_count: float, duration_sec: float) -> list[float]:
    """아이템 수치 피처 = log1p(views) ⊕ log1p(likes) ⊕ log1p(duration). 길이 == ITEM_NUMERIC_DIM."""
    return [
        math.log1p(max(view_count, 0.0)),
        math.log1p(max(like_count, 0.0)),
        math.log1p(max(duration_sec, 0.0)),
    ]


def seed_numeric(view_count: float, like_count: float) -> list[float]:
    """seed 영상 수치 피처 = log1p(views) ⊕ log1p(likes). 길이 == SEED_NUMERIC_DIM."""
    return [math.log1p(max(view_count, 0.0)), math.log1p(max(like_count, 0.0))]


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


def pad_history(idx_list: list[int], max_len: int = config.MAX_WATCH_HISTORY) -> tuple[list[int], list[float]]:
    """시청 시퀀스 인덱스를 고정 길이로 padding하고 mask를 만든다(학습/서빙 공통 규칙).

    가장 최근 max_len개만 사용한다(앞쪽이 최근이라고 가정). pad 인덱스는 0(임베딩 padding_idx),
    mask는 실제 항목 1.0 / pad 0.0. 반환: (padded_idx[max_len], mask[max_len]).
    """
    idx = list(idx_list)[:max_len]
    pad = max_len - len(idx)
    mask = [1.0] * len(idx) + [0.0] * pad
    return idx + [0] * pad, mask


def to_tensor(rows: list[list[float]]):
    import torch  # 지연 import — 순수 피처 빌더는 torch 없이 쓰이므로

    return torch.tensor(rows, dtype=torch.float32)
