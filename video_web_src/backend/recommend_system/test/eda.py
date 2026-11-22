"""공개 데이터셋 EDA — 데이터셋 개요 + raw 표 파일의 info/컬럼 설명/head/describe 출력.

  python -m video_web_src.backend.recommend_system.test.eda --dataset kuairand

데이터셋마다 컬럼이 완전히 다르므로 --dataset 값으로 분기해 데이터셋별 함수를 호출한다.
각 함수는 데이터셋 개요를 먼저 소개한 뒤, raw 폴더(recommend_system/test/<dataset>/raw) 밑
각 표 파일의 info() / 컬럼 설명 / head() / describe()를 차례로 출력한다.
지금은 KuaiRand만 구현, 나머지는 스텁.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from ..core import config

# 표가 컬럼이 많으면(예: statistic 52개) 가로 출력은 터미널 폭을 넘겨 줄이 접히고 뒤엉킨다.
# → head를 전치(.T)해 컬럼을 세로로 세워 보여준다(아래 _peek). 행/컬럼 생략은 막아 둔다.
pd.set_option("display.max_rows", None)     # 전치 시 컬럼 수만큼 행이 되므로 생략(...) 방지
pd.set_option("display.max_columns", None)  # 샘플 행도 다 보여줘
pd.set_option("display.width", None)        # 전치 후엔 열이 5개뿐 → 너비 풀어도 안 엉킴

DATASETS = ["kuairand", "kuairec", "mind", "mts_kion"]


# ─────────────────────────────────────────────────────────────────────────────
# 공용 출력 헬퍼
# ─────────────────────────────────────────────────────────────────────────────
def _read_csv(f: Path) -> pd.DataFrame:
    """기본 C 파서로 읽고, 자유 텍스트(예: 캡션)로 깨지면 관대한 python 엔진으로 재시도.

    큰 행렬은 빠른 C 엔진 그대로 읽고, 따옴표/개행이 섞인 텍스트 CSV만 폴백한다.
    """
    try:
        return pd.read_csv(f)
    except pd.errors.ParserError:
        return pd.read_csv(f, engine="python", on_bad_lines="skip")


def _peek(f: Path, df: pd.DataFrame, raw_dir: Path, col_desc: dict[str, str]) -> None:
    print(f"\n{'=' * 78}\n# {f.relative_to(raw_dir)}   (shape={df.shape[0]:,}×{df.shape[1]})\n{'=' * 78}")
    print("[info]")
    df.info()
    print("\n[columns — 설명]")
    for c in df.columns:
        print(f"  {c:<28} {col_desc.get(c, '(설명 없음)')}")
    print("\n[head] (전치: 행=컬럼, 열=샘플 5건)")
    print(df.head().T)
    print("\n[describe] (전치: 행=컬럼, 열=통계)")
    print(df.describe(include="all").T)


# ─────────────────────────────────────────────────────────────────────────────
# KuaiRand
# ─────────────────────────────────────────────────────────────────────────────
KUAIRAND_OVERVIEW = """\
[데이터셋 개요] KuaiRand-Pure
- 출처: Kuaishou(쇼트폼 동영상 앱)가 공개한 추천 데이터셋. 일반 추천 노출(standard)에
  더해 **무작위로 노출된(random) 영상 로그**가 섞여 있어, 노출 편향(exposure bias)이
  적은 비편향 평가가 가능한 게 핵심 특징이다.
- 규모(Pure 버전): 약 2.7만 유저 × 7.6천 영상. 클릭/좋아요/팔로우/댓글/공유/롱뷰 등
  명시 신호가 풍부한 상호작용 로그.
- 파일 구성(3종):
  · 상호작용 로그  log_*_pure.csv  — standard(추천 노출) 2개 + random(무작위 노출) 1개
  · 유저 피처      user_features_pure.csv          — 활동성/팔로우·팬 수/가입일/익명 onehot 등
  · 영상 피처      video_features_basic_pure.csv(기본 메타) + _statistic_pure.csv(집계 통계)

이 EDA는 위 각 CSV에 대해 info() / 컬럼 설명 / head() / describe()를 차례로 출력한다."""

KUAIRAND_LOG_COLS = {
    "user_id": "유저 ID",
    "video_id": "영상 ID",
    "date": "노출 날짜 (YYYYMMDD)",
    "hourmin": "노출 시각 (HHMM)",
    "time_ms": "상호작용 타임스탬프 (epoch ms)",
    "is_click": "클릭(=시청 시작) 여부 0/1",
    "is_like": "좋아요 여부 0/1",
    "is_follow": "작성자 팔로우 여부 0/1",
    "is_comment": "댓글 작성 여부 0/1",
    "is_forward": "공유(전달) 여부 0/1",
    "is_hate": "관심없음/싫어요 여부 0/1",
    "long_view": "롱뷰(길게 시청) 여부 0/1",
    "play_time_ms": "실제 재생 시간 (ms)",
    "duration_ms": "영상 길이 (ms)",
    "profile_stay_time": "작성자 프로필 체류 시간",
    "comment_stay_time": "댓글 영역 체류 시간",
    "is_profile_enter": "작성자 프로필 진입 여부 0/1",
    "is_rand": "무작위 노출 여부 (random=1, 추천 노출=0)",
    "tab": "노출된 탭/시나리오 (예: featured)",
}

# Kuaishou 계열(KuaiRand·KuaiRec)이 공유하는 user_features 스키마.
_USER_FEATURE_COLS = {
    "user_id": "유저 ID",
    "user_active_degree": "활동성 등급 (high/middle/low active 등)",
    "is_lowactive_period": "저활동 기간 여부 0/1",
    "is_live_streamer": "라이브 스트리머 여부 0/1",
    "is_video_author": "영상 작성자 여부 0/1",
    "follow_user_num": "팔로잉(내가 구독) 수",
    "follow_user_num_range": "팔로잉 수 구간(범주)",
    "fans_user_num": "팬(팔로워) 수",
    "fans_user_num_range": "팬 수 구간(범주)",
    "friend_user_num": "친구(상호 팔로우) 수",
    "friend_user_num_range": "친구 수 구간(범주)",
    "register_days": "가입 경과일",
    "register_days_range": "가입 경과일 구간(범주)",
    **{f"onehot_feat{i}": "익명화된 유저 속성 원핫 피처(의미 비공개)" for i in range(18)},
}

KUAIRAND_VIDEO_BASIC_COLS = {
    "video_id": "영상 ID",
    "author_id": "작성자(채널) ID",
    "video_type": "영상 유형 (NORMAL/AD 등)",
    "upload_dt": "업로드 날짜",
    "upload_type": "업로드 방식/유형",
    "visible_status": "공개 상태",
    "video_duration": "영상 길이 (ms)",
    "server_width": "영상 가로 해상도(px)",
    "server_height": "영상 세로 해상도(px)",
    "music_id": "배경음악 ID",
    "music_type": "배경음악 유형",
    "tag": "카테고리 태그 (콤마 구분, 복수 가능)",
}

# Kuaishou 계열이 공유하는 영상 집계 통계 스키마(상위집합).
# KuaiRand video_features_statistic + KuaiRec item_daily_features 양쪽이 사용.
# _cnt=횟수, _user_num=고유 유저 수, cancel_*=취소 패턴이 반복된다.
_VIDEO_STAT_COLS = {
    "video_id": "영상 ID",
    "counts": "이 영상 통계 레코드 수",
    "show_cnt": "노출 횟수",
    "show_user_num": "노출된 고유 유저 수",
    "play_cnt": "재생 횟수",
    "play_user_num": "재생한 고유 유저 수",
    "play_duration": "총 재생 시간(합)",
    "complete_play_cnt": "완주 재생 횟수",
    "complete_play_user_num": "완주 재생 고유 유저 수",
    "valid_play_cnt": "유효 재생 횟수",
    "valid_play_user_num": "유효 재생 고유 유저 수",
    "long_time_play_cnt": "장시간 재생 횟수",
    "long_time_play_user_num": "장시간 재생 고유 유저 수",
    "short_time_play_cnt": "단시간 재생 횟수",
    "short_time_play_user_num": "단시간 재생 고유 유저 수",
    "play_progress": "평균 재생 진행률",
    "comment_stay_duration": "댓글 영역 총 체류 시간",
    "like_cnt": "좋아요 횟수",
    "like_user_num": "좋아요한 고유 유저 수",
    "click_like_cnt": "클릭(단일) 좋아요 횟수",
    "double_click_cnt": "더블클릭 좋아요 횟수",
    "cancel_like_cnt": "좋아요 취소 횟수",
    "cancel_like_user_num": "좋아요 취소 고유 유저 수",
    "comment_cnt": "댓글 횟수",
    "comment_user_num": "댓글 단 고유 유저 수",
    "direct_comment_cnt": "직접 댓글 횟수",
    "reply_comment_cnt": "답글 댓글 횟수",
    "delete_comment_cnt": "댓글 삭제 횟수",
    "delete_comment_user_num": "댓글 삭제 고유 유저 수",
    "comment_like_cnt": "댓글 좋아요 횟수",
    "comment_like_user_num": "댓글 좋아요 고유 유저 수",
    "follow_cnt": "팔로우 횟수",
    "follow_user_num": "팔로우한 고유 유저 수",
    "cancel_follow_cnt": "팔로우 취소 횟수",
    "cancel_follow_user_num": "팔로우 취소 고유 유저 수",
    "share_cnt": "공유 횟수",
    "share_user_num": "공유한 고유 유저 수",
    "download_cnt": "다운로드 횟수",
    "download_user_num": "다운로드한 고유 유저 수",
    "report_cnt": "신고 횟수",
    "report_user_num": "신고한 고유 유저 수",
    "reduce_similar_cnt": "유사영상 줄이기(관심없음) 횟수",
    "reduce_similar_user_num": "유사영상 줄이기 고유 유저 수",
    "collect_cnt": "저장(컬렉션) 횟수",
    "collect_user_num": "저장한 고유 유저 수",
    "cancel_collect_cnt": "저장 취소 횟수",
    "cancel_collect_user_num": "저장 취소 고유 유저 수",
    "direct_comment_user_num": "직접 댓글 단 고유 유저 수",
    "reply_comment_user_num": "답글 단 고유 유저 수",
    "share_all_cnt": "전체 공유 횟수",
    "share_all_user_num": "전체 공유 고유 유저 수",
    "outsite_share_all_cnt": "외부(앱 밖) 공유 횟수",
}


def _kuairand_cols(name: str) -> dict[str, str]:
    if name.startswith("log_"):
        return KUAIRAND_LOG_COLS
    if name == "user_features_pure.csv":
        return _USER_FEATURE_COLS
    if "basic" in name:
        return KUAIRAND_VIDEO_BASIC_COLS
    if "statistic" in name:
        return _VIDEO_STAT_COLS
    return {}


def _print_kuairand_pipeline() -> None:
    """raw CSV → 표준 포맷 → 모델 입력 벡터로 이어지는 변환 계약을 설명한다.

    head/info만으로는 "이 컬럼들이 결국 어떻게 모델에 들어가는지"가 안 보이므로,
    data.py(로더)와 benchmark.py(학습)가 따르는 매핑을 한곳에 풀어 적는다. 임베딩 차원은
    recommend_system.core.config 상수에서 직접 가져온다(하드코딩 금지). 단, 카테고리 종수에 묶인
    차원(user_base/weights/타워 입력)은 벤치마크가 데이터셋 네이티브 태그 vocab에서 런타임에
    도출하므로(KuaiRand ≈ 43종), 여기서는 config의 15-슬롯 고정값이 아니라 'K(=태그종수+1)'로 적는다.
    """
    bar = "─" * 78
    print(f"\n{'=' * 78}\n# 피처 엔지니어링 — raw 컬럼 → 표준 포맷 → 모델 입력\n{'=' * 78}")

    print("\n[1] raw 컬럼 → 표준 컬럼  (data.py: load_kuairand)")
    print(bar)
    print("  표준 history (시청 시퀀스 / 랭킹 라벨의 원천):")
    print("    is_click == 1          → 양성 상호작용으로 채택(클릭=시청 시작)")
    print("    play_time_ms / 1000    → position_sec   (실제 재생 시간, 초)")
    print("    time_ms                → watched_at     (epoch ms → datetime, 시퀀스 정렬 키)")
    print("    user_id, video_id      → user_id, video_id  (문자열로 정규화)")
    print("  표준 likes (좋아요 쌍 + user_base 히스토그램):")
    print("    is_like == 1           → (user_id, video_id) 좋아요 쌍")
    print("  표준 videos (아이템 메타):  basic + statistic CSV merge")
    print("    author_id              → channel_id")
    print("    tag(콤마, 첫 값)        → category  (네이티브 태그 토큰 그대로; build_vocabs가 1..C 인덱싱, 0=unknown)")
    print("    video_duration / 1000  → duration_sec")
    print("    play_cnt               → view_count   (없으면 로그 등장 횟수로 집계)")
    print("    like_cnt               → like_count   (없으면 로그 is_like 합으로 집계)")

    print("\n[2] 표준 컬럼 → 모델 입력 벡터  (recommend_system/core/features.py · models.py)")
    print(bar)
    print("  ID는 nn.Embedding이 담당(학습 vocab, 0=pad/unknown):")
    print(f"    video_id  → video_emb   ({config.VIDEO_EMB_DIM}d)")
    print(f"    channel_id→ channel_emb ({config.CHANNEL_EMB_DIM}d)")
    print(f"    category  → category_emb ({config.CATEGORY_EMB_DIM}d, 테이블 크기 K=태그종수+1)")
    print("  수치 피처(features.item_numeric / seed_numeric, 모두 log1p):")
    print(f"    item_numeric = [log1p(view), log1p(like), log1p(duration)]  ({config.ITEM_NUMERIC_DIM}d)")
    print(f"    seed_numeric = [log1p(view), log1p(like)]                   ({config.SEED_NUMERIC_DIM}d)")
    print("  유저 피처(차원은 카테고리 종수 K에 묶임 — 데이터에서 도출):")
    print("    user_base(data.user_base_vector) = 좋아요 카테고리 히스토그램(K, 정규화)")
    print("                                                   ⊕ log1p(좋아요 수)  = (K+1)d")
    print(f"    weights = 카테고리 가중치 Kd (벤치마크엔 슬라이더 없음 → 균등 {config.WEIGHT_DEFAULT} 고정)")
    print("    history = 최근 시청 video_emb 평균 풀링(features.pad_history로 길이 "
          f"{config.MAX_WATCH_HISTORY} 패딩)")

    print("\n[3] 최종 타워/DNN 입력 (임베딩 concat 후 차원)")
    print(bar)
    print(f"    Item 타워  = video_emb ⊕ channel_emb ⊕ category_emb ⊕ item_numeric "
          f"= {config.ITEM_TOWER_INPUT_DIM}d (카테고리 종수와 무관)")
    print("    Query 타워 = seed(zero, 홈피드) ⊕ history평균 ⊕ user_base(K+1) ⊕ weights(K)  "
          "= 데이터 의존(K로 도출)")
    print("    RankingDNN = 후보 item(임베딩 ⊕ numeric) ⊕ history평균 ⊕ user_base(K+1) ⊕ weights(K)  "
          "= 데이터 의존(K로 도출)")
    print("  → 검색(TwoTower): query·item 내적으로 후보 정렬 / 랭킹(DNN): exp(logit)=기대 시청시간")


def eda_kuairand(raw_dir: Path) -> None:
    files = sorted(raw_dir.rglob("*.csv"))
    print(KUAIRAND_OVERVIEW)
    if not files:
        print(f"\n표 파일 없음: {raw_dir}")
        return
    print(f"\n발견된 CSV {len(files)}개:")
    for f in files:
        print(" -", f.relative_to(raw_dir))
    for f in files:
        _peek(f, _read_csv(f), raw_dir, _kuairand_cols(f.name))
    _print_kuairand_pipeline()


# ─────────────────────────────────────────────────────────────────────────────
# KuaiRec
# ─────────────────────────────────────────────────────────────────────────────
KUAIREC_OVERVIEW = """\
[데이터셋 개요] KuaiRec 2.0
- 출처: Kuaishou 공개 데이터셋. 핵심 특징은 **fully-observed(거의 완전 관측) user-item 행렬** —
  small_matrix는 약 1,411 유저 × 3,327 영상의 거의 모든 조합에 시청 신호가 있어(결측 거의 없음)
  추천 비편향 평가에 드물게 적합하다.
- 두 행렬: big_matrix(대규모·희소, 학습용) + small_matrix(완전관측·dense, 평가용).
  핵심 신호는 watch_ratio(재생/영상 길이). 명시적 좋아요 신호는 없다.
- 부가: item_categories(태그), item_daily_features(영상 일별 메타+통계),
  kuairec_caption_category(캡션/3단계 카테고리), social_network(친구 관계), user_features(유저 속성).

⚠️ 주의: big_matrix.csv는 약 1.1GB(1,250만 행)이라 전체를 읽어 info()를 내는 데
수십 초 + 수 GB 메모리가 걸릴 수 있다(small_matrix도 388MB). 잠시 기다릴 것.

이 EDA는 위 각 CSV에 대해 info() / 컬럼 설명 / head() / describe()를 차례로 출력한다."""

KUAIREC_MATRIX_COLS = {  # big_matrix.csv, small_matrix.csv 공통
    "user_id": "유저 ID",
    "video_id": "영상 ID",
    "play_duration": "재생 시간 (ms)",
    "video_duration": "영상 길이 (ms)",
    "time": "상호작용 시각 (사람이 읽는 문자열)",
    "date": "날짜 (YYYYMMDD)",
    "timestamp": "유닉스 타임스탬프 (초)",
    "watch_ratio": "시청 비율 = play_duration/video_duration (>=2.0이면 길이의 2배 시청)",
}

KUAIREC_ITEM_CATEGORIES_COLS = {
    "video_id": "영상 ID",
    "feat": "카테고리 태그 ID 리스트 (예 [8], [27, 9])",
}

KUAIREC_CAPTION_COLS = {
    "video_id": "영상 ID",
    "manual_cover_text": "수동 커버(썸네일) 텍스트",
    "caption": "영상 캡션/설명 텍스트",
    "topic_tag": "주제 태그",
    "first_level_category_id": "1단계(대) 카테고리 ID",
    "first_level_category_name": "1단계(대) 카테고리 이름",
    "second_level_category_id": "2단계(중) 카테고리 ID",
    "second_level_category_name": "2단계(중) 카테고리 이름",
    "third_level_category_id": "3단계(소) 카테고리 ID",
    "third_level_category_name": "3단계(소) 카테고리 이름",
}

KUAIREC_SOCIAL_COLS = {
    "user_id": "유저 ID",
    "friend_list": "친구(상호 팔로우) 유저 ID 리스트",
}

KUAIREC_DAILY_META_COLS = {  # item_daily_features.csv 앞부분(이후 통계는 _VIDEO_STAT_COLS)
    "video_id": "영상 ID",
    "date": "통계 집계 날짜 (YYYYMMDD, 일별 레코드)",
    "author_id": "작성자(채널) ID",
    "video_type": "영상 유형 (NORMAL/AD 등)",
    "upload_dt": "업로드 날짜",
    "upload_type": "업로드 방식/유형",
    "visible_status": "공개 상태",
    "video_duration": "영상 길이 (ms)",
    "video_width": "가로 해상도(px)",
    "video_height": "세로 해상도(px)",
    "music_id": "배경음악 ID",
    "video_tag_id": "대표 태그 ID",
    "video_tag_name": "대표 태그 이름",
}


def _kuairec_cols(name: str) -> dict[str, str]:
    if name in ("big_matrix.csv", "small_matrix.csv"):
        return KUAIREC_MATRIX_COLS
    if name == "item_categories.csv":
        return KUAIREC_ITEM_CATEGORIES_COLS
    if name == "item_daily_features.csv":
        return {**KUAIREC_DAILY_META_COLS, **_VIDEO_STAT_COLS}
    if name == "kuairec_caption_category.csv":
        return KUAIREC_CAPTION_COLS
    if name == "social_network.csv":
        return KUAIREC_SOCIAL_COLS
    if name == "user_features.csv":
        return _USER_FEATURE_COLS
    return {}


def eda_kuairec(raw_dir: Path) -> None:
    files = sorted(raw_dir.rglob("*.csv"))
    print(KUAIREC_OVERVIEW)
    if not files:
        print(f"\n표 파일 없음: {raw_dir}")
        return
    print(f"\n발견된 CSV {len(files)}개:")
    for f in files:
        print(" -", f.relative_to(raw_dir))
    for f in files:
        _peek(f, _read_csv(f), raw_dir, _kuairec_cols(f.name))


# ─────────────────────────────────────────────────────────────────────────────
# 나머지 데이터셋 — 스텁(추후 구현)
# ─────────────────────────────────────────────────────────────────────────────
def eda_mind(raw_dir: Path) -> None:
    print("mind EDA 아직 미구현")


def eda_mts_kion(raw_dir: Path) -> None:
    print("mts_kion EDA 아직 미구현")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True, choices=DATASETS)
    args = ap.parse_args()

    raw_dir = Path(__file__).resolve().parent / args.dataset / "raw"
    print(f"===== EDA: {args.dataset}  (raw={raw_dir}) =====")
    match args.dataset:
        case "kuairand":
            eda_kuairand(raw_dir)
        case "kuairec":
            eda_kuairec(raw_dir)
        case "mind":
            eda_mind(raw_dir)
        case "mts_kion":
            eda_mts_kion(raw_dir)


if __name__ == "__main__":
    main()
