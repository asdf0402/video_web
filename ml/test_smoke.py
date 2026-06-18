"""ml 파이프라인 스모크 테스트 — torch 설치된 학습 환경에서 수동 실행.

웹 테스트 스위트(testpaths=tests)에는 포함되지 않는다(torch 의존). 합성 데이터로
모델 출력 shape, 빈도 추정기, 산출물 저장/서빙 로드 왕복을 점검한다.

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


def test_tower_shapes():
    model = TwoTower()
    user = features.to_tensor([features.user_tower_input([0.0] * config.USER_BASE_FEATURE_DIM,
                                                         [config.WEIGHT_DEFAULT] * config.ACTIVE_CATEGORY_COUNT)])
    item = features.to_tensor([features.item_feature_vector(0, 100.0, 10.0)])
    u, i = model(user, item)
    assert u.shape == (1, config.EMBEDDING_DIM)
    assert i.shape == (1, config.EMBEDDING_DIM)
    # L2 정규화 확인
    assert abs(float(u.norm()) - 1.0) < 1e-4


def test_ranking_shape():
    model = RankingDNN()
    x = features.to_tensor([features.ranking_input(
        features.item_feature_vector(1, 50.0, 5.0),
        [0.0] * config.USER_BASE_FEATURE_DIM,
        [5] * config.ACTIVE_CATEGORY_COUNT,
    )])
    assert model(x).shape == (1,)


def test_freq_estimator():
    est = StreamingFrequencyEstimator(num_buckets=1024)
    for step, vid in enumerate(["a", "b", "a", "a", "b"], start=1):
        est.update(vid, step)
    assert 0.0 < est.prob("a") <= 1.0
    assert 0.0 < est.prob("b") <= 1.0


def test_export_load_roundtrip():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        two = TwoTower()
        rank = RankingDNN()
        item_ids = ["v1", "v2"]
        item_emb = two.item_tower(features.to_tensor([
            features.item_feature_vector(0, 10.0, 1.0),
            features.item_feature_vector(1, 20.0, 2.0),
        ]))
        torch.save(two.user_tower.state_dict(), d / "user_tower.pt")
        torch.save(rank.state_dict(), d / "ranking_model.pt")
        torch.save(item_emb, d / "item_embeddings.pt")
        (d / "item_ids.json").write_text(json.dumps(item_ids))
        (d / "meta.json").write_text(json.dumps({
            "category_order": config.DEFAULT_CATEGORIES,
            "embedding_dim": config.EMBEDDING_DIM,
            "tower_hidden_dim": config.TOWER_HIDDEN_DIM,
            "ranking_hidden_dim": config.RANKING_HIDDEN_DIM,
            "user_tower_input_dim": config.USER_TOWER_INPUT_DIM,
            "ranking_input_dim": config.RANKING_INPUT_DIM,
        }))
        rec = TorchRecommender.load(str(d))
        assert rec.available()
        scored = rec.rank(
            [0.0] * config.USER_BASE_FEATURE_DIM,
            [5] * config.ACTIVE_CATEGORY_COUNT,
            [{"video_id": "v1", "category_index": 0, "duration_sec": 10.0, "view_count": 1.0},
             {"video_id": "v2", "category_index": 1, "duration_sec": 20.0, "view_count": 2.0}],
        )
        assert {vid for vid, _ in scored} == {"v1", "v2"}


if __name__ == "__main__":
    test_tower_shapes()
    test_ranking_shape()
    test_freq_estimator()
    test_export_load_roundtrip()
    print("ml smoke tests passed")
