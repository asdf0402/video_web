"""MTS Kion EDA (스텁 — adapter 구현 후 작성).

  python -m ml.datasets.mts_kion.eda --raw ml/datasets/raw

adapter.load가 구현되면 kuairec/eda.py 패턴(원천 신호 분포 + RecData 스키마/롱테일/분포)을
그대로 가져와 작성한다.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from . import adapter


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="ml/datasets/raw")
    args = ap.parse_args()
    # adapter 구현 전에는 여기서 NotImplementedError가 난다.
    data = adapter.load(Path(args.raw))
    print(data.summary())


if __name__ == "__main__":
    main()
