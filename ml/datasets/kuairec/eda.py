"""KuaiRec 탐색적 데이터 분석(EDA).

학습 전 점검: (1) 양성 임계값(watch_ratio≥2.0)이 타당한지 원천 신호 분포로 확인하고,
(2) adapter가 만든 RecData(학습 입력 형태)의 스키마·희소도·롱테일·분포를 텍스트로 찍는다.
matplotlib 없이 분위수/히스토그램만 출력 → 헤드리스에서 그대로 동작.

  python -m ml.datasets.kuairec.eda --raw ml/datasets/raw
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from . import adapter
from ..common import RecData

PCTL = [0.5, 0.9, 0.95, 0.99, 1.0]


def _find(raw_dir: Path, name: str) -> Path | None:
    hits = list(raw_dir.rglob(name))
    return hits[0] if hits else None


def _q(s: pd.Series, pctl=PCTL) -> str:
    s = s.dropna()
    if s.empty:
        return "(빈 값)"
    parts = [f"min={s.min():.2f}", f"mean={s.mean():.2f}"]
    parts += [f"p{int(p*100)}={s.quantile(p):.2f}" for p in pctl]
    return "  ".join(parts)


def _info(name: str, df: pd.DataFrame) -> None:
    mem = df.memory_usage(deep=True).sum() / 1e6
    print(f"\n[{name}.info()]  rows={len(df):,}  cols={df.shape[1]}  mem={mem:.1f}MB")
    print(f"    {'column':<16}{'dtype':<12}{'non-null':>12}{'null':>10}")
    for c in df.columns:
        nn = df[c].notna().sum()
        print(f"    {c:<16}{str(df[c].dtype):<12}{nn:>12,}{len(df)-nn:>10,}")


def raw_signals(raw_dir: Path) -> None:
    f = _find(raw_dir, "small_matrix.csv")
    if f is None:
        print("  small_matrix.csv 없음 — 원천 신호 건너뜀")
        return
    m = pd.read_csv(f, usecols=["user_id", "video_id", "watch_ratio", "video_duration"])
    wr = m["watch_ratio"]
    print(f"  상호작용(행)        : {len(m):,}  (fully-observed 행렬)")
    print(f"  watch_ratio 분위수  : {_q(wr)}")
    for thr in (0.5, 1.0, 2.0, 5.0):
        frac = (wr >= thr).mean()
        print(f"    watch_ratio>={thr:<3}     양성 비율 {frac:6.2%}  ({int((wr>=thr).sum()):,}행)")
    print(f"  영상 길이(초) 분위수: {_q(m['video_duration']/1000.0)}")


def recdata_eda(data: RecData) -> None:
    v, h, likes = data.videos, data.history, data.likes
    n_users, n_videos = h["user_id"].nunique(), len(v)

    print("\n[스키마 — df.info() 요약]")
    _info("videos", v)
    _info("history", h)
    _info("likes", likes)

    print("\n[RecData 계약 — 학습 입력 형태]")
    print(f"  videos={n_videos:,}  users={n_users:,}  history(양성)={len(h):,}  likes={len(likes):,}")
    if n_users and n_videos:
        print(f"  상호작용 행렬 밀도   : {len(h)/(n_users*n_videos):.4%}")

    per_user = h.groupby("user_id").size()
    per_video = h.groupby("video_id").size()
    print("\n[롱테일 — Two-Tower 학습/평가에 직접 영향]")
    print(f"  유저당 양성 수      : {_q(per_user)}")
    print(f"    상호작용 1건 유저  : {(per_user < 2).sum():,}  (leave-last-out 평가서 제외됨)")
    print(f"  영상당 양성 수      : {_q(per_video)}")
    print(f"    양성 0건 영상      : {n_videos - per_video.shape[0]:,}")

    print("\n[카테고리 분포 — 15슬롯 해싱 결과(인공물)]")
    cat = v["category_index"].value_counts().sort_index()
    for idx, cnt in cat.items():
        print(f"    cat{idx:<2} {cnt:6,}  {'#' * int(40 * cnt / cat.max())}")

    print("\n[영상 메타 분포]")
    print(f"  duration_sec        : {_q(v['duration_sec'])}")
    print(f"  view_count          : {_q(v['view_count'])}  (small_matrix는 거의 상수 — 정보량 낮음)")
    print(f"  like_count          : {_q(v['like_count'])}")
    print(f"  채널(channel_id) 수 : {v['channel_id'].nunique():,}")

    if not h["watched_at"].isna().all():
        ts = pd.to_datetime(h["watched_at"])
        print(f"\n[시간 범위] {ts.min()}  →  {ts.max()}  ({(ts.max()-ts.min()).days}일)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="ml/datasets/raw")
    args = ap.parse_args()
    raw_dir = Path(args.raw)

    print(f"===== EDA: kuairec  (raw={raw_dir}) =====")
    print("\n[원천 신호 — 양성 라벨 임계값 점검]")
    raw_signals(raw_dir)
    print("\n[어댑터 load() 중 …]")
    recdata_eda(adapter.load(raw_dir))


if __name__ == "__main__":
    main()
