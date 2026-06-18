"""추천 시스템 공유 설정 — 학습(ml/)과 서빙(backend)이 함께 import하는 단일 소스.

이 모듈은 torch/ORM/FastAPI에 의존하지 않는 순수 파이썬이어야 한다. 그래야
학습 스크립트가 웹 스택을 끌어오지 않고 가볍게 재사용할 수 있고, 웹 데이터 계층
(data/category.py, data/tables/recommend.py)도 안전하게 카테고리 목록을 가져올 수 있다.

핵심 계약: 카테고리 가중치 15차원 벡터의 인덱스 순서 = DEFAULT_CATEGORIES 순서.
이 순서는 슬라이더 UI · DB 벡터 · softmax · user tower 피처 · 랭킹 DNN 피처가 모두 공유한다.
"""

# 추천 시스템용 기본 카테고리 시드 목록(= 가중치 벡터의 정규 순서).
# 1차 활성화는 상위 15개(실카테고리 14 + "미분류")만 사용하고, 나머지 15개는 영상이
# 충분히 쌓이면 주석을 해제해 점진적으로 연다. (카테고리당 영상이 너무 적으면 추천
# 품질이 떨어지므로 단계적으로 확장한다.)
DEFAULT_CATEGORIES = [
    # --- 1차 활성화 (15개) ---
    "엔터테인먼트",
    "음악",
    "게임",
    "스포츠",
    "교육",
    "과학/기술",
    "음식/요리",
    "여행/아웃도어",
    "패션/뷰티",
    "영화/애니",
    "코미디",
    "뉴스/시사",
    "자동차",
    "반려동물",
    "미분류",  # 업로드 기본값 — 항상 활성 상태로 유지한다.
    # --- 2차 확장 (영상이 쌓이면 주석 해제) ---
    # "건강/운동",
    # "경제/금융",
    # "브이로그",
    # "아이/육아",
    # "DIY/공예",
    # "역사/문화",
    # "예술/사진",
    # "댄스",
    # "ASMR/힐링",
    # "웹툰/만화",
    # "비즈니스/창업",
    # "환경/자연",
    # "종교/철학",
    # "독서/교양",
    # "취미/수집",
]

DEFAULT_CATEGORY = "미분류"  # 업로드/미지 카테고리 기본값

# 활성 카테고리 수(= 가중치 벡터 차원). data/tables/recommend.py가 이 값을 import해
# 기본 벡터 길이를 단일 소스로 맞춘다.
ACTIVE_CATEGORY_COUNT = len(DEFAULT_CATEGORIES)

# 카테고리 가중치 범위(0~10 정수). 서비스 검증과 프런트 슬라이더가 공유한다.
WEIGHT_MIN = 0
WEIGHT_MAX = 10
WEIGHT_DEFAULT = 5  # 균등 → softmax가 균등분포라 재랭킹에 영향 없음(중립)

# ── 피처 차원 (towers/DNN 입력 구성 계약) ─────────────────────
# item 피처: 카테고리 one-hot(15) ⊕ log1p(duration_sec) ⊕ log1p(view_count)
ITEM_FEATURE_DIM = ACTIVE_CATEGORY_COUNT + 2
# user 기본 피처: 좋아요한 영상의 카테고리 히스토그램(15, 정규화) ⊕ log1p(좋아요 수)
#   — PostgreSQL만으로 학습/서빙 모두 동일하게 계산 가능(서빙 경로에서 Mongo 불필요).
USER_BASE_FEATURE_DIM = ACTIVE_CATEGORY_COUNT + 1
# 카테고리 가중치 차원(= ACTIVE_CATEGORY_COUNT). user tower와 랭킹 DNN에 명시적으로 concat된다.
CATEGORY_WEIGHT_DIM = ACTIVE_CATEGORY_COUNT

# UserTower 입력 = user_base ⊕ weights
USER_TOWER_INPUT_DIM = USER_BASE_FEATURE_DIM + CATEGORY_WEIGHT_DIM
# RankingDNN 입력 = item ⊕ user_base ⊕ weights
RANKING_INPUT_DIM = ITEM_FEATURE_DIM + USER_BASE_FEATURE_DIM + CATEGORY_WEIGHT_DIM

# ── 모델 하이퍼파라미터(기본값) ───────────────────────────────
EMBEDDING_DIM = 64
TOWER_HIDDEN_DIM = 128
RANKING_HIDDEN_DIM = 128
# Two-Tower softmax 온도(학습 손실용 — 카테고리 재랭킹 T와는 별개).
RETRIEVAL_TEMPERATURE = 0.05

# ── 서빙 기본값 ───────────────────────────────────────────────
# 카테고리 재랭킹 softmax 온도(T). 서비스(services/recommend.py)가 env로 덮어쓴다.
DEFAULT_RERANK_TEMPERATURE = 3.0
# 검색(retrieval) 후 랭킹에 넘길 최대 후보 수.
RETRIEVAL_TOP_N = 200


def category_index(name: str) -> int:
    """카테고리 이름 → 정규 인덱스. 미지/2차 카테고리는 '미분류' 인덱스로 보낸다."""
    try:
        return DEFAULT_CATEGORIES.index(name)
    except ValueError:
        return DEFAULT_CATEGORIES.index(DEFAULT_CATEGORY)


def normalize_weights(weights: list[int]) -> list[float]:
    """0~10 정수 가중치를 0~1로 정규화(NN 입력 안정화). 학습/서빙 공통."""
    return [w / WEIGHT_MAX for w in weights]
