"""MTS Kion → RecData 어댑터 (스텁 — 구현 필요).

MTS Kion(Kaggle "MTS Library"/Rekko 계열)은 OTT 시청 로그다. 원본 파일(예상):
  - interactions.csv : user_id, item_id, last_watch_dt, total_dur, watched_pct
  - users.csv        : user_id, age, income, sex, kids_flg
  - items.csv        : item_id, content_type, title, genres, countries, release_year, …

RecData 매핑 계획(= common.RecData 계약, 다른 어댑터와 동일 스키마):
  - videos  : item_id→video_id, 채널 없음→content studio 또는 "0", 카테고리 ← genres 첫 값
              → tag_to_category_index, duration_sec ← total_dur 중앙값(또는 items 메타),
              view_count ← 상호작용 수, like_count ← 양성(유효 시청) 수
  - history : 양성 = watched_pct ≥ THRESHOLD(예: 0.3) 또는 total_dur 기준. 시간순 last_watch_dt.
  - likes   : 명시 신호 없음 → 유효 시청과 동일(KuaiRec과 같은 관례)
  - weights_by_user : 없음(균등)

구현 시 `..common`의 RecData/tag_to_category_index를 쓰고, CSV는 rglob으로 찾는다
(kuairec/adapter.py·kuairand/adapter.py 패턴 그대로).
"""

from __future__ import annotations

from pathlib import Path

from ..common import RecData  # noqa: F401  (구현 시 사용)


def load(raw_dir: str | Path) -> RecData:
    raise NotImplementedError(
        "MTS Kion 어댑터 미구현 — adapter.py의 TODO(interactions/users/items → RecData)를 채우세요."
    )
