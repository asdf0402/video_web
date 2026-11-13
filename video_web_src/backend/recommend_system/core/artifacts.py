"""학습·export·추론이 공유하는 산출물 디렉터리. 웹/학습 의존성을 로드하지 않는다."""

import os
from pathlib import Path

DEFAULT_ARTIFACT_DIR = Path(__file__).resolve().parents[1] / "artifacts"


def artifact_dir() -> Path:
    """기본은 recommend_system/artifacts, 환경변수로 기존 번들 경로도 지정할 수 있다."""
    return Path(os.getenv("RECOMMENDER_ARTIFACT_DIR", str(DEFAULT_ARTIFACT_DIR)))
