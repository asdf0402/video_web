"""ml 파이프라인 스모크 테스트 — torch 설치된 학습 환경에서 수동 실행.

웹 테스트 스위트(testpaths=tests)에는 포함되지 않는다(torch 의존). 합성 데이터로
모델 출력 shape, 빈도 추정기, 산출물 저장/서빙 로드 왕복(seed 유무 모두)을 점검한다.

실행: `python -m ml.test_smoke` (리포지토리 루트, torch 필요)
"""

import json
import tempfile
from pathlib import Path

import torch

from video_web_src.backend.recommender import config, features
from video_web_src.backend.recommender.freq import StreamingFrequencyEstimator
from video_web_src.backend.recommender.models import RankingDNN, TwoTower
from video_web_src.backend.recommender.serving import TorchRecommender

NUM_VIDEOS = 4   # 0=pad, 1..3 실제
NUM_CHANNELS = 3  # 0=pad, 1..2 실제


def _zero_user():
    return [0.0] * config.USER_BASE_FEATURE_DIM


def _uniform_weights():
    return [config.WEIGHT_DEFAULT] * config.ACTIVE_CATEGORY_COUNT


def test_tower_shapes():
    model = TwoTower(NUM_VIDEOS, NUM_CHANNELS)
    item = model.embed_items(
        torch.tensor([1]), torch.tensor([1]), torch.tensor([0]),
        features.to_tensor([features.item_numeric(10.0, 2.0, 100.0)]),
    )
    query = model.embed_query(
        seed_video_idx=torch.tensor([1]), seed_channel_idx=torch.tensor([1]),
        seed_cat_idx=torch.tensor([0]), seed_numeric=features.to_tensor([features.seed_numeric(10.0, 2.0)]),
        has_seed=torch.tensor([[1.0]]),
        hist_video_idx=torch.tensor([features.pad_history([2, 3])[0]]),
        hist_mask=features.to_tensor([features.pad_history([2, 3])[1]]),
        user_base=features.to_tensor([_zero_user()]),
        weights=features.to_tensor([config.normalize_weights(_uniform_weights())]),
    )
    assert item.shape == (1, config.EMBEDDING_DIM)
    assert query.shape == (1, config.EMBEDDING_DIM)
    assert abs(float(query.norm()) - 1.0) < 1e-4   # L2 정규화


def test_ranking_shape():
    model = RankingDNN(NUM_VIDEOS, NUM_CHANNELS)
    hist_idx, hist_mask = features.pad_history([2, 3])
    out = model(
        torch.tensor([1]), torch.tensor([1]), torch.tensor([0]),
        features.to_tensor([features.item_numeric(5.0, 1.0, 50.0)]),
        torch.tensor([hist_idx]), features.to_tensor([hist_mask]),
        features.to_tensor([_zero_user()]),
        features.to_tensor([config.normalize_weights(_uniform_weights())]),
    )
    assert out.shape == (1,)


def test_freq_estimator():
    est = StreamingFrequencyEstimator(num_buckets=1024)
    for step, vid in enumerate(["a", "b", "a", "a", "b"], start=1):
        est.update(vid, step)
    assert 0.0 < est.prob("a") <= 1.0
    assert 0.0 < est.prob("b") <= 1.0


def test_export_load_roundtrip():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        two = TwoTower(NUM_VIDEOS, NUM_CHANNELS)
        rank = RankingDNN(NUM_VIDEOS, NUM_CHANNELS)
        item_ids = ["v1", "v2", "v3"]
        video_vocab = {"v1": 1, "v2": 2, "v3": 3}
        channel_vocab = {"c1": 1, "c2": 2}
        with torch.no_grad():
            item_emb = two.embed_items(
                torch.tensor([1, 2, 3]), torch.tensor([1, 1, 2]), torch.tensor([0, 1, 2]),
                features.to_tensor([
                    features.item_numeric(10.0, 1.0, 10.0),
                    features.item_numeric(20.0, 2.0, 20.0),
                    features.item_numeric(30.0, 3.0, 30.0),
                ]),
            )
        torch.save(two.state_dict(), d / "two_tower.pt")
        torch.save(rank.state_dict(), d / "ranking_model.pt")
        torch.save(item_emb, d / "item_embeddings.pt")
        (d / "item_ids.json").write_text(json.dumps(item_ids))
        (d / "video_vocab.json").write_text(json.dumps(video_vocab))
        (d / "channel_vocab.json").write_text(json.dumps(channel_vocab))
        (d / "meta.json").write_text(json.dumps({
            "category_order": config.DEFAULT_CATEGORIES,
            "embedding_dim": config.EMBEDDING_DIM,
            "num_videos": NUM_VIDEOS,
            "num_channels": NUM_CHANNELS,
            "num_categories": config.ACTIVE_CATEGORY_COUNT,
        }))
        rec = TorchRecommender.load(str(d))
        assert rec.available()
        candidates = [
            {"video_id": "v1", "channel_id": "c1", "category_index": 0, "view_count": 10.0,
             "like_count": 1.0, "duration_sec": 10.0},
            {"video_id": "v2", "channel_id": "c1", "category_index": 1, "view_count": 20.0,
             "like_count": 2.0, "duration_sec": 20.0},
            {"video_id": "v3", "channel_id": "c2", "category_index": 2, "view_count": 30.0,
             "like_count": 3.0, "duration_sec": 30.0},
        ]
        # zero-seed(홈 피드) 경로
        home = rec.rank(None, [{"video_id": "v2"}], _zero_user(), _uniform_weights(), candidates)
        assert {vid for vid, _ in home} == {"v1", "v2", "v3"}
        # seed 경로(관련영상): seed=v1 → v1은 후보에서 제외된다.
        seed = {"video_id": "v1", "channel_id": "c1", "category_index": 0,
                "view_count": 10.0, "like_count": 1.0}
        related = rec.rank(seed, [{"video_id": "v2"}], _zero_user(), _uniform_weights(), candidates)
        assert {vid for vid, _ in related} == {"v2", "v3"}


if __name__ == "__main__":
    test_tower_shapes()
    test_ranking_shape()
    test_freq_estimator()
    test_export_load_roundtrip()
    print("ml smoke tests passed")
