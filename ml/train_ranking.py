"""랭킹 DNN 학습(2016, Deep Neural Networks for YouTube Recommendations).

2016 논문의 **weighted logistic regression**을 구현한다: positive(시청)는 시청시간으로
가중하고, negative(비시청 임프레션 샘플)는 가중 1로 둔다. `BCEWithLogitsLoss(reduction='none')`
× per-sample weight로 학습한다. 서빙은 score = exp(logit)을 기대 시청시간으로 쓴다.

입력 = 후보 item(임베딩 ⊕ 수치) ⊕ history video_emb 평균 ⊕ user_base ⊕ 15차원 가중치.
video/channel/category 임베딩은 검색과 분리된 **자체** 테이블이지만 vocab(인덱스 매핑)은
two-tower와 공유한다(data_extraction.build_vocabs가 결정적).

저장물: ranking_model.pt. 실행(리포지토리 루트에서):
    python -m ml.train_ranking
"""

import math
import os
import random
from pathlib import Path

import torch
import torch.nn as nn

from video_web_src.backend.recommender import config, features
from video_web_src.backend.recommender.models import RankingDNN

from ml import data_extraction as extract
from ml.train_two_tower import build_item_index, _user_sequences, _uniform_weights

ARTIFACT_DIR = Path(os.getenv("RECOMMENDER_ARTIFACT_DIR", str(Path(__file__).resolve().parent / "artifacts")))

# positive 1개당 샘플링하는 비시청 negative 수.
NEG_PER_POS = 4


def build_training_data():
    conn = extract.get_pg_conn()
    try:
        videos = extract.extract_videos(conn)
        likes = extract.extract_likes(conn)
        weights_by_user = extract.extract_category_weights(conn)
    finally:
        conn.close()
    db = extract.get_mongo_db()
    history = extract.extract_watch_history(db)

    video_vocab, channel_vocab = extract.build_vocabs(videos)
    like_hist = extract.like_category_histograms(videos, likes)
    item = build_item_index(videos, video_vocab, channel_vocab)
    user_seq = _user_sequences(history, item)
    ready_ids = list(item.keys())

    def user_feats(uid):
        base = features.user_base_feature_vector(like_hist.get(uid, [0] * config.ACTIVE_CATEGORY_COUNT))
        weights_norm = config.normalize_weights(weights_by_user.get(uid, _uniform_weights()))
        return base, weights_norm

    samples: list[dict] = []
    for _, row in history.iterrows():
        uid, vid = row["user_id"], row["video_id"]
        if vid not in item:
            continue
        base, weights_norm = user_feats(uid)
        seq = user_seq.get(uid, [])
        hist_idx = [item[v]["v"] for v in reversed(seq)][:config.MAX_WATCH_HISTORY]
        watched = set(seq)

        # positive: 시청 = 라벨 1, 가중치 = 1 + log1p(시청시간).
        samples.append(_make_sample(item[vid], hist_idx, base, weights_norm,
                                    label=1.0, weight=1.0 + math.log1p(float(row["position_sec"]))))
        # negative: 비시청 ready 영상 샘플 = 라벨 0, 가중치 1.
        if len(ready_ids) > 1:
            for _ in range(NEG_PER_POS):
                nvid = random.choice(ready_ids)
                if nvid in watched or nvid == vid:
                    continue
                samples.append(_make_sample(item[nvid], hist_idx, base, weights_norm,
                                            label=0.0, weight=1.0))
    return samples, video_vocab, channel_vocab


def _make_sample(cand, hist_idx, base, weights_norm, label, weight) -> dict:
    return {
        "cand": (cand["v"], cand["c"], cand["cat"], cand["num"]),
        "hist": hist_idx,
        "base": base,
        "w": weights_norm,
        "label": label,
        "weight": weight,
    }


def _batch_tensors(batch):
    cand_v = torch.tensor([b["cand"][0] for b in batch])
    cand_c = torch.tensor([b["cand"][1] for b in batch])
    cand_cat = torch.tensor([b["cand"][2] for b in batch])
    cand_num = features.to_tensor([b["cand"][3] for b in batch])
    padded = [features.pad_history(b["hist"]) for b in batch]
    hist_idx = torch.tensor([p[0] for p in padded])
    hist_mask = features.to_tensor([p[1] for p in padded])
    base = features.to_tensor([b["base"] for b in batch])
    weights = features.to_tensor([b["w"] for b in batch])
    labels = features.to_tensor([b["label"] for b in batch])
    sample_w = features.to_tensor([b["weight"] for b in batch])
    return cand_v, cand_c, cand_cat, cand_num, hist_idx, hist_mask, base, weights, labels, sample_w


def train(epochs: int = 20, batch_size: int = 256, lr: float = 1e-3):
    samples, video_vocab, channel_vocab = build_training_data()
    if not samples:
        raise SystemExit("학습할 시청기록이 없습니다.")

    num_videos = len(video_vocab) + 1
    num_channels = len(channel_vocab) + 1
    model = RankingDNN(num_videos, num_channels)
    optim = torch.optim.Adam(model.parameters(), lr=lr)
    loss_fn = nn.BCEWithLogitsLoss(reduction="none")  # per-sample 가중 위해 reduction 없음

    model.train()
    for epoch in range(epochs):
        random.seed(epoch)
        torch.manual_seed(epoch)
        perm = torch.randperm(len(samples)).tolist()
        epoch_loss = 0.0
        for start in range(0, len(samples), batch_size):
            batch = [samples[i] for i in perm[start:start + batch_size]]
            (cand_v, cand_c, cand_cat, cand_num, hist_idx, hist_mask,
             base, weights, labels, sample_w) = _batch_tensors(batch)
            logits = model(cand_v, cand_c, cand_cat, cand_num, hist_idx, hist_mask, base, weights)
            loss = (loss_fn(logits, labels) * sample_w).mean()  # weighted LR
            optim.zero_grad()
            loss.backward()
            optim.step()
            epoch_loss += loss.item()
        print(f"[ranking] epoch {epoch + 1}/{epochs} loss={epoch_loss:.4f}")

    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), ARTIFACT_DIR / "ranking_model.pt")
    print(f"[ranking] saved ranking_model.pt → {ARTIFACT_DIR}")


if __name__ == "__main__":
    train()
