"""Two-Tower 검색 모델 학습(2019, Sampling-Bias-Corrected).

좋아요(user, video)를 양성 쌍으로, in-batch negatives + logQ 보정으로 학습한다.
user tower 입력에는 15차원 카테고리 가중치가 concat된다(서빙과 동일한 features.user_tower_input).

저장물: user_tower.pt(서빙용 state_dict), item_embeddings.pt + item_ids.json(전 아이템 임베딩).
실행(리포지토리 루트에서):
    python -m ml.train_two_tower
"""

import json
import math
import os
from pathlib import Path

import torch
import torch.nn as nn

from video_web_src.backend.recommender import config, features
from video_web_src.backend.recommender.freq import StreamingFrequencyEstimator
from video_web_src.backend.recommender.models import TwoTower

from ml import data_extraction as extract

ARTIFACT_DIR = Path(os.getenv("RECOMMENDER_ARTIFACT_DIR", str(Path(__file__).resolve().parent / "artifacts")))


def _uniform_weights() -> list[int]:
    return [config.WEIGHT_DEFAULT] * config.ACTIVE_CATEGORY_COUNT


def build_training_data():
    conn = extract.get_pg_conn()
    try:
        videos = extract.extract_videos(conn)
        likes = extract.extract_likes(conn)
        weights_by_user = extract.extract_category_weights(conn)
    finally:
        conn.close()

    like_hist = extract.like_category_histograms(videos, likes)

    item_by_id = {}
    for _, v in videos.iterrows():
        item_by_id[v["video_id"]] = features.item_feature_vector(
            int(v["category_index"]), float(v["duration_sec"]), float(v["view_count"])
        )

    pairs = []  # (user_feat, item_feat, video_id)
    for _, row in likes.iterrows():
        uid, vid = row["user_id"], row["video_id"]
        if vid not in item_by_id:
            continue
        base = features.user_base_feature_vector(like_hist.get(uid, [0] * config.ACTIVE_CATEGORY_COUNT))
        weights = weights_by_user.get(uid, _uniform_weights())
        pairs.append((features.user_tower_input(base, weights), item_by_id[vid], vid))
    return videos, item_by_id, pairs


def train(epochs: int = 10, batch_size: int = 256, lr: float = 1e-3):
    videos, item_by_id, pairs = build_training_data()
    if not pairs:
        raise SystemExit("학습할 좋아요 상호작용이 없습니다.")

    model = TwoTower()
    optim = torch.optim.Adam(model.parameters(), lr=lr)
    loss_fn = nn.CrossEntropyLoss()
    freq = StreamingFrequencyEstimator()
    step = 0

    model.train()
    for epoch in range(epochs):
        torch.manual_seed(epoch)
        perm = torch.randperm(len(pairs)).tolist()
        epoch_loss = 0.0
        for start in range(0, len(pairs), batch_size):
            batch = [pairs[i] for i in perm[start:start + batch_size]]
            if len(batch) < 2:
                continue  # in-batch negative가 성립하려면 2개 이상 필요
            user_feats = features.to_tensor([b[0] for b in batch])
            item_feats = features.to_tensor([b[1] for b in batch])
            vids = [b[2] for b in batch]

            for vid in vids:
                step += 1
                freq.update(vid, step)
            log_p = torch.tensor([math.log(max(freq.prob(vid), 1e-12)) for vid in vids])

            user_emb, item_emb = model(user_feats, item_feats)
            logits = (user_emb @ item_emb.T) / config.RETRIEVAL_TEMPERATURE
            logits = logits - log_p.unsqueeze(0)  # logQ 보정: 인기 아이템 패널티
            labels = torch.arange(len(batch))
            loss = loss_fn(logits, labels)

            optim.zero_grad()
            loss.backward()
            optim.step()
            epoch_loss += loss.item()
        print(f"[two-tower] epoch {epoch + 1}/{epochs} loss={epoch_loss:.4f}")

    export_item_embeddings(model, videos, item_by_id)


def export_item_embeddings(model, videos, item_by_id):
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    item_ids = list(item_by_id.keys())
    model.eval()
    with torch.no_grad():
        item_feats = features.to_tensor([item_by_id[vid] for vid in item_ids])
        item_emb = model.item_tower(item_feats)
    torch.save(model.user_tower.state_dict(), ARTIFACT_DIR / "user_tower.pt")
    torch.save(item_emb, ARTIFACT_DIR / "item_embeddings.pt")
    (ARTIFACT_DIR / "item_ids.json").write_text(json.dumps(item_ids), encoding="utf-8")
    print(f"[two-tower] saved user_tower.pt, item_embeddings.pt ({len(item_ids)} items) → {ARTIFACT_DIR}")


if __name__ == "__main__":
    train()
