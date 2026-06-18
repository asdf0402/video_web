"""추천 모델 서빙 — 학습된 산출물(state_dict + 아이템 임베딩)을 로드해 후보를 점수화한다.

웹 런타임 분리 원칙: 이 모듈의 최상단은 torch/numpy를 import하지 않는다(순수 파이썬 + config).
torch·models·features는 로드/추론 경로 안에서만 지연 import한다. 따라서 산출물이 없거나
torch가 설치돼 있지 않으면 `get_recommender()`가 `_NullRecommender`를 돌려주고, 피드는
기존 최신순 경로로 폴백한다(임시 추천기를 만들지 않는다).

산출물 계약(ARTIFACT_DIR):
    meta.json  item_embeddings.pt  item_ids.json  user_tower.pt  ranking_model.pt
meta.json 의 category_order 가 현재 config.DEFAULT_CATEGORIES 와 다르면(가중치 인덱스가
어긋남) 로드를 거부해 안전하게 폴백한다 — 이 검증이 가장 중요한 안전장치다.
"""

import json
import logging
import os
from functools import lru_cache
from pathlib import Path

from . import config

log = logging.getLogger(__name__)

# 기본 산출물 경로: <repo>/ml/artifacts. env로 덮어쓴다.
_DEFAULT_ARTIFACT_DIR = Path(__file__).resolve().parents[3] / "ml" / "artifacts"
ARTIFACT_DIR = os.getenv("RECOMMENDER_ARTIFACT_DIR", str(_DEFAULT_ARTIFACT_DIR))


class _NullRecommender:
    """모델 부재 시의 no-op 추천기. 피드 서비스는 available()==False면 최신순으로 폴백한다."""

    def available(self) -> bool:
        return False

    def rank(self, user_base_feats, user_weights, candidates):
        return []


class TorchRecommender:
    """Two-Tower 검색 + 랭킹 DNN 추론기. `load`로만 생성한다."""

    def __init__(self, user_tower, ranking_model, item_embeddings, item_id_to_row):
        self._user_tower = user_tower
        self._ranking_model = ranking_model
        self._item_embeddings = item_embeddings          # torch.Tensor [num_items, dim]
        self._item_id_to_row = item_id_to_row            # dict[str, int]

    def available(self) -> bool:
        return True

    @classmethod
    def load(cls, artifact_dir: str) -> "TorchRecommender":
        d = Path(artifact_dir)
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))

        # 가장 중요한 안전장치: 학습 시 카테고리 순서가 현재와 동일해야 가중치 인덱스가 맞는다.
        if meta.get("category_order") != config.DEFAULT_CATEGORIES:
            raise ValueError("artifact category_order가 현재 DEFAULT_CATEGORIES와 일치하지 않습니다.")

        import torch  # 지연 import — 웹 런타임/테스트가 torch 없이도 동작하도록

        from .models import RankingDNN, UserTower

        user_tower = UserTower(
            in_dim=meta["user_tower_input_dim"],
            hidden_dim=meta["tower_hidden_dim"],
            out_dim=meta["embedding_dim"],
        )
        user_tower.load_state_dict(torch.load(d / "user_tower.pt", map_location="cpu"))
        user_tower.eval()

        ranking_model = RankingDNN(
            in_dim=meta["ranking_input_dim"],
            hidden_dim=meta["ranking_hidden_dim"],
        )
        ranking_model.load_state_dict(torch.load(d / "ranking_model.pt", map_location="cpu"))
        ranking_model.eval()

        item_embeddings = torch.load(d / "item_embeddings.pt", map_location="cpu")
        item_ids = json.loads((d / "item_ids.json").read_text(encoding="utf-8"))
        item_id_to_row = {vid: i for i, vid in enumerate(item_ids)}

        return cls(user_tower, ranking_model, item_embeddings, item_id_to_row)

    def rank(self, user_base_feats: list[float], user_weights: list[int],
             candidates: list[dict]) -> list[tuple[str, float]]:
        """후보를 (video_id, dnn_video_score)로 점수화한다(카테고리 곱셈 전).

        candidates: [{"video_id", "category_index", "duration_sec", "view_count"}].
        검색(Two-Tower 내적)으로 상위 RETRIEVAL_TOP_N을 고른 뒤 랭킹 DNN으로 점수화한다.
        임베딩이 없는(학습 이후 업로드된) 후보는 검색에서 제외된다 — 피드 서비스가 최신순으로 덧붙인다.
        """
        import torch

        from . import features

        # 임베딩이 있는 후보만 검색 대상.
        known = [c for c in candidates if c["video_id"] in self._item_id_to_row]
        if not known:
            return []

        with torch.no_grad():
            user_in = features.to_tensor([features.user_tower_input(user_base_feats, user_weights)])
            user_emb = self._user_tower(user_in)[0]  # [dim]

            rows = [self._item_id_to_row[c["video_id"]] for c in known]
            item_emb = self._item_embeddings[rows]    # [k, dim]
            retrieval_scores = item_emb @ user_emb    # [k]

            # 검색 상위 N만 랭킹으로.
            top_n = min(config.RETRIEVAL_TOP_N, len(known))
            top_idx = torch.topk(retrieval_scores, top_n).indices.tolist()
            top = [known[i] for i in top_idx]

            ranking_rows = [
                features.ranking_input(
                    features.item_feature_vector(c["category_index"], c["duration_sec"], c["view_count"]),
                    user_base_feats,
                    user_weights,
                )
                for c in top
            ]
            scores = self._ranking_model(features.to_tensor(ranking_rows)).tolist()

        return [(c["video_id"], float(s)) for c, s in zip(top, scores)]


@lru_cache(maxsize=1)
def get_recommender():
    """프로세스 1회 로드되는 추천기 싱글턴. 산출물/torch 부재 시 _NullRecommender."""
    try:
        model = TorchRecommender.load(ARTIFACT_DIR)
        log.info("추천 모델을 로드했습니다: %s", ARTIFACT_DIR)
        return model
    except Exception as exc:
        log.warning("추천 산출물을 사용할 수 없어 최신순 피드로 폴백합니다 (%s)", exc)
        return _NullRecommender()
