"""MIND(Microsoft News Dataset) → RecData 어댑터 (스텁 — 구현 필요).

MIND는 뉴스 추천 데이터(impression 로그 + 클릭 라벨)다. 원본 파일(예상, MIND-small/large):
  - behaviors.tsv : impression_id, user_id, time, history(클릭한 news_id 공백구분),
                    impressions(news_id-label 쌍, label 1=클릭/0=노출만)
  - news.tsv      : news_id, category, subcategory, title, abstract, url,
                    title_entities, abstract_entities

RecData 매핑 계획(= common.RecData 계약):
  - videos  : news_id→video_id, 채널 ← category(또는 subcategory)를 id로, 카테고리 ←
              category 문자열 → 안정 해시 → tag_to_category_index(15슬롯),
              duration_sec ← 없음→0(또는 abstract 길이 등 프록시),
              view_count ← impressions 등장 수, like_count ← 클릭(label=1) 수
  - history : 양성 = label==1 클릭(또는 behaviors.history). 시간순 time.
  - likes   : 명시 좋아요 없음 → 클릭과 동일(관례)
  - weights_by_user : 없음(균등)

주의: MIND는 KuaiRand처럼 **진짜 음성(label=0 노출)**이 있으므로, 랭킹 학습에 실제 음성을
쓸 여지가 있다(현재 run 경로는 랜덤 음성을 쓴다 — kuairand/eda.py 메모 참고).
구현은 `..common`의 RecData/tag_to_category_index를 쓰고 CSV/TSV는 rglob으로 찾는다.
"""

from __future__ import annotations

from pathlib import Path

from ..common import RecData  # noqa: F401  (구현 시 사용)


def load(raw_dir: str | Path) -> RecData:
    raise NotImplementedError(
        "MIND 어댑터 미구현 — adapter.py의 TODO(behaviors/news → RecData)를 채우세요."
    )
