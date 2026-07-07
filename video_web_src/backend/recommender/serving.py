"""추천 모델 서빙 — 학습된 산출물(state_dict + 아이템 임베딩)을 로드해 후보를 점수화한다.

웹 런타임 분리 원칙: 이 모듈의 최상단은 torch/numpy를 import하지 않는다(순수 파이썬 + config).
torch·models·features는 로드/추론 경로 안에서만 지연 import한다. 따라서 산출물이 없거나
torch가 설치돼 있지 않으면 `get_recommender()`가 `_NullRecommender`를 돌려주고, 피드는
기존 최신순 경로로 폴백한다(임시 추천기를 만들지 않는다).

산출물 계약(ARTIFACT_DIR):
    meta.json  two_tower.pt  ranking_model.pt  item_embeddings.pt  item_ids.json
    video_vocab.json  channel_vocab.json
meta.json 의 category_order 가 현재 config.DEFAULT_CATEGORIES 와 다르면(가중치 인덱스가
어긋남) 로드를 거부해 안전하게 폴백한다 — 이 검증이 가장 중요한 안전장치다.

쿼리(2019 그림): seed 영상 피처 ⊕ 유저 past-watch ⊕ user_base ⊕ 카테고리 가중치.
홈 피드는 seed=None(zero-seed), 플레이어 관련영상은 현재 영상을 seed로 준다.
"""

import json
import logging
import math
import os
import threading
from pathlib import Path

from . import config

log = logging.getLogger(__name__)

# 기본 산출물 경로: <repo>/ml/artifacts. env로 덮어쓴다.
_DEFAULT_ARTIFACT_DIR = Path(__file__).resolve().parents[3] / "ml" / "artifacts"
ARTIFACT_DIR = os.getenv("RECOMMENDER_ARTIFACT_DIR", str(_DEFAULT_ARTIFACT_DIR))

# exp(logit) 오버플로 방지용 상한(기대 시청시간 점수는 정렬에만 쓰이므로 상한으로 충분).
_MAX_SCORE_LOGIT = 30.0


class _NullRecommender:
    """모델 부재 시의 no-op 추천기. 피드 서비스는 available()==False면 최신순으로 폴백한다."""

    def available(self) -> bool:
        return False

    def rank(self, seed, watch_history, user_base, weights, candidates):
        return []


class TorchRecommender:
    """Two-Tower 검색 + 랭킹 DNN 추론기. `load`로만 생성한다."""

    def __init__(self, two_tower, ranking_model, item_embeddings, item_id_to_row,
                 video_vocab, channel_vocab):
        self._two_tower = two_tower
        self._ranking_model = ranking_model
        self._item_embeddings = item_embeddings          # torch.Tensor [num_items, dim]
        self._item_id_to_row = item_id_to_row            # dict[str, int]
        self._video_vocab = video_vocab                  # dict[str, int] (0=pad/unknown)
        self._channel_vocab = channel_vocab              # dict[str, int] (0=pad/unknown)

    def available(self) -> bool:
        return True

    @classmethod
    def load(cls, artifact_dir: str) -> "TorchRecommender":
        d = Path(artifact_dir)
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))

        # 가장 중요한 안전장치: 학습 시 카테고리 순서가 현재와 동일해야 가중치 인덱스가 맞는다.
        if meta.get("category_order") != config.DEFAULT_CATEGORIES:
            raise ValueError("artifact category_order가 현재 DEFAULT_CATEGORIES와 일치하지 않습니다.")
        if meta.get("embedding_dim") != config.EMBEDDING_DIM:
            raise ValueError("artifact embedding_dim이 현재 config와 일치하지 않습니다.")

        import torch  # 지연 import — 웹 런타임/테스트가 torch 없이도 동작하도록

        from .models import RankingDNN, TwoTower

        num_videos = meta["num_videos"]
        num_channels = meta["num_channels"]
        num_categories = meta["num_categories"]

        two_tower = TwoTower(num_videos, num_channels, num_categories)
        two_tower.load_state_dict(torch.load(d / "two_tower.pt", map_location="cpu"))
        two_tower.eval()

        ranking_model = RankingDNN(num_videos, num_channels, num_categories)
        ranking_model.load_state_dict(torch.load(d / "ranking_model.pt", map_location="cpu"))
        ranking_model.eval()

        item_embeddings = torch.load(d / "item_embeddings.pt", map_location="cpu")
        item_ids = json.loads((d / "item_ids.json").read_text(encoding="utf-8"))
        item_id_to_row = {vid: i for i, vid in enumerate(item_ids)}
        video_vocab = json.loads((d / "video_vocab.json").read_text(encoding="utf-8"))
        channel_vocab = json.loads((d / "channel_vocab.json").read_text(encoding="utf-8"))

        return cls(two_tower, ranking_model, item_embeddings, item_id_to_row,
                   video_vocab, channel_vocab)

    def rank(self, seed: dict | None, watch_history: list[dict],
             user_base: list[float], weights: list[int],
             candidates: list[dict]) -> list[tuple[str, float]]:
        """후보를 (video_id, exp(logit)=기대 시청시간 점수)로 점수화한다(카테고리 곱셈 전).

        seed: {"video_id","channel_id","category_index","view_count","like_count"} 또는 None(zero-seed).
        watch_history: [{"video_id": ...}] (최근순). candidates: 후보 영상 dict 목록 — 각
        {"video_id","channel_id","category_index","view_count","like_count","duration_sec"}.

        쿼리 임베딩(seed ⊕ past-watch ⊕ user_base ⊕ weights)과 사전계산 아이템 임베딩의
        내적으로 상위 RETRIEVAL_TOP_N을 고른 뒤 랭킹 DNN으로 점수화한다. seed 영상 자신과
        임베딩이 없는(학습 이후 업로드된) 후보는 검색에서 제외된다(피드가 최신순으로 덧붙인다).
        """
        import torch

        seed_video_id = seed.get("video_id") if seed else None
        # 임베딩이 있고, seed 자신이 아닌 후보만 검색 대상.
        known = [
            c for c in candidates
            if c["video_id"] in self._item_id_to_row and c["video_id"] != seed_video_id
        ]
        if not known:
            return []

        with torch.no_grad():
            query_emb = self._build_query_embedding(seed, watch_history, user_base, weights)  # [dim]

            rows = [self._item_id_to_row[c["video_id"]] for c in known]
            item_emb = self._item_embeddings[rows]    # [k, dim]
            retrieval_scores = item_emb @ query_emb   # [k]

            top_n = min(config.RETRIEVAL_TOP_N, len(known))
            top_idx = torch.topk(retrieval_scores, top_n).indices.tolist()
            top = [known[i] for i in top_idx]

            logits = self._score_candidates(top, watch_history, user_base, weights).tolist()

        return [
            (c["video_id"], math.exp(min(float(s), _MAX_SCORE_LOGIT)))
            for c, s in zip(top, logits)
        ]

    # ── 내부 헬퍼 ────────────────────────────────────────────
    def _history_idx(self, watch_history: list[dict]) -> list[int]:
        """시청기록 video_id를 vocab 인덱스로(미지 제거, 최근 MAX_WATCH_HISTORY개)."""
        idx = [
            self._video_vocab[h["video_id"]]
            for h in (watch_history or [])
            if h.get("video_id") in self._video_vocab
        ]
        return idx[:config.MAX_WATCH_HISTORY]

    def _build_query_embedding(self, seed, watch_history, user_base, weights):
        import torch

        from . import features

        hist_idx, hist_mask = features.pad_history(self._history_idx(watch_history))

        if seed is not None:
            has_seed = 1.0
            sv = self._video_vocab.get(seed.get("video_id"), 0)
            sc = self._channel_vocab.get(seed.get("channel_id"), 0)
            scat = seed.get("category_index", 0)
            snum = features.seed_numeric(seed.get("view_count", 0), seed.get("like_count", 0))
        else:
            has_seed, sv, sc, scat = 0.0, 0, 0, 0
            snum = [0.0] * config.SEED_NUMERIC_DIM

        weights_norm = config.normalize_weights(weights)
        emb = self._two_tower.embed_query(
            seed_video_idx=torch.tensor([sv]),
            seed_channel_idx=torch.tensor([sc]),
            seed_cat_idx=torch.tensor([scat]),
            seed_numeric=features.to_tensor([snum]),
            has_seed=torch.tensor([[has_seed]]),
            hist_video_idx=torch.tensor([hist_idx]),
            hist_mask=features.to_tensor([hist_mask]),
            user_base=features.to_tensor([list(user_base)]),
            weights=features.to_tensor([weights_norm]),
        )
        return emb[0]

    def _score_candidates(self, cands, watch_history, user_base, weights):
        import torch

        from . import features

        n = len(cands)
        hist_idx, hist_mask = features.pad_history(self._history_idx(watch_history))
        weights_norm = config.normalize_weights(weights)

        cand_video_idx = torch.tensor([self._video_vocab.get(c["video_id"], 0) for c in cands])
        cand_channel_idx = torch.tensor([self._channel_vocab.get(c["channel_id"], 0) for c in cands])
        cand_cat_idx = torch.tensor([c["category_index"] for c in cands])
        cand_numeric = features.to_tensor([
            features.item_numeric(c["view_count"], c["like_count"], c["duration_sec"]) for c in cands
        ])
        return self._ranking_model(
            cand_video_idx,
            cand_channel_idx,
            cand_cat_idx,
            cand_numeric,
            torch.tensor([hist_idx] * n),
            features.to_tensor([hist_mask] * n),
            features.to_tensor([list(user_base)] * n),
            features.to_tensor([weights_norm] * n),
        )


_recommender = None
_recommender_lock = threading.Lock()


def get_recommender():
    """프로세스 1회 로드되는 추천기 싱글턴. 산출물/torch 부재 시 _NullRecommender.

    이중 검사 잠금 — lru_cache는 최초 동시 호출 시 각자 모델을 로드할 수 있어(결과는
    같지만 무거운 로딩이 중복) 락으로 첫 로드를 직렬화한다. 이후 호출은 락 없이 반환.
    """
    global _recommender
    if _recommender is None:
        with _recommender_lock:
            if _recommender is None:
                _recommender = _load_recommender()
    return _recommender


def _load_recommender():
    try:
        model = TorchRecommender.load(ARTIFACT_DIR)
        log.info("추천 모델을 로드했습니다: %s", ARTIFACT_DIR)
        return model
    except Exception as exc:
        log.warning("추천 산출물을 사용할 수 없어 최신순 피드로 폴백합니다 (%s)", exc)
        return _NullRecommender()
