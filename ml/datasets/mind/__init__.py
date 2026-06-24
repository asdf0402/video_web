"""MIND(Microsoft News Dataset) 패키지 — 자기완결형(adapter/eda/train/evaluate/run + artifacts).

⚠️ adapter는 아직 스텁이다. `adapter.py`의 TODO를 채워 RecData를 만들면
`python -m ml.datasets.mind.run` 으로 학습이 돈다.
"""

from .adapter import load

__all__ = ["load"]
