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

REQUIRED_FILES = [
    "two_tower.pt", "ranking_model.pt", "item_embeddings.pt", "item_ids.json",
    "video_vocab.json", "channel_vocab.json",
]


def build_meta() -> dict:
    # vocab 크기는 학습이 만든 파일에서 읽는다(0=pad 자리 +1). 서빙이 모델 임베딩 테이블을
    # 이 크기로 재구성해 state_dict를 부어넣는다.
    video_vocab = json.loads((ARTIFACT_DIR / "video_vocab.json").read_text(encoding="utf-8"))
    channel_vocab = json.loads((ARTIFACT_DIR / "channel_vocab.json").read_text(encoding="utf-8"))
    return {
        "category_order": config.DEFAULT_CATEGORIES,
        "embedding_dim": config.EMBEDDING_DIM,
        "num_videos": len(video_vocab) + 1,
        "num_channels": len(channel_vocab) + 1,
        "num_categories": config.ACTIVE_CATEGORY_COUNT,
        "video_emb_dim": config.VIDEO_EMB_DIM,
        "channel_emb_dim": config.CHANNEL_EMB_DIM,
        "category_emb_dim": config.CATEGORY_EMB_DIM,
        "item_tower_input_dim": config.ITEM_TOWER_INPUT_DIM,
        "query_tower_input_dim": config.QUERY_TOWER_INPUT_DIM,
        "ranking_input_dim": config.RANKING_INPUT_DIM,
        "max_watch_history": config.MAX_WATCH_HISTORY,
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
