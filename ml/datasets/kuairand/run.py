"""KuaiRand 학습+평가 엔드투엔드 러너 (이 폴더 안에서 자기완결).

  python -m ml.datasets.kuairand.run --raw ml/datasets/raw

흐름: adapter.load → leave-last-out 분할 → Two-Tower/Ranking 학습(train 절반) →
검색·랭킹 평가 → 산출물·eval_report.json을 이 폴더의 artifacts/ 에 기록.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import adapter, evaluate, train
from ..common import leave_last_out_split

DATASET = "kuairand"
RAW_SUBDIR = "KuaiRand"  # 원본 하위 폴더(없으면 raw 전체 재귀 탐색)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="ml/datasets/raw")
    ap.add_argument("--out", default=None, help="산출물 디렉터리(기본 이 폴더의 artifacts/)")
    ap.add_argument("--tt-epochs", type=int, default=10)
    ap.add_argument("--rank-epochs", type=int, default=20)
    ap.add_argument("--no-eval", action="store_true")
    args = ap.parse_args()

    raw_root = Path(args.raw)
    raw_dir = next((p for p in [raw_root / RAW_SUBDIR, raw_root] if p.exists()), raw_root)
    out_dir = Path(args.out) if args.out else Path(__file__).resolve().parent / "artifacts"
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"[run] {DATASET} 로드 중 (raw={raw_dir}) …")
    data = adapter.load(raw_dir)
    print(f"[run] 로드 완료: {data.summary()}")

    train_history, test_pos = leave_last_out_split(data.history)
    print(f"[run] 분할: train_history={len(train_history)} test_users={len(test_pos)}")

    video_vocab, channel_vocab, item = train.build_index(data.videos)
    print(f"[run] vocab: videos={len(video_vocab)} channels={len(channel_vocab)} items={len(item)}")

    tt_model = train.train_two_tower(
        data.videos, item, video_vocab, channel_vocab, train_history, data.likes,
        data.weights_by_user, out_dir, epochs=args.tt_epochs)
    rk_model = train.train_ranking(
        data.videos, item, video_vocab, channel_vocab, train_history, data.likes,
        data.weights_by_user, out_dir, epochs=args.rank_epochs)
    train.write_meta(video_vocab, channel_vocab, out_dir)

    if args.no_eval or not test_pos:
        print("[run] 평가 생략.")
        return

    print("[run] 검색 평가 중 …")
    retr = evaluate.evaluate_retrieval(
        tt_model, item, data.videos, train_history, test_pos, data.likes, data.weights_by_user)
    print("[run] 랭킹 평가 중 …")
    rank = evaluate.evaluate_ranking(
        rk_model, item, data.videos, train_history, test_pos, data.likes, data.weights_by_user)

    report = {"dataset": DATASET, "data": data.summary(), "retrieval": retr, "ranking": rank}
    (out_dir / "eval_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n===== 평가 결과 =====")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"\n[run] eval_report.json 저장 → {out_dir}")


if __name__ == "__main__":
    main()
