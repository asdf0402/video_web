"""KuaiRec(small_matrix) → RecData 어댑터.

KuaiRec은 fully-observed 행렬이다. `small_matrix.csv`(1411 user × 3327 video, 조밀)을
상호작용 원천으로 쓴다. 컬럼: user_id, video_id, play_duration, video_duration, time,
date, timestamp, watch_ratio. play/video_duration은 **밀리초**, watch_ratio = play/video.

좋아요·명시 신호가 없으므로 "유효 시청(effective view)"을 양성으로 본다:
    watch_ratio >= WATCH_THRESHOLD (KuaiRec 관례상 2.0 = 영상 길이의 2배 이상 시청).
이 유효 시청이 history(시퀀스/랭킹 양성)와 likes(좋아요 쌍·user_base) 모두의 원천이다.

부가정보:
  - 채널(channel_id) ← item_daily_features.csv 의 author_id (영상별 최빈/첫 값)
  - 카테고리        ← item_categories.csv 의 feat 리스트 첫 값 → 15슬롯 해싱
  - 영상 길이       ← small_matrix.video_duration (밀리초 → 초)
  - view_count      ← 행렬 내 총 상호작용 수, like_count ← 유효 시청 수
"""

from __future__ import annotations

import ast
from pathlib import Path

import pandas as pd

from ..common import RecData, tag_to_category_index

WATCH_THRESHOLD = 2.0


def _find(raw_dir: Path, name: str) -> Path | None:
    hits = list(raw_dir.rglob(name))
    return hits[0] if hits else None


def _author_by_video(raw_dir: Path) -> dict[str, str]:
    f = _find(raw_dir, "item_daily_features.csv")
    if f is None:
        return {}
    df = pd.read_csv(f, usecols=["video_id", "author_id"])
    df = df.dropna(subset=["author_id"]).drop_duplicates("video_id", keep="first")
    return {str(v): str(int(a)) for v, a in zip(df["video_id"], df["author_id"])}


def _category_by_video(raw_dir: Path) -> dict[str, int]:
    f = _find(raw_dir, "item_categories.csv")
    if f is None:
        return {}
    df = pd.read_csv(f)
    feat_col = "feat" if "feat" in df.columns else df.columns[-1]
    out: dict[str, int] = {}
    for vid, feat in zip(df["video_id"], df[feat_col]):
        try:
            lst = ast.literal_eval(feat) if isinstance(feat, str) else feat
        except (ValueError, SyntaxError):
            lst = None
        out[str(vid)] = tag_to_category_index(lst)
    return out


def load(raw_dir: str | Path, watch_threshold: float = WATCH_THRESHOLD) -> RecData:
    raw_dir = Path(raw_dir)
    matrix_path = _find(raw_dir, "small_matrix.csv")
    if matrix_path is None:
        raise FileNotFoundError(f"small_matrix.csv를 {raw_dir} 아래에서 찾지 못했습니다.")

    m = pd.read_csv(
        matrix_path,
        usecols=["user_id", "video_id", "play_duration", "video_duration", "timestamp", "watch_ratio"],
    )
    m["user_id"] = m["user_id"].astype(str)
    m["video_id"] = m["video_id"].astype(str)

    author = _author_by_video(raw_dir)
    category = _category_by_video(raw_dir)

    # videos: 영상별 길이/조회수/좋아요(유효 시청 수).
    eff = m[m["watch_ratio"] >= watch_threshold]
    grp = m.groupby("video_id")
    dur = (grp["video_duration"].median() / 1000.0).rename("duration_sec")
    views = grp.size().rename("view_count")
    likes_cnt = eff.groupby("video_id").size().rename("like_count")
    videos = pd.concat([dur, views, likes_cnt], axis=1).reset_index()
    videos["like_count"] = videos["like_count"].fillna(0).astype(int)
    videos["channel_id"] = videos["video_id"].map(author).fillna("0")
    videos["category_index"] = videos["video_id"].map(category).fillna(
        tag_to_category_index(None)
    ).astype(int)
    videos["category_name"] = "cat" + videos["category_index"].astype(str)

    # history / likes: 유효 시청을 시간순으로.
    hist = eff[["user_id", "video_id", "play_duration", "timestamp"]].copy()
    hist["position_sec"] = hist["play_duration"] / 1000.0
    hist["watched_at"] = pd.to_datetime(hist["timestamp"], unit="s", errors="coerce")
    history = hist[["user_id", "video_id", "position_sec", "watched_at"]].reset_index(drop=True)
    likes = eff[["user_id", "video_id"]].drop_duplicates().reset_index(drop=True)

    return RecData(videos=videos, history=history, likes=likes, weights_by_user={})
