from sqlmodel import Session, select

from .tables.category import Category

# 추천 시스템용 기본 카테고리 시드 목록.
# 1차 활성화는 상위 15개(실카테고리 14 + "미분류")만 사용하고,
# 나머지 15개는 영상이 충분히 쌓이면 주석을 해제해 점진적으로 연다.
# (카테고리당 영상이 너무 적으면 추천 품질이 떨어지므로 단계적으로 확장한다.)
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


def seed_categories(session: Session) -> int:
    """기본 카테고리를 멱등하게 시드한다.

    이미 존재하는 이름은 건너뛰므로 서버 재시작마다 안전하게 호출할 수 있다.
    새로 추가한 카테고리 수를 반환한다.
    """
    existing = set(session.exec(select(Category.name)).all())
    new_names = [name for name in DEFAULT_CATEGORIES if name not in existing]
    if not new_names:
        return 0
    session.add_all([Category(name=name) for name in new_names])
    session.commit()
    return len(new_names)


def get_or_create_default_category(session: Session, name: str = "미분류") -> Category:
    category = session.exec(select(Category).where(Category.name == name)).first()
    if category is None:
        category = Category(name=name)
        session.add(category)
        session.flush()
    return category
