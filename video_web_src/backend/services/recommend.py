"""recommend 서비스 — 카테고리 가중치 검증/조회/갱신 + 재랭킹용 softmax 헬퍼 + user 피처 조립.

웹 계층은 가중치 입력 검증과 페이로드 구성을 여기서 처리한다(데이터 계층은 클린 입력 가정).
"""

import logging
import math
import os

from fastapi import HTTPException
from sqlmodel import Session

from ..data import category as category_data
from ..data import recommend as recommend_data
from ..recommend_system.core import config as rec_config
from ..recommend_system.core import features

log = logging.getLogger(__name__)


def _load_temperature() -> float:
    """env RECOMMEND_TEMPERATURE를 파싱한다. 0 이하/비숫자/비유한 값은 기본값으로 폴백 —
    T=0이면 softmax의 w/T가 ZeroDivisionError로 개인화 피드 전체가 500이 되기 때문."""
    raw = os.getenv("RECOMMEND_TEMPERATURE")
    if raw is None:
        return rec_config.DEFAULT_RERANK_TEMPERATURE
    try:
        t = float(raw)
    except ValueError:
        t = 0.0
    if not math.isfinite(t) or t <= 0:
        log.warning("RECOMMEND_TEMPERATURE=%r 은 유효하지 않아 기본값 %s 을 사용합니다.",
                    raw, rec_config.DEFAULT_RERANK_TEMPERATURE)
        return rec_config.DEFAULT_RERANK_TEMPERATURE
    return t


# 카테고리 재랭킹 softmax 온도(T). 기본 3.0, env로 조정 가능(재학습 불필요).
RECOMMEND_TEMPERATURE = _load_temperature()


def softmax_category_multipliers(weights: list[int], T: float = RECOMMEND_TEMPERATURE) -> list[float]:
    """softmax(weights / T) — 15개 카테고리에 대한 점수 곱셈자(합=1). 수치 안정화(최댓값 차감).

    랭킹 점수 v에 대해 final = v * multiplier[영상 카테고리 인덱스] 로 재랭킹에 쓰인다.
    """
    scaled = [w / T for w in weights]
    m = max(scaled)
    exps = [math.exp(s - m) for s in scaled]
    total = sum(exps)
    return [e / total for e in exps]


def _validate_weights(weights: list[int]) -> None:
    if not isinstance(weights, list) or len(weights) != rec_config.ACTIVE_CATEGORY_COUNT:
        raise HTTPException(
            status_code=422,
            detail=f"카테고리 가중치는 정확히 {rec_config.ACTIVE_CATEGORY_COUNT}개여야 합니다.",
        )
    for w in weights:
        if not isinstance(w, int) or isinstance(w, bool) or not (rec_config.WEIGHT_MIN <= w <= rec_config.WEIGHT_MAX):
            raise HTTPException(
                status_code=422,
                detail=f"가중치는 {rec_config.WEIGHT_MIN}~{rec_config.WEIGHT_MAX} 정수여야 합니다.",
            )


def get_user_weights(session: Session, user_id: str) -> list[int]:
    return recommend_data.get_or_create_active_profile(session, user_id).weights


def update_user_weights(session: Session, user_id: str, weights: list[int]) -> list[int]:
    _validate_weights(weights)
    # 가중치는 개인화 피드의 입력(카테고리 곱셈자)이라 바뀌면 캐시된 추천을 다시 채워야 하는데,
    # 그 재계산(Mongo 시청기록 + torch)은 web 계층(update_my_category_weights)이 페이로드를
    # 받은 뒤 refresh_personalized_feed로 동기 수행한다 — 여기서는 PG 가중치만 갱신한다.
    return recommend_data.set_weights(session, user_id, weights).weights


def _weights_payload(weights: list[int]) -> dict:
    return {
        "weights": weights,
        "categories": [
            {"category_index": i, "category_name": name, "weight": weights[i]}
            for i, name in enumerate(rec_config.DEFAULT_CATEGORIES)
        ],
        "temperature": RECOMMEND_TEMPERATURE,
    }


def get_weights_payload(session: Session, current_user) -> dict:
    """현재 가중치 페이로드. 비로그인은 균등 기본값(UI 렌더용)으로 내려준다."""
    if current_user is None:
        weights = [rec_config.WEIGHT_DEFAULT] * rec_config.ACTIVE_CATEGORY_COUNT
    else:
        weights = get_user_weights(session, current_user.id)
    return _weights_payload(weights)


def update_weights_payload(session: Session, user_id: str, weights: list[int]) -> dict:
    return _weights_payload(update_user_weights(session, user_id, weights))


def build_user_base_feats(session: Session, user_id: str) -> list[float]:
    """추천 user tower/랭킹 DNN용 기본 피처(좋아요 카테고리 히스토그램 기반)를 조립한다.

    PostgreSQL의 VideoLike만으로 계산 — 학습/서빙이 동일한 정의를 쓴다.
    """
    counts_by_id = recommend_data.get_like_category_counts(session, user_id)
    cat_idx = category_data.category_index_by_id(session)
    hist = [0] * rec_config.ACTIVE_CATEGORY_COUNT
    for cid, count in counts_by_id.items():
        idx = cat_idx.get(cid)
        if idx is not None:
            hist[idx] += count
    return features.user_base_feature_vector(hist)
