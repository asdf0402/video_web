"""산출물 번들 마무리 — meta.json 작성 + 필수 파일 검증.

학습 순서: train_two_tower.py → train_ranking.py → export.py.
export.py는 두 학습이 만든 state_dict/임베딩이 모두 있는지 확인하고, 서빙이 모델을
재구성할 때 필요한 차원·카테고리 순서를 meta.json에 기록한다(서빙↔학습 계약).

meta.json.category_order 가 서빙 측 config.DEFAULT_CATEGORIES 와 다르면 서빙이 로드를
거부하고 최신순으로 폴백한다 — 가중치 인덱스 어긋남을 막는 핵심 안전장치.

실행(리포지토리 루트에서):
    python -m ml.export
"""

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from video_web_src.backend.recommender import config

ARTIFACT_DIR = Path(os.getenv("RECOMMENDER_ARTIFACT_DIR", str(Path(__file__).resolve().parent / "artifacts")))

REQUIRED_FILES = ["user_tower.pt", "item_embeddings.pt", "item_ids.json", "ranking_model.pt"]


def build_meta() -> dict:
    return {
        "category_order": config.DEFAULT_CATEGORIES,
        "embedding_dim": config.EMBEDDING_DIM,
        "tower_hidden_dim": config.TOWER_HIDDEN_DIM,
        "ranking_hidden_dim": config.RANKING_HIDDEN_DIM,
        "item_feature_dim": config.ITEM_FEATURE_DIM,
        "user_base_feature_dim": config.USER_BASE_FEATURE_DIM,
        "category_weight_dim": config.CATEGORY_WEIGHT_DIM,
        "user_tower_input_dim": config.USER_TOWER_INPUT_DIM,
        "ranking_input_dim": config.RANKING_INPUT_DIM,
        "trained_at": datetime.now(timezone.utc).isoformat(),
    }


def main():
    missing = [f for f in REQUIRED_FILES if not (ARTIFACT_DIR / f).exists()]
    if missing:
        raise SystemExit(
            f"필수 산출물이 없습니다: {missing}. train_two_tower.py / train_ranking.py를 먼저 실행하세요."
        )
    (ARTIFACT_DIR / "meta.json").write_text(
        json.dumps(build_meta(), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"[export] meta.json 작성 완료 → {ARTIFACT_DIR}")


if __name__ == "__main__":
    main()
