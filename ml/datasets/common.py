"""공개 추천 데이터셋(KuaiRec/KuaiRand 등) → 학습 파이프라인 공통 계약.

기존 앱 학습(`ml/data_extraction.py`)은 PostgreSQL/Mongo에서 네 종류의 표를 뽑아
`ml/train_two_tower.py`·`ml/train_ranking.py`가 소비한다. 여기서는 데이터셋 어댑터가
**같은 스키마의 DataFrame**을 만들도록 계약을 고정한다 — 그러면 학습/평가 코드가
데이터 출처와 무관하게 동작한다.

`RecData`가 그 계약이다:
  - videos:  video_id, channel_id, category_name, category_index, duration_sec, view_count, like_count
  - history: user_id, video_id, position_sec, watched_at   (시청 시퀀스/랭킹 라벨의 원천)
  - likes:   user_id, video_id                              (좋아요 쌍 + user_base 히스토그램)
  - weights_by_user: dict[user_id -> 15-int 가중치]         (없으면 균등 기본값)

ID는 모두 **문자열**로 정규화한다(vocab json 키가 문자열이라 서빙과 일치). 카테고리는
데이터셋 고유 태그를 15슬롯으로 결정적 매핑한다(임베딩 입력일 뿐 — 앱의 한국어 카테고리
의미와는 무관, 오프라인 벤치마크용 합성값).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from video_web_src.backend.recommender import config


@dataclass
class RecData:
    videos: pd.DataFrame
    history: pd.DataFrame
    likes: pd.DataFrame
    weights_by_user: dict[str, list[int]] = field(default_factory=dict)

    def summary(self) -> str:
        return (
            f"videos={len(self.videos)} users={self.history['user_id'].nunique()} "
            f"history={len(self.history)} likes={len(self.likes)}"
        )


def tag_to_category_index(tag) -> int:
    """데이터셋 태그/카테고리 id(정수 또는 정수 리스트의 첫 값) → 15슬롯 인덱스.

    의미 매핑이 아니라 결정적 해싱(modulo)이다. 카테고리 임베딩과 user_base 히스토그램의
    입력으로만 쓰이므로, 일관되기만 하면 벤치마크엔 충분하다.
    """
    if tag is None:
        return config.category_index(config.DEFAULT_CATEGORY)
    if isinstance(tag, (list, tuple)):
        tag = tag[0] if len(tag) else None
        if tag is None:
            return config.category_index(config.DEFAULT_CATEGORY)
    try:
        return int(tag) % config.ACTIVE_CATEGORY_COUNT
    except (ValueError, TypeError):
        return config.category_index(config.DEFAULT_CATEGORY)


def leave_last_out_split(history: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, str]]:
    """유저별 시간순 마지막 상호작용 1건을 테스트로 분리(leave-last-out).

    반환: (train_history, test_pos) — test_pos[user_id] = 홀드아웃된 video_id.
    상호작용이 1건뿐인 유저는 전부 train에 남기고 테스트에서 제외한다(시퀀스가 필요).
    """
    if history.empty:
        return history, {}
    h = history.sort_values("watched_at").reset_index(drop=True)
    test_pos: dict[str, str] = {}
    drop_idx: list[int] = []
    for uid, grp in h.groupby("user_id"):
        if len(grp) < 2:
            continue
        last = grp.index[-1]
        test_pos[uid] = h.at[last, "video_id"]
        drop_idx.append(last)
    train = h.drop(index=drop_idx).reset_index(drop=True)
    return train, test_pos
