"""오프라인 평가 — 검색(Two-Tower)·랭킹(DNN) 정식 지표.

leave-last-out 분할 기준:
  - 검색: 각 테스트 유저의 query 임베딩(zero-seed, history=학습 시퀀스)으로 전체 아이템을
    스코어링 → 홀드아웃 아이템의 순위로 Recall@K / NDCG@K. 학습에서 본 아이템은 마스킹.
  - 랭킹: (홀드아웃 양성 1) vs (유저가 학습에서 안 본 영상에서 샘플한 음성 N)을 RankingDNN으로
    스코어 → 전역 AUC + GAUC(유저별 AUC를 양성 수로 가중 평균).
"""

from __future__ import annotations

import math
import random

import torch

from video_web_src.backend.recommender import config, features

from ml.train_two_tower import _user_sequences
from .train import _uniform_weights, _user_feats_fn


def _query_embeddings(model, rows, batch_size=512):
    """rows: list[(hist_idx_list, base, weights_norm)] → (N, EMBEDDING_DIM) 텐서."""
    out = []
    model.eval()
    with torch.no_grad():
        for s in range(0, len(rows), batch_size):
            chunk = rows[s:s + batch_size]
            n = len(chunk)
            zeros_i = torch.zeros(n, dtype=torch.long)
            seed_num = features.to_tensor([[0.0] * config.SEED_NUMERIC_DIM] * n)
            has_seed = features.to_tensor([[0.0]] * n)
            padded = [features.pad_history(h) for h, _, _ in chunk]
            hist_idx = torch.tensor([p[0] for p in padded])
            hist_mask = features.to_tensor([p[1] for p in padded])
            base = features.to_tensor([b for _, b, _ in chunk])
            weights = features.to_tensor([w for _, _, w in chunk])
            q = model.embed_query(zeros_i, zeros_i, zeros_i, seed_num, has_seed,
                                  hist_idx, hist_mask, base, weights)
            out.append(q)
    return torch.cat(out, dim=0) if out else torch.empty(0)


def evaluate_retrieval(model, item, videos, train_history, test_pos, likes,
                       weights_by_user, ks=(10, 50, 100), filter_seen=True):
    item_ids = list(item.keys())
    row_of = {vid: i for i, vid in enumerate(item_ids)}
    user_feats = _user_feats_fn(videos, likes, weights_by_user)
    user_seq = _user_sequences(train_history, item)

    model.eval()
    with torch.no_grad():
        v = torch.tensor([item[i]["v"] for i in item_ids])
        c = torch.tensor([item[i]["c"] for i in item_ids])
        cat = torch.tensor([item[i]["cat"] for i in item_ids])
        num = features.to_tensor([item[i]["num"] for i in item_ids])
        item_emb = model.embed_items(v, c, cat, num)  # (I, D)

    eval_users, rows, seen_rows, target_rows = [], [], [], []
    for uid, pos_vid in test_pos.items():
        if pos_vid not in row_of:
            continue
        seq = user_seq.get(uid, [])
        hist_idx = [item[x]["v"] for x in reversed(seq)][:config.MAX_WATCH_HISTORY]
        base, w = user_feats(uid)
        eval_users.append(uid)
        rows.append((hist_idx, base, w))
        seen_rows.append([row_of[x] for x in seq if x in row_of])
        target_rows.append(row_of[pos_vid])
    if not eval_users:
        return {"users": 0}

    q = _query_embeddings(model, rows)            # (U, D)
    scores = q @ item_emb.T                        # (U, I)
    if filter_seen:
        for i, seen in enumerate(seen_rows):
            if seen:
                scores[i, seen] = float("-inf")

    targets = torch.tensor(target_rows)
    target_scores = scores[torch.arange(len(targets)), targets].unsqueeze(1)
    ranks = (scores > target_scores).sum(dim=1) + 1  # 1-based rank of held-out item

    res = {"users": len(eval_users)}
    for k in ks:
        hit = (ranks <= k).float()
        res[f"recall@{k}"] = round(hit.mean().item(), 4)
        ndcg = torch.where(ranks <= k, 1.0 / torch.log2(ranks.float() + 1), torch.zeros_like(hit))
        res[f"ndcg@{k}"] = round(ndcg.mean().item(), 4)
    res["mrr"] = round((1.0 / ranks.float()).mean().item(), 4)
    return res


def _auc(labels, scores):
    """Mann–Whitney U 기반 AUC. 양성/음성 한쪽이라도 없으면 None."""
    pairs = sorted(zip(scores, labels))
    pos = sum(labels)
    neg = len(labels) - pos
    if pos == 0 or neg == 0:
        return None
    rank_sum, i = 0.0, 0
    n = len(pairs)
    while i < n:
        j = i
        while j < n and pairs[j][0] == pairs[i][0]:
            j += 1
        avg_rank = (i + 1 + j) / 2.0  # 1-based 평균 순위(동점 처리)
        for k in range(i, j):
            if pairs[k][1] == 1:
                rank_sum += avg_rank
        i = j
    return (rank_sum - pos * (pos + 1) / 2.0) / (pos * neg)


def evaluate_ranking(model, item, videos, train_history, test_pos, likes,
                     weights_by_user, neg_per_pos=100, seed=0):
    rng = random.Random(seed)
    item_ids = list(item.keys())
    user_feats = _user_feats_fn(videos, likes, weights_by_user)
    user_seq = _user_sequences(train_history, item)

    samples = []  # (uid, cand_vid, label)
    for uid, pos_vid in test_pos.items():
        if pos_vid not in item:
            continue
        watched = set(user_seq.get(uid, []))
        samples.append((uid, pos_vid, 1))
        drawn = 0
        guard = 0
        while drawn < neg_per_pos and guard < neg_per_pos * 20:
            guard += 1
            nvid = rng.choice(item_ids)
            if nvid in watched or nvid == pos_vid:
                continue
            samples.append((uid, nvid, 0))
            drawn += 1
    if not samples:
        return {"users": 0}

    # 배치 스코어링.
    model.eval()
    scores = []
    with torch.no_grad():
        for s in range(0, len(samples), 1024):
            chunk = samples[s:s + 1024]
            cand_v = torch.tensor([item[v]["v"] for _, v, _ in chunk])
            cand_c = torch.tensor([item[v]["c"] for _, v, _ in chunk])
            cand_cat = torch.tensor([item[v]["cat"] for _, v, _ in chunk])
            cand_num = features.to_tensor([item[v]["num"] for _, v, _ in chunk])
            hist_idx_l, base_l, w_l = [], [], []
            for uid, _, _ in chunk:
                seq = user_seq.get(uid, [])
                hist_idx_l.append([item[x]["v"] for x in reversed(seq)][:config.MAX_WATCH_HISTORY])
                base, w = user_feats(uid)
                base_l.append(base)
                w_l.append(w)
            padded = [features.pad_history(h) for h in hist_idx_l]
            hist_idx = torch.tensor([p[0] for p in padded])
            hist_mask = features.to_tensor([p[1] for p in padded])
            base_t = features.to_tensor(base_l)
            w_t = features.to_tensor(w_l)
            logits = model(cand_v, cand_c, cand_cat, cand_num, hist_idx, hist_mask, base_t, w_t)
            scores.extend(logits.tolist())

    labels = [lbl for _, _, lbl in samples]
    global_auc = _auc(labels, scores)

    # GAUC: 유저별 AUC를 양성 수로 가중.
    by_user: dict[str, list[tuple[int, float]]] = {}
    for (uid, _, lbl), sc in zip(samples, scores):
        by_user.setdefault(uid, []).append((lbl, sc))
    num, den = 0.0, 0.0
    for uid, lst in by_user.items():
        a = _auc([l for l, _ in lst], [s for _, s in lst])
        if a is None:
            continue
        w = sum(l for l, _ in lst)
        num += w * a
        den += w
    gauc = num / den if den else None

    return {
        "users": len(by_user),
        "neg_per_pos": neg_per_pos,
        "auc": round(global_auc, 4) if global_auc is not None else None,
        "gauc": round(gauc, 4) if gauc is not None else None,
    }
