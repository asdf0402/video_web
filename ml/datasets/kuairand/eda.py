"""KuaiRand-Pure: 원본 6개 CSV 점검 → 피처 엔지니어링 → Two-Tower 학습용 벡터셋 생성.

이 스크립트는 두 가지를 한 번에 한다.

1) **탐색(EDA)** — 원본 6개 CSV를 각각 `df.head()` + `df.info()`로 찍어
   "어떤 컬럼이 어떤 dtype·결측으로 들어있나"를 눈으로 확인한다.
2) **구축(ETL → 피처)** — 그 6개를 합쳐 **Two-Tower 두 타워가 바로 먹는 벡터 데이터셋**을
   만든다. Two-Tower는 (영상 타워, 유저/쿼리 타워) 두 갈래라 최종 산출물도 둘이다:
     - two_tower_video_vector_dataset.csv : 영상 1개 = 1행. item 타워 입력 피처
     - two_tower_user_vector_dataset.csv  : 유저 1명 = 1행. query 타워 입력 피처(zero-seed 홈피드형)

피처 계약은 서빙/학습 공유 코어(`recommender/features.py`, `config.py`)를 그대로 따른다:
  · ID(video/channel)는 **학습 임베딩 인덱스**로 매핑한다(`build_vocabs`) — 모델 안 nn.Embedding이 담당.
  · 영상 수치 = log1p(view) ⊕ log1p(like) ⊕ log1p(duration)  (`features.item_numeric`, 3차원)
  · user_base = 좋아요 카테고리 히스토그램(15, 합=1) ⊕ log1p(총 좋아요)  (16차원)
  · 카테고리 가중치 = 균등(데이터셋에 유저 가중치 없음, 15차원)
  · 시청 시퀀스 = is_click 시청을 최신순으로 50개 패딩(`pad_history`)

라벨/양성 정의: history(시퀀스) = is_click==1, likes(user_base) = is_like==1.

  python -m ml.datasets.kuairand.kuairand_eda --raw ml/datasets/raw --logs standard
  python -m ml.datasets.kuairand.kuairand_eda --logs all --no-inspect
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from video_web_src.backend.recommender import config, features
from ml import data_extraction as extract
from ml.train_two_tower import build_item_index, _user_sequences

from ..common import tag_to_category_index

LOG_COLS = ["user_id", "video_id", "time_ms", "is_click", "is_like", "play_time_ms", "is_rand"]
VIDEO_BASIC_COLS = ["video_id", "author_id", "tag", "video_duration"]
VIDEO_STAT_COLS = ["video_id", "play_cnt", "like_cnt"]


def _find(raw_dir: Path, name: str) -> Path:
    hits = list(raw_dir.rglob(name))
    if not hits:
        raise FileNotFoundError(f"{name} 를 {raw_dir} 아래에서 찾지 못했습니다.")
    return hits[0]


def _peek(title: str, df: pd.DataFrame, n: int = 3) -> None:
    print(f"\n{'='*78}\n# {title}   (shape={df.shape[0]:,}×{df.shape[1]})\n{'='*78}")
    print("--- head() ---")
    with pd.option_context("display.max_columns", None, "display.width", 200):
        print(df.head(n))
    print("--- info() ---")
    df.info(memory_usage="deep")


# ── 1) 탐색: 6개 원본 CSV ────────────────────────────────────────────────────
def inspect_raw(raw_dir: Path) -> None:
    log_files = sorted(raw_dir.rglob("log_*_pure.csv"))
    print(f"\n[원본 6개 CSV 점검]  로그 파일 {len(log_files)}개 발견")
    for f in log_files:
        _peek(f"LOG  {f.name}", pd.read_csv(f, nrows=2000))
    _peek("VIDEO basic  video_features_basic_pure.csv",
          pd.read_csv(_find(raw_dir, "video_features_basic_pure.csv"), nrows=2000))
    _peek("VIDEO stat   video_features_statistic_pure.csv",
          pd.read_csv(_find(raw_dir, "video_features_statistic_pure.csv"), nrows=2000))
    _peek("USER         user_features_pure.csv",
          pd.read_csv(_find(raw_dir, "user_features_pure.csv")))


# ── 2) 원본 → RecData 형태(videos / history / likes) ─────────────────────────
def _read_logs(raw_dir: Path, which: str) -> pd.DataFrame:
    files = sorted(raw_dir.rglob("log_*_pure.csv"))
    if which == "standard":
        files = [f for f in files if "standard" in f.name]
    elif which == "random":
        files = [f for f in files if "random" in f.name]
    print(f"\n[로그 로드] which={which} → {[f.name for f in files]}")
    frames = []
    for f in files:
        head = pd.read_csv(f, nrows=0)
        frames.append(pd.read_csv(f, usecols=[c for c in LOG_COLS if c in head.columns]))
    df = pd.concat(frames, ignore_index=True)
    df["user_id"] = df["user_id"].astype(str)
    df["video_id"] = df["video_id"].astype(str)
    return df


def build_videos(raw_dir: Path) -> pd.DataFrame:
    """basic + statistic → 영상 메타(video_id, channel_id, category, duration, view, like)."""
    b = pd.read_csv(_find(raw_dir, "video_features_basic_pure.csv"), usecols=VIDEO_BASIC_COLS)
    b["video_id"] = b["video_id"].astype(str)
    b["channel_id"] = b["author_id"].fillna(0).astype("int64").astype(str)
    b["category_index"] = b["tag"].map(
        lambda t: tag_to_category_index(str(t).split(",") if pd.notna(t) else None))
    b["duration_sec"] = b["video_duration"].fillna(0) / 1000.0

    s = pd.read_csv(_find(raw_dir, "video_features_statistic_pure.csv"), usecols=VIDEO_STAT_COLS)
    s["video_id"] = s["video_id"].astype(str)
    v = b.merge(s, on="video_id", how="left")
    v["view_count"] = v["play_cnt"].fillna(0).astype("int64")
    v["like_count"] = v["like_cnt"].fillna(0).astype("int64")
    return v[["video_id", "channel_id", "category_index", "duration_sec", "view_count", "like_count"]]


def split_signals(logs: pd.DataFrame):
    """로그 → history(is_click 시청, 시간순) + likes(is_like)."""
    pos = logs[logs["is_click"] == 1].copy()
    pos["watched_at"] = pd.to_datetime(pos["time_ms"], unit="ms", errors="coerce")
    pos["position_sec"] = pos.get("play_time_ms", 0).fillna(0) / 1000.0
    history = pos[["user_id", "video_id", "position_sec", "watched_at"]].reset_index(drop=True)
    likes = logs[logs["is_like"] == 1][["user_id", "video_id"]].drop_duplicates().reset_index(drop=True)
    return history, likes


# ── 3) Two-Tower 벡터 데이터셋 ───────────────────────────────────────────────
def build_video_vectors(videos: pd.DataFrame, item: dict) -> pd.DataFrame:
    """영상 1개 = 1행. item 타워 입력 = (임베딩 인덱스 video/channel/category) ⊕ item_numeric(3)."""
    rows = []
    for _, v in videos.iterrows():
        vid = v["video_id"]
        it = item[vid]
        log_view, log_like, log_dur = it["num"]  # features.item_numeric 결과
        rows.append({
            "video_id": vid, "video_idx": it["v"],
            "channel_id": v["channel_id"], "channel_idx": it["c"],
            "category_index": it["cat"],
            "num_log_view": log_view, "num_log_like": log_like, "num_log_duration": log_dur,
            "raw_view_count": int(v["view_count"]), "raw_like_count": int(v["like_count"]),
            "raw_duration_sec": float(v["duration_sec"]),
        })
    return pd.DataFrame(rows)


def build_user_vectors(history: pd.DataFrame, likes: pd.DataFrame,
                       videos: pd.DataFrame, item: dict) -> pd.DataFrame:
    """유저 1명 = 1행. query 타워 입력(zero-seed 홈피드형):
       user_base(16) ⊕ weights(15, 균등) ⊕ 최신순 시청 시퀀스 인덱스(50 패딩) ⊕ hist_len."""
    like_hist = extract.like_category_histograms(videos, likes)
    user_seq = _user_sequences(history, item)
    weights = config.normalize_weights([config.WEIGHT_DEFAULT] * config.ACTIVE_CATEGORY_COUNT)

    uids = sorted(set(history["user_id"]) | set(likes["user_id"]))
    rows = []
    for uid in uids:
        base = features.user_base_feature_vector(
            like_hist.get(uid, [0] * config.ACTIVE_CATEGORY_COUNT))   # 16차원
        seq = user_seq.get(uid, [])
        recent_idx = [item[v]["v"] for v in reversed(seq)]            # 최신순
        hist_idx, _mask = features.pad_history(recent_idx)           # 50 패딩
        row = {"user_id": uid, "hist_len": min(len(seq), config.MAX_WATCH_HISTORY)}
        row.update({f"ub_{i}": x for i, x in enumerate(base)})
        row.update({f"w_{i}": x for i, x in enumerate(weights)})
        row.update({f"hist_{i}": x for i, x in enumerate(hist_idx)})
        rows.append(row)
    return pd.DataFrame(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="ml/datasets/raw")
    ap.add_argument("--out", default="ml/datasets/kuairand/artifacts")
    ap.add_argument("--logs", choices=["standard", "random", "all"], default="standard",
                    help="학습에 쓸 로그(기본 standard=실제 추천 분포)")
    ap.add_argument("--no-inspect", action="store_true", help="head/info 점검 생략")
    args = ap.parse_args()

    raw_dir, out_dir = Path(args.raw), Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    if not args.no_inspect:
        inspect_raw(raw_dir)

    # 6개 → RecData 형태
    videos = build_videos(raw_dir)
    logs = _read_logs(raw_dir, args.logs)
    history, likes = split_signals(logs)

    # vocab + item 인덱스(피처 계약 공유)
    video_vocab, channel_vocab = extract.build_vocabs(videos)
    item = build_item_index(videos, video_vocab, channel_vocab)

    # 두 타워 벡터셋
    video_vec = build_video_vectors(videos, item)
    user_vec = build_user_vectors(history, likes, videos, item)

    print(f"\n{'='*78}\n# Two-Tower 벡터 데이터셋 요약\n{'='*78}")
    print(f"video_vector : {len(video_vec):,}행 × {video_vec.shape[1]}컬럼  (영상 1개=1행)")
    print(f"user_vector  : {len(user_vec):,}행 × {user_vec.shape[1]}컬럼  (유저 1명=1행)")
    print(f"  user_base={config.USER_BASE_FEATURE_DIM} ⊕ weights={config.CATEGORY_WEIGHT_DIM} "
          f"⊕ hist={config.MAX_WATCH_HISTORY}  (zero-seed 홈피드형)")
    print(f"  vocab: videos={len(video_vocab)} channels={len(channel_vocab)}")
    print(f"  유저당 시청 시퀀스 길이 mean={user_vec['hist_len'].mean():.1f} "
          f"max={int(user_vec['hist_len'].max())}")

    vpath = out_dir / "two_tower_video_vector_dataset.csv"
    upath = out_dir / "two_tower_user_vector_dataset.csv"
    video_vec.to_csv(vpath, index=False)
    user_vec.to_csv(upath, index=False)
    print(f"\n[저장 완료]\n  {vpath}\n  {upath}")


if __name__ == "__main__":
    main()
