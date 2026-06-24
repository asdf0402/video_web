"""데이터셋(RecData) 학습 — Two-Tower + Ranking DNN.

기존 앱 학습(`ml/train_two_tower.py`/`ml/train_ranking.py`)의 모델·피처·헬퍼를 그대로
재사용하되, 데이터 출처는 RecData로 바꾸고 **train_history(leave-last-out의 학습 절반)**를
입력으로 받는다(평가 누수 방지). 산출물은 데이터셋별 디렉터리에 기존과 동일 포맷으로 쓴다.
"""

from __future__ import annotations

import json
import math
import random
from pathlib import Path

import pandas as pd
import torch
import torch.nn as nn

from video_web_src.backend.recommender import config, features
from video_web_src.backend.recommender.freq import StreamingFrequencyEstimator
from video_web_src.backend.recommender.models import RankingDNN, TwoTower

from ml import data_extraction as extract
from ml.train_two_tower import (SEED_DROPOUT, _batch_tensors as tt_batch,
                                _make_sample as tt_make_sample, _user_sequences,
                                build_item_index, export_artifacts)
from ml.train_ranking import NEG_PER_POS, _batch_tensors as rk_batch, _make_sample as rk_make_sample


def _uniform_weights() -> list[int]:
    return [config.WEIGHT_DEFAULT] * config.ACTIVE_CATEGORY_COUNT


def build_index(videos: pd.DataFrame):
    video_vocab, channel_vocab = extract.build_vocabs(videos)
    item = build_item_index(videos, video_vocab, channel_vocab)
    return video_vocab, channel_vocab, item


def _user_feats_fn(videos, likes, weights_by_user):
    like_hist = extract.like_category_histograms(videos, likes)

    def user_feats(uid):
        base = features.user_base_feature_vector(like_hist.get(uid, [0] * config.ACTIVE_CATEGORY_COUNT))
        weights_norm = config.normalize_weights(weights_by_user.get(uid, _uniform_weights()))
        return base, weights_norm

    return user_feats


# ───────────────────────── Two-Tower ─────────────────────────

def _two_tower_samples(item, user_seq, likes, user_feats):
    samples: list[dict] = []
    for uid, seq in user_seq.items():
        base, w = user_feats(uid)
        for t in range(1, len(seq)):
            past = seq[:t]
            hist_idx = [item[v]["v"] for v in reversed(past)][:config.MAX_WATCH_HISTORY]
            seed_vid = None if random.random() < SEED_DROPOUT else past[-1]
            samples.append(tt_make_sample(item, seq[t], seed_vid, hist_idx, base, w))
    for _, row in likes.iterrows():
        uid, vid = row["user_id"], row["video_id"]
        if vid not in item:
            continue
        base, w = user_feats(uid)
        seq = user_seq.get(uid, [])
        hist_idx = [item[v]["v"] for v in reversed(seq)][:config.MAX_WATCH_HISTORY]
        samples.append(tt_make_sample(item, vid, None, hist_idx, base, w))
    return samples


def train_two_tower(videos, item, video_vocab, channel_vocab, train_history, likes,
                    weights_by_user, out_dir: Path, epochs: int = 10, batch_size: int = 256,
                    lr: float = 1e-3):
    user_feats = _user_feats_fn(videos, likes, weights_by_user)
    user_seq = _user_sequences(train_history, item)
    samples = _two_tower_samples(item, user_seq, likes, user_feats)
    if not samples:
        raise SystemExit("[two-tower] 학습 샘플이 없습니다.")

    model = TwoTower(len(video_vocab) + 1, len(channel_vocab) + 1)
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
                continue
            (pos_v, pos_c, pos_cat, pos_num, seed_v, seed_c, seed_cat, seed_num,
             has_seed, hist_idx, hist_mask, base, weights) = tt_batch(batch)
            for b in batch:
                step += 1
                freq.update(b["video_id"], step)
            log_p = torch.tensor([math.log(max(freq.prob(b["video_id"]), 1e-12)) for b in batch])
            item_emb = model.embed_items(pos_v, pos_c, pos_cat, pos_num)
            query_emb = model.embed_query(seed_v, seed_c, seed_cat, seed_num, has_seed,
                                          hist_idx, hist_mask, base, weights)
            logits = (query_emb @ item_emb.T) / config.RETRIEVAL_TEMPERATURE - log_p.unsqueeze(0)
            loss = loss_fn(logits, torch.arange(len(batch)))
            optim.zero_grad()
            loss.backward()
            optim.step()
            epoch_loss += loss.item()
        print(f"[two-tower] epoch {epoch + 1}/{epochs} loss={epoch_loss:.4f}")

    # export_artifacts는 모듈 전역 ARTIFACT_DIR을 쓰므로 out_dir로 임시 교체.
    import ml.train_two_tower as ttmod
    saved = ttmod.ARTIFACT_DIR
    ttmod.ARTIFACT_DIR = out_dir
    try:
        export_artifacts(model, item, video_vocab, channel_vocab)
    finally:
        ttmod.ARTIFACT_DIR = saved
    return model


# ───────────────────────── Ranking DNN ─────────────────────────

def _ranking_samples(item, user_seq, train_history, user_feats):
    ready_ids = list(item.keys())
    samples: list[dict] = []
    for _, row in train_history.iterrows():
        uid, vid = row["user_id"], row["video_id"]
        if vid not in item:
            continue
        base, w = user_feats(uid)
        seq = user_seq.get(uid, [])
        hist_idx = [item[v]["v"] for v in reversed(seq)][:config.MAX_WATCH_HISTORY]
        watched = set(seq)
        samples.append(rk_make_sample(item[vid], hist_idx, base, w, label=1.0,
                                      weight=1.0 + math.log1p(float(row["position_sec"]))))
        if len(ready_ids) > 1:
            for _ in range(NEG_PER_POS):
                nvid = random.choice(ready_ids)
                if nvid in watched or nvid == vid:
                    continue
                samples.append(rk_make_sample(item[nvid], hist_idx, base, w, label=0.0, weight=1.0))
    return samples


def train_ranking(videos, item, video_vocab, channel_vocab, train_history, likes,
                  weights_by_user, out_dir: Path, epochs: int = 20, batch_size: int = 256,
                  lr: float = 1e-3):
    user_feats = _user_feats_fn(videos, likes, weights_by_user)
    user_seq = _user_sequences(train_history, item)
    samples = _ranking_samples(item, user_seq, train_history, user_feats)
    if not samples:
        raise SystemExit("[ranking] 학습 샘플이 없습니다.")

    model = RankingDNN(len(video_vocab) + 1, len(channel_vocab) + 1)
    optim = torch.optim.Adam(model.parameters(), lr=lr)
    loss_fn = nn.BCEWithLogitsLoss(reduction="none")

    model.train()
    for epoch in range(epochs):
        random.seed(epoch)
        torch.manual_seed(epoch)
        perm = torch.randperm(len(samples)).tolist()
        epoch_loss = 0.0
        for start in range(0, len(samples), batch_size):
            batch = [samples[i] for i in perm[start:start + batch_size]]
            (cand_v, cand_c, cand_cat, cand_num, hist_idx, hist_mask,
             base, weights, labels, sample_w) = rk_batch(batch)
            logits = model(cand_v, cand_c, cand_cat, cand_num, hist_idx, hist_mask, base, weights)
            loss = (loss_fn(logits, labels) * sample_w).mean()
            optim.zero_grad()
            loss.backward()
            optim.step()
            epoch_loss += loss.item()
        print(f"[ranking] epoch {epoch + 1}/{epochs} loss={epoch_loss:.4f}")

    out_dir.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), out_dir / "ranking_model.pt")
    print(f"[ranking] saved ranking_model.pt → {out_dir}")
    return model


def write_meta(video_vocab, channel_vocab, out_dir: Path):
    meta = {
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
    }
    (out_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
