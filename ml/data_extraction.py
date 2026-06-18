"""학습 데이터 추출 — PostgreSQL(영상/카테고리/좋아요/프로필) + MongoDB(시청기록).

웹 앱과 동일한 .env(POSTGRESQL_URL / MONGO_URL)를 읽는다. 반환은 pandas DataFrame.
서빙과 동일한 피처 정의를 쓰기 위해 카테고리는 video_web_src.backend.recommender.config의
DEFAULT_CATEGORIES 순서로 인덱싱한다(단일 소스).

실행은 리포지토리 루트에서: `python -m ml.data_extraction` (직접 실행은 미지원, import용).
"""

import os

import pandas as pd
import psycopg2
from dotenv import load_dotenv
from pymongo import MongoClient

from video_web_src.backend.recommender import config

load_dotenv()


def get_pg_conn():
    url = os.environ["POSTGRESQL_URL"]
    # SQLAlchemy 스타일 URL(postgresql+psycopg2://)이면 드라이버 접두어를 떼어 libpq DSN으로.
    dsn = url.replace("postgresql+psycopg2://", "postgresql://")
    return psycopg2.connect(dsn)


def get_mongo_db():
    client = MongoClient(os.environ["MONGO_URL"])
    return client.get_default_database()


def extract_videos(conn) -> pd.DataFrame:
    """ready 공개 영상 + 카테고리 인덱스/길이/조회수."""
    df = pd.read_sql(
        """
        SELECT v.id AS video_id, c.name AS category_name,
               v.duration_sec, v.view_count
        FROM video v JOIN category c ON v.category_id = c.id
        WHERE v.status = 'ready'
        """,
        conn,
    )
    df["category_index"] = df["category_name"].map(config.category_index)
    return df


def extract_likes(conn) -> pd.DataFrame:
    """좋아요(is_like=true) 상호작용: (user_id, video_id)."""
    return pd.read_sql(
        "SELECT user_id, video_id FROM videolike WHERE is_like = true",
        conn,
    )


def extract_category_weights(conn) -> dict[str, list[int]]:
    """user_id → 15-int 가중치 벡터(활성 프로필). 없는 유저는 호출부에서 균등 기본값 처리."""
    df = pd.read_sql(
        "SELECT user_id, weights FROM recommendprofile WHERE is_active = true",
        conn,
    )
    out: dict[str, list[int]] = {}
    for _, row in df.iterrows():
        w = row["weights"]
        # psycopg2는 json 칼럼을 이미 파싱해 주지만, 문자열로 올 경우를 방어한다.
        if isinstance(w, str):
            import json
            w = json.loads(w)
        out[row["user_id"]] = list(w)
    return out


def extract_watch_history(db) -> pd.DataFrame:
    """Mongo watch_history → (user_id, video_id, position_sec). 랭킹 시청시간 라벨의 원천."""
    docs = list(db.watch_history.find({}, {"_id": 0, "user_id": 1, "video_id": 1, "position_sec": 1}))
    if not docs:
        return pd.DataFrame(columns=["user_id", "video_id", "position_sec"])
    df = pd.DataFrame(docs)
    if "position_sec" not in df:
        df["position_sec"] = 0
    df["position_sec"] = df["position_sec"].fillna(0).astype(float)
    return df


def like_category_histograms(videos: pd.DataFrame, likes: pd.DataFrame) -> dict[str, list[int]]:
    """user_id → 좋아요 카테고리 카운트(15차원). 서빙의 build_user_base_feats와 동일 정의."""
    cat_by_video = dict(zip(videos["video_id"], videos["category_index"]))
    hist: dict[str, list[int]] = {}
    for _, row in likes.iterrows():
        idx = cat_by_video.get(row["video_id"])
        if idx is None:
            continue
        vec = hist.setdefault(row["user_id"], [0] * config.ACTIVE_CATEGORY_COUNT)
        vec[idx] += 1
    return hist
