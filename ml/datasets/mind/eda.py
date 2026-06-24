"""MIND EDA (스텁 — adapter 구현 후 작성).

  python -m ml.datasets.mind.eda --raw ml/datasets/raw

adapter.load가 구현되면 kuairec/eda.py 패턴(원천 신호 분포 + RecData 스키마/롱테일/분포)을
가져와 작성한다. MIND는 진짜 음성(label=0)이 있으니 클릭률·노출 분포도 함께 보면 좋다.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from . import adapter


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="ml/datasets/raw")
    args = ap.parse_args()
    data = adapter.load(Path(args.raw))  # adapter 구현 전에는 NotImplementedError
    print(data.summary())


if __name__ == "__main__":
    main()
