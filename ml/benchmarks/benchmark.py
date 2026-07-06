"""공개 데이터셋 벤치마크 — 단일 진입점(로드 → 학습 → 평가).

  python -m ml.benchmarks.benchmark --model two_tower --dataset kuairand
  python -m ml.benchmarks.benchmark --model ranking   --dataset kuairand

앱이 실제 서빙하는 모델(recommender/models.py의 TwoTower·RankingDNN)을 공개 데이터셋에서
오프라인 평가한다. 데이터셋 차이는 data.py의 로더가 표준 포맷으로 흡수하므로, 여기서는
데이터셋과 무관하게 vocab/피처를 만들고 학습·평가한다. 산출물 저장 없이 인메모리로 끝낸다
(벤치마크 목적 = 메트릭 측정이지 배포가 아님).

  --model two_tower : 검색(retrieval). leave-last-out 홀드아웃으로 recall@k / ndcg@k / mrr.
  --model ranking   : 랭킹(weighted LR). 홀드아웃 양성 vs 샘플 음성으로 auc / gauc.
"""

from __future__ import annotations

import argparse
import math
import random
from pathlib import Path

import torch
import torch.nn as nn

from video_web_src.backend.recommender import config, features
from video_web_src.backend.recommender.freq import StreamingFrequencyEstimator
from video_web_src.backend.recommender.models import RankingDNN, TwoTower

from . import data as D

NEG_PER_POS = 4          # 랭킹 학습: 양성당 음성 수
EVAL_NEG_PER_POS = 100   # 랭킹 평가: 홀드아웃 양성당 음성 수
KS = (10, 50, 100)       # 검색 평가 recall/ndcg 컷오프


# ─────────────────────────────────────────────────────────────────────────────
# Two-Tower (검색)
# ─────────────────────────────────────────────────────────────────────────────
def _two_tower_samples(item, user_seq, like_hist, zero_hist):
    """user 시퀀스로 next-item 쌍 생성(zero-seed: 홈 피드와 동일하게 seed 게이팅 off)."""
    samples = []
    for uid, seq in user_seq.items():
        base = D.user_base_vector(like_hist.get(uid, zero_hist))
        for t in range(1, len(seq)):
            hist_idx = [item[v]["v"] for v in reversed(seq[:t])][:config.MAX_WATCH_HISTORY]
            samples.append({"pos": item[seq[t]], "hist": hist_idx, "base": base})
    return samples


def _tt_batch(batch, device, weights_norm):
    n = len(batch)
    pos_v = torch.tensor([s["pos"]["v"] for s in batch])
    pos_c = torch.tensor([s["pos"]["c"] for s in batch])
    pos_cat = torch.tensor([s["pos"]["cat"] for s in batch])
    pos_num = features.to_tensor([s["pos"]["num"] for s in batch])
    zeros_i = torch.zeros(n, dtype=torch.long)
    seed_num = features.to_tensor([[0.0] * config.SEED_NUMERIC_DIM] * n)
    has_seed = features.to_tensor([[0.0]] * n)
    padded = [features.pad_history(s["hist"]) for s in batch]
    hist_idx = torch.tensor([p[0] for p in padded])
    hist_mask = features.to_tensor([p[1] for p in padded])
    base = features.to_tensor([s["base"] for s in batch])
    weights = features.to_tensor([weights_norm] * n)
    tensors = (pos_v, pos_c, pos_cat, pos_num, zeros_i, seed_num, has_seed,
               hist_idx, hist_mask, base, weights)
    return tuple(t.to(device) for t in tensors)


def train_two_tower(item, video_vocab, channel_vocab, category_vocab, train_history, likes, videos,
                    num_categories, weights_norm, zero_hist,
                    epochs, batch_size, lr, device, seed=42):
    user_seq = D.user_sequences(train_history, item)
    like_hist = D.like_category_histograms(videos, likes, category_vocab, num_categories)
    samples = _two_tower_samples(item, user_seq, like_hist, zero_hist)
    if not samples:
        raise SystemExit("[two-tower] 학습 샘플이 없습니다(시퀀스 길이 2+ 유저 필요).")
    print(f"[two-tower] samples={len(samples):,} videos={len(video_vocab):,} "
          f"channels={len(channel_vocab):,} categories={num_categories:,}")

    torch.manual_seed(seed)  # 모델 가중치 초기화 재현성(생성 전에 시드 고정)
    model = TwoTower(len(video_vocab) + 1, len(channel_vocab) + 1,
                     num_categories=num_categories,
                     user_base_dim=num_categories + 1, weight_dim=num_categories).to(device)
    optim = torch.optim.Adam(model.parameters(), lr=lr)
    loss_fn = nn.CrossEntropyLoss()
    freq = StreamingFrequencyEstimator()
    step = 0

    model.train()
    for epoch in range(epochs):
        random.seed(seed + epoch)
        torch.manual_seed(seed + epoch)
        perm = torch.randperm(len(samples)).tolist()
        epoch_loss = 0.0
        for start in range(0, len(samples), batch_size):
            batch = [samples[i] for i in perm[start:start + batch_size]]
            if len(batch) < 2:  # in-batch negative는 배치 2+ 필요
                continue
            (pos_v, pos_c, pos_cat, pos_num, seed_v, seed_num, has_seed,
             hist_idx, hist_mask, base, weights) = _tt_batch(batch, device, weights_norm)
            for b in batch:
                step += 1
                freq.update(b["pos"]["video_id"], step)
            log_p = torch.tensor([math.log(max(freq.prob(b["pos"]["video_id"]), 1e-12))
                                  for b in batch], device=device)
            item_emb = model.embed_items(pos_v, pos_c, pos_cat, pos_num)
            query_emb = model.embed_query(seed_v, seed_v, seed_v, seed_num, has_seed,
                                          hist_idx, hist_mask, base, weights)
            logits = (query_emb @ item_emb.T) / config.RETRIEVAL_TEMPERATURE - log_p.unsqueeze(0)
            loss = loss_fn(logits, torch.arange(len(batch), device=device))
            optim.zero_grad()
            loss.backward()
            optim.step()
            epoch_loss += loss.item()
        print(f"[two-tower] epoch {epoch + 1}/{epochs} loss={epoch_loss:.4f}")
    return model


def evaluate_retrieval(model, item, train_history, test_pos, likes, videos, device,
                       category_vocab, num_categories, weights_norm, zero_hist):
    """홀드아웃 아이템 순위로 recall@k / ndcg@k / mrr. 학습에서 본 아이템은 마스킹."""
    item_ids = list(item.keys())
    row_of = {vid: i for i, vid in enumerate(item_ids)}
    like_hist = D.like_category_histograms(videos, likes, category_vocab, num_categories)
    user_seq = D.user_sequences(train_history, item)

    model.eval()
    with torch.no_grad():
        v = torch.tensor([item[i]["v"] for i in item_ids], device=device)
        c = torch.tensor([item[i]["c"] for i in item_ids], device=device)
        cat = torch.tensor([item[i]["cat"] for i in item_ids], device=device)
        num = features.to_tensor([item[i]["num"] for i in item_ids]).to(device)
        item_emb = model.embed_items(v, c, cat, num)  # (I, D)

    rows, seen_rows, target_rows = [], [], []
    for uid, pos_vid in test_pos.items():
        if pos_vid not in row_of:
            continue
        seq = user_seq.get(uid, [])
        hist_idx = [item[x]["v"] for x in reversed(seq)][:config.MAX_WATCH_HISTORY]
        base = D.user_base_vector(like_hist.get(uid, zero_hist))
        rows.append((hist_idx, base))
        seen_rows.append([row_of[x] for x in seq if x in row_of])
        target_rows.append(row_of[pos_vid])
    if not rows:
        return {"users": 0}

    q = _query_embeddings(model, rows, device, weights_norm)  # (U, D)
    scores = q @ item_emb.T                      # (U, I)
    for i, seen in enumerate(seen_rows):
        if seen:
            scores[i, seen] = float("-inf")

    targets = torch.tensor(target_rows, device=device)
    target_scores = scores[torch.arange(len(targets), device=device), targets].unsqueeze(1)
    ranks = (scores > target_scores).sum(dim=1) + 1  # 홀드아웃 아이템의 1-based 순위

    res = {"users": len(rows)}
    for k in KS:
        res[f"recall@{k}"] = round((ranks <= k).float().mean().item(), 4)
        ndcg = torch.where(ranks <= k, 1.0 / torch.log2(ranks.float() + 1), torch.zeros_like(ranks, dtype=torch.float))
        res[f"ndcg@{k}"] = round(ndcg.mean().item(), 4)
    res["mrr"] = round((1.0 / ranks.float()).mean().item(), 4)
    return res


def _query_embeddings(model, rows, device, weights_norm, batch_size=512):
    """rows: list[(hist_idx, base)] → (N, EMBEDDING_DIM). zero-seed query."""
    out = []
    model.eval()
    with torch.no_grad():
        for s in range(0, len(rows), batch_size):
            chunk = rows[s:s + batch_size]
            n = len(chunk)
            zeros_i = torch.zeros(n, dtype=torch.long, device=device)
            seed_num = features.to_tensor([[0.0] * config.SEED_NUMERIC_DIM] * n).to(device)
            has_seed = features.to_tensor([[0.0]] * n).to(device)
            padded = [features.pad_history(h) for h, _ in chunk]
            hist_idx = torch.tensor([p[0] for p in padded], device=device)
            hist_mask = features.to_tensor([p[1] for p in padded]).to(device)
            base = features.to_tensor([b for _, b in chunk]).to(device)
            weights = features.to_tensor([weights_norm] * n).to(device)
            q = model.embed_query(zeros_i, zeros_i, zeros_i, seed_num, has_seed,
                                  hist_idx, hist_mask, base, weights)
            out.append(q)
    return torch.cat(out, dim=0) if out else torch.empty(0, device=device)


# ─────────────────────────────────────────────────────────────────────────────
# Ranking DNN
# ─────────────────────────────────────────────────────────────────────────────
def _ranking_samples(item, user_seq, train_history, like_hist, zero_hist, rng):
    """양성=시청(weight 1+log1p(position_sec)), 음성=미시청 랜덤(weight 1)."""
    ready = list(item.keys())
    samples = []
    for row in train_history.itertuples(index=False):
        uid, vid = str(row.user_id), str(row.video_id)
        if vid not in item:
            continue
        base = D.user_base_vector(like_hist.get(uid, zero_hist))
        seq = user_seq.get(uid, [])
        hist_idx = [item[v]["v"] for v in reversed(seq)][:config.MAX_WATCH_HISTORY]
        watched = set(seq)
        samples.append({"item": item[vid], "hist": hist_idx, "base": base, "label": 1.0,
                        "weight": 1.0 + math.log1p(max(float(row.position_sec), 0.0))})
        if len(ready) <= 1:
            continue
        for _ in range(NEG_PER_POS):
            nvid = rng.choice(ready)
            if nvid in watched or nvid == vid:
                continue
            samples.append({"item": item[nvid], "hist": hist_idx, "base": base,
                            "label": 0.0, "weight": 1.0})
    return samples


def _rk_batch(batch, device, weights_norm):
    n = len(batch)
    cand_v = torch.tensor([s["item"]["v"] for s in batch])
    cand_c = torch.tensor([s["item"]["c"] for s in batch])
    cand_cat = torch.tensor([s["item"]["cat"] for s in batch])
    cand_num = features.to_tensor([s["item"]["num"] for s in batch])
    padded = [features.pad_history(s["hist"]) for s in batch]
    hist_idx = torch.tensor([p[0] for p in padded])
    hist_mask = features.to_tensor([p[1] for p in padded])
    base = features.to_tensor([s["base"] for s in batch])
    weights = features.to_tensor([weights_norm] * n)
    labels = features.to_tensor([[s["label"]] for s in batch]).squeeze(-1)
    sample_w = features.to_tensor([[s["weight"]] for s in batch]).squeeze(-1)
    tensors = (cand_v, cand_c, cand_cat, cand_num, hist_idx, hist_mask, base, weights, labels, sample_w)
    return tuple(t.to(device) for t in tensors)


def train_ranking(item, video_vocab, channel_vocab, category_vocab, train_history, likes, videos,
                  num_categories, weights_norm, zero_hist,
                  epochs, batch_size, lr, device, seed=42):
    user_seq = D.user_sequences(train_history, item)
    like_hist = D.like_category_histograms(videos, likes, category_vocab, num_categories)
    samples = _ranking_samples(item, user_seq, train_history, like_hist, zero_hist, random.Random(seed))
    if not samples:
        raise SystemExit("[ranking] 학습 샘플이 없습니다.")
    print(f"[ranking] samples={len(samples):,} (neg_per_pos={NEG_PER_POS}) categories={num_categories:,}")

    torch.manual_seed(seed)  # 모델 가중치 초기화 재현성(생성 전에 시드 고정)
    model = RankingDNN(len(video_vocab) + 1, len(channel_vocab) + 1,
                       num_categories=num_categories,
                       user_base_dim=num_categories + 1, weight_dim=num_categories).to(device)
    optim = torch.optim.Adam(model.parameters(), lr=lr)
    loss_fn = nn.BCEWithLogitsLoss(reduction="none")

    model.train()
    for epoch in range(epochs):
        random.seed(seed + epoch)
        torch.manual_seed(seed + epoch)
        perm = torch.randperm(len(samples)).tolist()
        epoch_loss = 0.0
        for start in range(0, len(samples), batch_size):
            batch = [samples[i] for i in perm[start:start + batch_size]]
            (cand_v, cand_c, cand_cat, cand_num, hist_idx, hist_mask,
             base, weights, labels, sample_w) = _rk_batch(batch, device, weights_norm)
            logits = model(cand_v, cand_c, cand_cat, cand_num, hist_idx, hist_mask, base, weights)
            loss = (loss_fn(logits, labels) * sample_w).mean()
            optim.zero_grad()
            loss.backward()
            optim.step()
            epoch_loss += loss.item()
        print(f"[ranking] epoch {epoch + 1}/{epochs} loss={epoch_loss:.4f}")
    return model


def _auc(labels, scores):
    """Mann–Whitney U 기반 AUC. 양성/음성 한쪽이라도 없으면 None."""
    pairs = sorted(zip(scores, labels))
    pos = sum(labels)
    neg = len(labels) - pos
    if pos == 0 or neg == 0:
        return None
    rank_sum, i, n = 0.0, 0, len(pairs)
    while i < n:
        j = i
        while j < n and pairs[j][0] == pairs[i][0]:
            j += 1
        avg_rank = (i + 1 + j) / 2.0  # 동점 평균 순위(1-based)
        for k in range(i, j):
            if pairs[k][1] == 1:
                rank_sum += avg_rank
        i = j
    return (rank_sum - pos * (pos + 1) / 2.0) / (pos * neg)


def evaluate_ranking(model, item, train_history, test_pos, likes, videos, device,
                     category_vocab, num_categories, weights_norm, zero_hist, seed=42):
    """홀드아웃 양성 1 vs 미시청 음성 N을 스코어 → 전역 AUC + GAUC."""
    rng = random.Random(seed)
    item_ids = list(item.keys())
    like_hist = D.like_category_histograms(videos, likes, category_vocab, num_categories)
    user_seq = D.user_sequences(train_history, item)

    samples = []  # (uid, cand_vid, label)
    for uid, pos_vid in test_pos.items():
        if pos_vid not in item:
            continue
        watched = set(user_seq.get(uid, []))
        samples.append((uid, pos_vid, 1))
        drawn = guard = 0
        while drawn < EVAL_NEG_PER_POS and guard < EVAL_NEG_PER_POS * 20:
            guard += 1
            nvid = rng.choice(item_ids)
            if nvid in watched or nvid == pos_vid:
                continue
            samples.append((uid, nvid, 0))
            drawn += 1
    if not samples:
        return {"users": 0}

    scores = []
    model.eval()
    with torch.no_grad():
        for s in range(0, len(samples), 1024):
            chunk = samples[s:s + 1024]
            cand_v = torch.tensor([item[v]["v"] for _, v, _ in chunk], device=device)
            cand_c = torch.tensor([item[v]["c"] for _, v, _ in chunk], device=device)
            cand_cat = torch.tensor([item[v]["cat"] for _, v, _ in chunk], device=device)
            cand_num = features.to_tensor([item[v]["num"] for _, v, _ in chunk]).to(device)
            hist_l, base_l = [], []
            for uid, _, _ in chunk:
                seq = user_seq.get(uid, [])
                hist_l.append([item[x]["v"] for x in reversed(seq)][:config.MAX_WATCH_HISTORY])
                base_l.append(D.user_base_vector(like_hist.get(uid, zero_hist)))
            padded = [features.pad_history(h) for h in hist_l]
            hist_idx = torch.tensor([p[0] for p in padded], device=device)
            hist_mask = features.to_tensor([p[1] for p in padded]).to(device)
            base_t = features.to_tensor(base_l).to(device)
            w_t = features.to_tensor([weights_norm] * len(chunk)).to(device)
            logits = model(cand_v, cand_c, cand_cat, cand_num, hist_idx, hist_mask, base_t, w_t)
            scores.extend(logits.tolist())

    labels = [lbl for _, _, lbl in samples]
    global_auc = _auc(labels, scores)

    by_user: dict[str, list[tuple[int, float]]] = {}
    for (uid, _, lbl), sc in zip(samples, scores):
        by_user.setdefault(uid, []).append((lbl, sc))
    num = den = 0.0
    for lst in by_user.values():
        a = _auc([l for l, _ in lst], [s for _, s in lst])
        if a is None:
            continue
        w = sum(l for l, _ in lst)
        num += w * a
        den += w
    gauc = num / den if den else None

    return {
        "users": len(by_user),
        "neg_per_pos": EVAL_NEG_PER_POS,
        "auc": round(global_auc, 4) if global_auc is not None else None,
        "gauc": round(gauc, 4) if gauc is not None else None,
    }


# ─────────────────────────────────────────────────────────────────────────────
# 진입점
# ─────────────────────────────────────────────────────────────────────────────
def main() -> None:
    ap = argparse.ArgumentParser(description="공개 데이터셋 추천 벤치마크(로드→학습→평가)")
    ap.add_argument("--model", required=True, choices=["two_tower", "ranking"])
    ap.add_argument("--dataset", required=True, choices=list(D.LOADERS))
    ap.add_argument("--epochs", type=int, default=None, help="기본: two_tower=10, ranking=20")
    ap.add_argument("--batch-size", type=int, default=256)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--sample", type=int, default=None, help="로그 행 수 캡(빠른 스모크용)")
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    args = ap.parse_args()

    epochs = args.epochs if args.epochs is not None else (10 if args.model == "two_tower" else 20)
    device = torch.device(args.device)
    raw_dir = Path(__file__).resolve().parent / args.dataset / "raw"
    print(f"===== benchmark: model={args.model} dataset={args.dataset} device={device} =====")

    videos, history, likes = D.load_dataset(args.dataset, raw_dir, args.sample)
    train_history, test_pos = D.leave_last_out_split(history)
    print(f"[data] videos={len(videos):,} history={len(history):,} likes={len(likes):,} "
          f"test_users={len(test_pos):,}")

    video_vocab, channel_vocab, category_vocab = D.build_vocabs(videos)
    item = D.build_item_index(videos, video_vocab, channel_vocab, category_vocab)
    # 카테고리 종수(K) = vocab + 1(0=unknown). 임베딩 테이블·히스토그램·weights 차원의 단일 소스.
    K = len(category_vocab) + 1
    weights_norm = D.neutral_weights(K)
    zero_hist = D.zero_hist(K)

    if args.model == "two_tower":
        model = train_two_tower(item, video_vocab, channel_vocab, category_vocab, train_history,
                                likes, videos, K, weights_norm, zero_hist,
                                epochs, args.batch_size, args.lr, device)
        metrics = evaluate_retrieval(model, item, train_history, test_pos, likes, videos, device,
                                     category_vocab, K, weights_norm, zero_hist)
    else:
        model = train_ranking(item, video_vocab, channel_vocab, category_vocab, train_history,
                              likes, videos, K, weights_norm, zero_hist,
                              epochs, args.batch_size, args.lr, device)
        metrics = evaluate_ranking(model, item, train_history, test_pos, likes, videos, device,
                                   category_vocab, K, weights_norm, zero_hist)

    print(f"\n===== 결과 ({args.model} / {args.dataset}) =====")
    for k, v in metrics.items():
        print(f"  {k:<14} {v}")


if __name__ == "__main__":
    main()
