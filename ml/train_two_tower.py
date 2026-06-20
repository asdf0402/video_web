"""Two-Tower 검색 모델 학습(2019, Sampling-Bias-Corrected).

쿼리 타워(2019 그림)는 seed 영상 피처 ⊕ 유저 past-watch 시퀀스 ⊕ user_base ⊕ 카테고리
가중치를 입력으로 받는다. 학습 쌍은 두 종류:
  1) 시청 시퀀스의 next-item: seed=직전 시청, positive=다음 시청 (일부는 seed dropout으로
     zero-seed 학습 → 홈 피드의 seed 없는 경로도 동작).
  2) 좋아요: seed 없음(zero-seed), positive=좋아요한 영상, history=유저 시청 시퀀스.
in-batch negatives + logQ 보정 + CrossEntropy로 학습한다. video/channel/category 임베딩은
query/item 타워가 공유한다.

저장물: two_tower.pt(TwoTower state_dict), item_embeddings.pt + item_ids.json(전 아이템 임베딩),
video_vocab.json, channel_vocab.json. 실행(리포지토리 루트에서):
    python -m ml.train_two_tower
"""

import json
import math
import os
import random
from pathlib import Path

import torch
import torch.nn as nn

from video_web_src.backend.recommender import config, features
from video_web_src.backend.recommender.freq import StreamingFrequencyEstimator
from video_web_src.backend.recommender.models import TwoTower

from ml import data_extraction as extract

ARTIFACT_DIR = Path(os.getenv("RECOMMENDER_ARTIFACT_DIR", str(Path(__file__).resolve().parent / "artifacts")))

# next-item 쌍에서 seed를 zero로 떨어뜨리는 비율(홈 피드 zero-seed 경로 학습).
SEED_DROPOUT = 0.5


def _uniform_weights() -> list[int]:
    return [config.WEIGHT_DEFAULT] * config.ACTIVE_CATEGORY_COUNT


def build_item_index(videos, video_vocab, channel_vocab) -> dict[str, dict]:
    """video_id → 임베딩 인덱스 + 수치 피처(아이템/시드 공용)."""
    item: dict[str, dict] = {}
    for _, v in videos.iterrows():
        vid = v["video_id"]
        item[vid] = {
            "v": video_vocab.get(vid, 0),
            "c": channel_vocab.get(v["channel_id"], 0),
            "cat": int(v["category_index"]),
            "num": features.item_numeric(float(v["view_count"]), float(v["like_count"]), float(v["duration_sec"])),
            "seed_num": features.seed_numeric(float(v["view_count"]), float(v["like_count"])),
        }
    return item


def _user_sequences(history, item) -> dict[str, list[str]]:
    """user_id → 시청한 video_id 목록(시간 오름차순, vocab에 있는 것만)."""
    user_seq: dict[str, list[str]] = {}
    if history.empty:
        return user_seq
    history = history.sort_values("watched_at")
    for uid, grp in history.groupby("user_id"):
        seq = [vid for vid in grp["video_id"].tolist() if vid in item]
        if seq:
            user_seq[uid] = seq
    return user_seq


def _make_sample(item, pos_vid, seed_vid, hist_idx, base, weights_norm) -> dict:
    p = item[pos_vid]
    if seed_vid is not None:
        s = item[seed_vid]
        seed = (s["v"], s["c"], s["cat"], s["seed_num"], 1.0)
    else:
        seed = (0, 0, 0, [0.0] * config.SEED_NUMERIC_DIM, 0.0)
    return {
        "pos": (p["v"], p["c"], p["cat"], p["num"]),
        "seed": seed,
        "hist": hist_idx,
        "base": base,
        "w": weights_norm,
        "video_id": pos_vid,
    }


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

    def user_feats(uid):
        base = features.user_base_feature_vector(like_hist.get(uid, [0] * config.ACTIVE_CATEGORY_COUNT))
        weights_norm = config.normalize_weights(weights_by_user.get(uid, _uniform_weights()))
        return base, weights_norm

    samples: list[dict] = []
    # (1) 시청 시퀀스 next-item 쌍 (seed=직전 시청, 일부 zero-seed).
    for uid, seq in user_seq.items():
        base, weights_norm = user_feats(uid)
        for t in range(1, len(seq)):
            past = seq[:t]
            hist_idx = [item[v]["v"] for v in reversed(past)][:config.MAX_WATCH_HISTORY]
            seed_vid = None if random.random() < SEED_DROPOUT else past[-1]
            samples.append(_make_sample(item, seq[t], seed_vid, hist_idx, base, weights_norm))

    # (2) 좋아요 쌍 (zero-seed, history=유저 시청 시퀀스).
    for _, row in likes.iterrows():
        uid, vid = row["user_id"], row["video_id"]
        if vid not in item:
            continue
        base, weights_norm = user_feats(uid)
        seq = user_seq.get(uid, [])
        hist_idx = [item[v]["v"] for v in reversed(seq)][:config.MAX_WATCH_HISTORY]
        samples.append(_make_sample(item, vid, None, hist_idx, base, weights_norm))

    return videos, item, video_vocab, channel_vocab, samples


def _batch_tensors(batch):
    pos_v = torch.tensor([b["pos"][0] for b in batch])
    pos_c = torch.tensor([b["pos"][1] for b in batch])
    pos_cat = torch.tensor([b["pos"][2] for b in batch])
    pos_num = features.to_tensor([b["pos"][3] for b in batch])
    seed_v = torch.tensor([b["seed"][0] for b in batch])
    seed_c = torch.tensor([b["seed"][1] for b in batch])
    seed_cat = torch.tensor([b["seed"][2] for b in batch])
    seed_num = features.to_tensor([b["seed"][3] for b in batch])
    has_seed = features.to_tensor([[b["seed"][4]] for b in batch])
    padded = [features.pad_history(b["hist"]) for b in batch]
    hist_idx = torch.tensor([p[0] for p in padded])
    hist_mask = features.to_tensor([p[1] for p in padded])
    base = features.to_tensor([b["base"] for b in batch])
    weights = features.to_tensor([b["w"] for b in batch])
    return (pos_v, pos_c, pos_cat, pos_num, seed_v, seed_c, seed_cat, seed_num,
            has_seed, hist_idx, hist_mask, base, weights)


def train(epochs: int = 10, batch_size: int = 256, lr: float = 1e-3):
    videos, item, video_vocab, channel_vocab, samples = build_training_data()
    if not samples:
        raise SystemExit("학습할 시청/좋아요 상호작용이 없습니다.")

    num_videos = len(video_vocab) + 1
    num_channels = len(channel_vocab) + 1
    model = TwoTower(num_videos, num_channels)
    optim = torch.optim.Adam(model.parameters(), lr=lr)
    loss_fn = nn.CrossEntropyLoss()
    freq = StreamingFrequencyEstimator()
    step = 0

    model.train()
    for epoch in range(epochs):
        random.seed(epoch)
        torch.manual_seed(epoch)
        perm = torch.randperm(len(samples)).tolist()
        epoch_loss = 0.0
        for start in range(0, len(samples), batch_size):
            batch = [samples[i] for i in perm[start:start + batch_size]]
            if len(batch) < 2:
                continue  # in-batch negative가 성립하려면 2개 이상 필요
            (pos_v, pos_c, pos_cat, pos_num, seed_v, seed_c, seed_cat, seed_num,
             has_seed, hist_idx, hist_mask, base, weights) = _batch_tensors(batch)

            for b in batch:
                step += 1
                freq.update(b["video_id"], step)
            log_p = torch.tensor([math.log(max(freq.prob(b["video_id"]), 1e-12)) for b in batch])

            item_emb = model.embed_items(pos_v, pos_c, pos_cat, pos_num)
            query_emb = model.embed_query(seed_v, seed_c, seed_cat, seed_num, has_seed,
                                          hist_idx, hist_mask, base, weights)
            logits = (query_emb @ item_emb.T) / config.RETRIEVAL_TEMPERATURE
            logits = logits - log_p.unsqueeze(0)  # logQ 보정: 인기 아이템 패널티
            labels = torch.arange(len(batch))
            loss = loss_fn(logits, labels)

            optim.zero_grad()
            loss.backward()
            optim.step()
            epoch_loss += loss.item()
        print(f"[two-tower] epoch {epoch + 1}/{epochs} loss={epoch_loss:.4f}")

    export_artifacts(model, item, video_vocab, channel_vocab)


def export_artifacts(model, item, video_vocab, channel_vocab):
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    item_ids = list(item.keys())
    model.eval()
    with torch.no_grad():
        video_idx = torch.tensor([item[v]["v"] for v in item_ids])
        channel_idx = torch.tensor([item[v]["c"] for v in item_ids])
        cat_idx = torch.tensor([item[v]["cat"] for v in item_ids])
        numeric = features.to_tensor([item[v]["num"] for v in item_ids])
        item_emb = model.embed_items(video_idx, channel_idx, cat_idx, numeric)
    torch.save(model.state_dict(), ARTIFACT_DIR / "two_tower.pt")
    torch.save(item_emb, ARTIFACT_DIR / "item_embeddings.pt")
    (ARTIFACT_DIR / "item_ids.json").write_text(json.dumps(item_ids), encoding="utf-8")
    (ARTIFACT_DIR / "video_vocab.json").write_text(json.dumps(video_vocab), encoding="utf-8")
    (ARTIFACT_DIR / "channel_vocab.json").write_text(json.dumps(channel_vocab), encoding="utf-8")
    print(f"[two-tower] saved two_tower.pt, item_embeddings.pt ({len(item_ids)} items), "
          f"video_vocab.json, channel_vocab.json → {ARTIFACT_DIR}")


if __name__ == "__main__":
    train()
