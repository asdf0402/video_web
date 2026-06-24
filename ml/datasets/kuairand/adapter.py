"""KuaiRand-Pure → RecData 어댑터.

KuaiRand는 로그 기반(클릭/좋아요/시청시간 등 명시 신호 포함) 데이터다. Pure 버전의
상호작용 로그(`log_*_pure.csv`)를 모두 이어 붙여 쓴다. 주요 컬럼:
    user_id, video_id, time_ms, is_click, is_like, long_view, play_time_ms, duration_ms, ...

양성(history)·좋아요 정의:
  - history(시퀀스/랭킹 양성) = is_click == 1  (클릭=시청 시작). position_sec = play_time_ms/1000.
  - likes = is_like == 1  (명시적 좋아요 — KuaiRand는 실제 좋아요 신호가 있다).

부가정보(video_features_*_pure.csv):
  - 채널 ← author_id, 카테고리 ← tag(콤마 구분) 첫 값 → 15슬롯 해싱, 길이 ← video_duration(ms→s)
  - view_count ← play_cnt(통계), like_count ← like_cnt(통계). 없으면 로그에서 집계.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from ..common import RecData, tag_to_category_index

POSITIVE_COL = "is_click"


def _find(raw_dir: Path, name: str) -> Path | None:
    hits = list(raw_dir.rglob(name))
    return hits[0] if hits else None


def _read_logs(raw_dir: Path) -> pd.DataFrame:
    log_files = sorted(raw_dir.rglob("log_*_pure.csv"))
    if not log_files:
        raise FileNotFoundError(f"log_*_pure.csv를 {raw_dir} 아래에서 찾지 못했습니다.")
    want = ["user_id", "video_id", "time_ms", "is_click", "is_like", "long_view",
            "play_time_ms", "duration_ms"]
    frames = []
    for f in log_files:
        head = pd.read_csv(f, nrows=0)
        cols = [c for c in want if c in head.columns]
        frames.append(pd.read_csv(f, usecols=cols))
    df = pd.concat(frames, ignore_index=True)
    df["user_id"] = df["user_id"].astype(str)
    df["video_id"] = df["video_id"].astype(str)
    return df


def _video_meta(raw_dir: Path) -> pd.DataFrame:
    """video_id → channel_id, category_index, duration_sec, view_count, like_count(있으면)."""
    basic = _find(raw_dir, "video_features_basic_pure.csv")
    cols = ["video_id"]
    meta = pd.DataFrame(columns=cols)
    if basic is not None:
        head = pd.read_csv(basic, nrows=0)
        use = [c for c in ["video_id", "author_id", "tag", "video_duration"] if c in head.columns]
        meta = pd.read_csv(basic, usecols=use)
        meta["video_id"] = meta["video_id"].astype(str)
        if "author_id" in meta:
            meta["channel_id"] = meta["author_id"].fillna(0).astype("int64").astype(str)
        if "tag" in meta:
            meta["category_index"] = meta["tag"].map(
                lambda t: tag_to_category_index(str(t).split(",") if pd.notna(t) else None)
            )
        if "video_duration" in meta:
            meta["duration_sec"] = meta["video_duration"].fillna(0) / 1000.0

    stat = _find(raw_dir, "video_features_statistic_pure.csv")
    if stat is not None:
        head = pd.read_csv(stat, nrows=0)
        use = [c for c in ["video_id", "play_cnt", "like_cnt"] if c in head.columns]
        s = pd.read_csv(stat, usecols=use)
        s["video_id"] = s["video_id"].astype(str)
        meta = meta.merge(s, on="video_id", how="left")
    return meta


def load(raw_dir: str | Path, positive_col: str = POSITIVE_COL) -> RecData:
    raw_dir = Path(raw_dir)
    logs = _read_logs(raw_dir)
    if positive_col not in logs.columns:
        positive_col = "is_click" if "is_click" in logs.columns else logs.columns[3]

    meta = _video_meta(raw_dir)

    # videos: 로그에 등장한 영상 + 메타. 통계 없으면 로그에서 집계.
    log_views = logs.groupby("video_id").size().rename("log_views")
    log_likes = (logs.get("is_like", pd.Series(0, index=logs.index))
                 .groupby(logs["video_id"]).sum().rename("log_likes"))
    videos = pd.DataFrame({"video_id": sorted(logs["video_id"].unique())})
    if not meta.empty:
        videos = videos.merge(meta, on="video_id", how="left")
    videos = videos.merge(log_views, on="video_id", how="left").merge(log_likes, on="video_id", how="left")

    videos["channel_id"] = videos.get("channel_id", pd.Series(dtype=str)).fillna("0").astype(str)
    videos["category_index"] = videos.get("category_index", pd.Series(dtype=float)).fillna(
        tag_to_category_index(None)).astype(int)
    videos["category_name"] = "cat" + videos["category_index"].astype(str)
    videos["duration_sec"] = videos.get("duration_sec", pd.Series(dtype=float)).fillna(0.0)
    pc = videos["play_cnt"] if "play_cnt" in videos else pd.Series(pd.NA, index=videos.index)
    lc = videos["like_cnt"] if "like_cnt" in videos else pd.Series(pd.NA, index=videos.index)
    videos["view_count"] = pc.fillna(videos["log_views"]).fillna(0).astype("int64")
    videos["like_count"] = lc.fillna(videos["log_likes"]).fillna(0).astype("int64")
    videos = videos[["video_id", "channel_id", "category_name", "category_index",
                     "duration_sec", "view_count", "like_count"]]

    # history: 양성 클릭, 시간순. likes: 명시 좋아요.
    pos = logs[logs[positive_col] == 1].copy()
    play_ms = pos["play_time_ms"] if "play_time_ms" in pos else pd.Series(0.0, index=pos.index)
    pos["position_sec"] = play_ms.fillna(0) / 1000.0
    pos["watched_at"] = pd.to_datetime(pos["time_ms"], unit="ms", errors="coerce")
    history = pos[["user_id", "video_id", "position_sec", "watched_at"]].reset_index(drop=True)

    if "is_like" in logs:
        likes = logs[logs["is_like"] == 1][["user_id", "video_id"]].drop_duplicates().reset_index(drop=True)
    else:
        likes = pd.DataFrame(columns=["user_id", "video_id"])

    return RecData(videos=videos, history=history, likes=likes, weights_by_user={})
