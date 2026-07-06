"""공개 데이터셋 로딩 + 학습/평가 공통 헬퍼.

데이터셋마다 원본 컬럼·파일 구조·"긍정 상호작용" 정의가 전부 다르다. 그 차이를 데이터셋별
`load_*()` 함수 한곳에 가두고, **표준 컬럼의 DataFrame**(videos/history/likes)을 반환한다.
그러면 benchmark.py의 학습/평가 코드는 데이터셋과 무관하게 동작한다(`if dataset == ...` 분기 없음).

표준 스키마:
  - videos:  video_id, channel_id, category, duration_sec, view_count, like_count
  - history: user_id, video_id, position_sec, watched_at   (시청 시퀀스/랭킹 라벨의 원천)
  - likes:   user_id, video_id                              (좋아요 쌍 + user_base 히스토그램)

모든 ID는 **문자열**로 정규화한다. `category`는 데이터셋 고유 태그 토큰을 그대로 싣고
(앱의 한국어 카테고리 의미와는 무관, 오프라인 벤치마크용 원시 태그), build_vocabs가 결정적
vocab으로 인덱싱해 그 종수(KuaiRand ≈ 43)만큼 임베딩한다 — 15슬롯 modulo 해싱은 쓰지 않는다.
user_base 히스토그램/weights 차원도 같은 카테고리 종수에 맞춘다.
모델/피처 정의는 앱과 동일한 recommender.* 를 그대로 재사용한다(차원만 인자로 덮어쓴다).
"""

from __future__ import annotations

import math
from pathlib import Path

import pandas as pd

from video_web_src.backend.recommender import config, features

from .eda import _read_csv  # C 파서 → python 엔진 폴백 재사용

UNKNOWN_CATEGORY = "unknown"  # 결측/파싱불가 태그 토큰(vocab 0 = unknown/pad에 매핑)


def first_category_token(tag) -> str:
    """데이터셋 태그(정수 또는 콤마 구분 문자열) → 네이티브 카테고리 토큰(문자열).

    콤마 구분이면 첫 값만 쓴다(영상당 대표 카테고리 1개). modulo 해싱 없이 원시 토큰을
    그대로 두고, build_vocabs가 결정적 vocab으로 인덱싱한다. 결측/공백은 UNKNOWN으로.
    """
    if tag is None or (isinstance(tag, float) and pd.isna(tag)):
        return UNKNOWN_CATEGORY
    first = str(tag).split(",")[0].strip()
    return first or UNKNOWN_CATEGORY


def neutral_weights(num_categories: int) -> list[float]:
    """벤치마크엔 유저 슬라이더가 없으므로 균등(중립) 가중치(길이=num_categories, 0~1 정규화)."""
    return config.normalize_weights([config.WEIGHT_DEFAULT] * num_categories)


def zero_hist(num_categories: int) -> list[int]:
    """좋아요 없는 유저용 0 히스토그램(길이=num_categories)."""
    return [0] * num_categories


# ─────────────────────────────────────────────────────────────────────────────
# 데이터셋별 로더
# ─────────────────────────────────────────────────────────────────────────────
def _find(raw_dir: Path, name: str) -> Path | None:
    hits = sorted(raw_dir.rglob(name))
    return hits[0] if hits else None


def load_kuairand(raw_dir: Path, sample: int | None = None) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """KuaiRand-Pure → (videos, history, likes).

    history(시퀀스/랭킹 양성) = is_click==1, position_sec = play_time_ms/1000.
    likes = is_like==1 (KuaiRand는 명시적 좋아요 신호가 있다).
    videos = video_features_basic(채널/태그/길이) + _statistic(play_cnt/like_cnt) merge.
    sample: 지정 시 합친 로그를 앞에서부터 그만큼만 사용(빠른 스모크용).
    """
    log_files = sorted(raw_dir.rglob("log_*_pure.csv"))
    if not log_files:
        raise FileNotFoundError(f"log_*_pure.csv를 {raw_dir} 아래에서 찾지 못했습니다.")
    want = ["user_id", "video_id", "time_ms", "is_click", "is_like", "play_time_ms"]
    frames = []
    for f in log_files:
        head = pd.read_csv(f, nrows=0)
        cols = [c for c in want if c in head.columns]
        frames.append(pd.read_csv(f, usecols=cols))
    logs = pd.concat(frames, ignore_index=True)
    if sample is not None:
        logs = logs.head(sample)
    logs["user_id"] = logs["user_id"].astype(str)
    logs["video_id"] = logs["video_id"].astype(str)

    videos = _kuairand_videos(raw_dir, logs)

    pos = logs[logs.get("is_click", 0) == 1].copy()
    pos["position_sec"] = pos.get("play_time_ms", pd.Series(0.0, index=pos.index)).fillna(0) / 1000.0
    pos["watched_at"] = pd.to_datetime(pos["time_ms"], unit="ms", errors="coerce")
    history = pos[["user_id", "video_id", "position_sec", "watched_at"]].reset_index(drop=True)

    if "is_like" in logs.columns:
        likes = logs[logs["is_like"] == 1][["user_id", "video_id"]].drop_duplicates().reset_index(drop=True)
    else:
        likes = pd.DataFrame(columns=["user_id", "video_id"])

    return videos, history, likes


def _kuairand_videos(raw_dir: Path, logs: pd.DataFrame) -> pd.DataFrame:
    """로그에 등장한 영상 + basic/statistic 메타. 통계가 없으면 로그에서 집계해 채운다."""
    videos = pd.DataFrame({"video_id": sorted(logs["video_id"].unique())})

    basic = _find(raw_dir, "video_features_basic_pure.csv")
    if basic is not None:
        head = pd.read_csv(basic, nrows=0)
        use = [c for c in ["video_id", "author_id", "tag", "video_duration"] if c in head.columns]
        meta = pd.read_csv(basic, usecols=use)
        meta["video_id"] = meta["video_id"].astype(str)
        if "author_id" in meta:
            meta["channel_id"] = meta["author_id"].fillna(0).astype("int64").astype(str)
        if "tag" in meta:
            meta["category"] = meta["tag"].map(first_category_token)
        if "video_duration" in meta:
            meta["duration_sec"] = meta["video_duration"].fillna(0) / 1000.0
        videos = videos.merge(meta.drop(columns=[c for c in ("author_id", "tag", "video_duration") if c in meta]),
                              on="video_id", how="left")

    stat = _find(raw_dir, "video_features_statistic_pure.csv")
    if stat is not None:
        head = pd.read_csv(stat, nrows=0)
        use = [c for c in ["video_id", "play_cnt", "like_cnt"] if c in head.columns]
        s = pd.read_csv(stat, usecols=use)
        s["video_id"] = s["video_id"].astype(str)
        videos = videos.merge(s, on="video_id", how="left")

    log_views = logs.groupby("video_id").size().rename("log_views")
    log_likes = logs.get("is_like", pd.Series(0, index=logs.index)).groupby(logs["video_id"]).sum().rename("log_likes")
    videos = videos.merge(log_views, on="video_id", how="left").merge(log_likes, on="video_id", how="left")

    videos["channel_id"] = videos.get("channel_id", pd.Series(dtype="object")).fillna("0").astype(str)
    videos["category"] = videos.get("category", pd.Series(dtype="object")).fillna(UNKNOWN_CATEGORY).astype(str)
    videos["duration_sec"] = videos.get("duration_sec", pd.Series(dtype="float")).fillna(0.0)
    pc = videos["play_cnt"] if "play_cnt" in videos else pd.Series(pd.NA, index=videos.index)
    lc = videos["like_cnt"] if "like_cnt" in videos else pd.Series(pd.NA, index=videos.index)
    videos["view_count"] = pc.fillna(videos["log_views"]).fillna(0).astype("int64")
    videos["like_count"] = lc.fillna(videos["log_likes"]).fillna(0).astype("int64")
    return videos[["video_id", "channel_id", "category", "duration_sec", "view_count", "like_count"]]


def _stub_loader(name: str):
    def _loader(raw_dir: Path, sample: int | None = None):
        raise NotImplementedError(
            f"'{name}' 로더는 아직 구현되지 않았습니다. 현재는 kuairand만 지원합니다."
        )
    return _loader


LOADERS = {
    "kuairand": load_kuairand,
    "kuairec": _stub_loader("kuairec"),
    "mind": _stub_loader("mind"),
    "mts_kion": _stub_loader("mts_kion"),
}


def load_dataset(name: str, raw_dir: Path, sample: int | None = None):
    if name not in LOADERS:
        raise ValueError(f"알 수 없는 데이터셋: {name}")
    return LOADERS[name](raw_dir, sample)


# ─────────────────────────────────────────────────────────────────────────────
# 공통 헬퍼 (데이터셋 무관)
# ─────────────────────────────────────────────────────────────────────────────
def build_vocabs(videos: pd.DataFrame) -> tuple[dict[str, int], dict[str, int], dict[str, int]]:
    """정렬된 ID/카테고리 토큰을 1-base 인덱스로(0=pad/unknown). 결정적이라 재실행해도 동일.

    반환: (video_vocab, channel_vocab, category_vocab). category_vocab은 네이티브 태그 토큰을
    종수(KuaiRand ≈ 43)만큼 인덱싱한다 — 임베딩 테이블·히스토그램·weights 차원의 단일 소스.
    """
    vids = sorted(videos["video_id"].astype(str).unique())
    chans = sorted(videos["channel_id"].astype(str).unique())
    cats = sorted(videos["category"].astype(str).unique())
    video_vocab = {v: i + 1 for i, v in enumerate(vids)}
    channel_vocab = {c: i + 1 for i, c in enumerate(chans)}
    category_vocab = {c: i + 1 for i, c in enumerate(cats)}
    return video_vocab, channel_vocab, category_vocab


def build_item_index(videos: pd.DataFrame, video_vocab: dict[str, int],
                     channel_vocab: dict[str, int],
                     category_vocab: dict[str, int]) -> dict[str, dict]:
    """video_id → {v, c, cat, num, seed_num} (모델 입력에 바로 쓰는 인덱스/피처 묶음)."""
    item: dict[str, dict] = {}
    for row in videos.itertuples(index=False):
        vid = str(row.video_id)
        item[vid] = {
            "v": video_vocab.get(vid, 0),
            "c": channel_vocab.get(str(row.channel_id), 0),
            "cat": category_vocab.get(str(row.category), 0),
            "num": features.item_numeric(row.view_count, row.like_count, row.duration_sec),
            "seed_num": features.seed_numeric(row.view_count, row.like_count),
            "video_id": vid,
        }
    return item


def leave_last_out_split(history: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, str]]:
    """유저별 시간순 마지막 상호작용 1건을 테스트로 분리(leave-last-out).

    반환: (train_history, test_pos) — test_pos[user_id] = 홀드아웃된 video_id.
    상호작용이 1건뿐인 유저는 전부 train에 남기고 테스트에서 제외한다(시퀀스가 필요).
    """
    if history.empty:
        return history, {}
    h = history.sort_values("watched_at").reset_index(drop=True)
    test_pos: dict[str, str] = {}
    drop_idx: list[int] = []
    for uid, grp in h.groupby("user_id"):
        if len(grp) < 2:
            continue
        last = grp.index[-1]
        test_pos[str(uid)] = h.at[last, "video_id"]
        drop_idx.append(last)
    train = h.drop(index=drop_idx).reset_index(drop=True)
    return train, test_pos


def user_sequences(history: pd.DataFrame, item: dict[str, dict]) -> dict[str, list[str]]:
    """user_id → 시간순 video_id 리스트(item에 있는 영상만)."""
    seqs: dict[str, list[str]] = {}
    if history.empty:
        return seqs
    h = history.sort_values("watched_at")
    for uid, grp in h.groupby("user_id"):
        seq = [v for v in grp["video_id"].tolist() if v in item]
        if seq:
            seqs[str(uid)] = seq
    return seqs


def like_category_histograms(videos: pd.DataFrame, likes: pd.DataFrame,
                             category_vocab: dict[str, int],
                             num_categories: int) -> dict[str, list[int]]:
    """user_id → 좋아요한 영상의 카테고리 히스토그램(길이=num_categories). user_base 피처의 입력.

    카테고리 인덱스는 build_item_index와 동일한 category_vocab(0=unknown)을 쓴다.
    """
    cat_of = {str(v): category_vocab.get(str(c), 0) for v, c in zip(videos["video_id"], videos["category"])}
    hist: dict[str, list[int]] = {}
    for uid, vid in zip(likes["user_id"].astype(str), likes["video_id"].astype(str)):
        c = cat_of.get(vid)
        if c is None:
            continue
        hist.setdefault(uid, [0] * num_categories)[c] += 1
    return hist


def user_base_vector(like_category_counts: list[int]) -> list[float]:
    """좋아요 카테고리 히스토그램(정규화) ⊕ log1p(총 좋아요 수). 길이 = len(counts)+1.

    recommender.features.user_base_feature_vector와 같은 계약이지만, 그쪽은 zero 케이스를
    config.ACTIVE_CATEGORY_COUNT(15)로 고정하므로 네이티브 카테고리 수(43)를 못 쓴다.
    벤치마크는 입력 길이를 그대로 따르는 이 로컬 버전을 쓴다(프로덕션 피처는 불변).
    """
    total = sum(like_category_counts)
    if total > 0:
        hist = [c / total for c in like_category_counts]
    else:
        hist = [0.0] * len(like_category_counts)
    return hist + [math.log1p(total)]
