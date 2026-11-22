# 추천 시스템 (`backend/recommend_system/`)

YouTube식 2단계 추천의 공통 코어, 오프라인 학습, 추론, 성능 테스트를 한 패키지에서 관리한다.
모델 정의·피처·카테고리 순서는 `core/`를 통해 공유한다. 학습 산출물(state_dict + 아이템
임베딩 + vocab)을 서비스에 배포하면 추론이 같은 구조로 `load_state_dict` 한다.

- `core/` — 공유 모델·피처·설정, 산출물 디렉터리 규칙.
- `training/` — 데이터 추출, Two-Tower/랭킹 학습, 빈도 추정기, export, 학습용 의존성.
- `inference/` — 번들 로딩, 후보 검색·랭킹, 모델 부재 시 폴백.
- `test/` — 공개 데이터셋 로더·벤치마크·EDA와 합성 데이터 스모크 테스트.

학습은 별도 명령·프로세스로 실행한다. 웹은 `inference/`와 필요한 `core/` 모듈만 사용하며,
패키지 import가 학습 코드를 실행하거나 pandas 같은 학습 전용 의존성을 로드하지 않는다.
HTTP 라우터·DB 접근·사용자 가중치와 피드 조립은 기존 backend 계층에서 이 패키지를 호출한다.

- **학습 ID 임베딩**: video_id/channel_id/category를 학습되는 `nn.Embedding`으로 표현한다
  (one-hot 대체). vocab(video_id/channel_id→인덱스)은 `data_extraction.build_vocabs`가
  결정적으로 만들어 두 학습 스크립트·서빙이 공유한다(0=pad/unknown).
- **검색(retrieval)**: Two-Tower (2019, Sampling-Bias-Corrected). in-batch negatives + logQ 보정.
  쿼리 타워(2019 그림) = **seed 영상 피처 ⊕ 유저 past-watch 시퀀스 ⊕ user_base ⊕ 카테고리
  가중치**. 학습은 시청 시퀀스의 next-item 쌍(seed=직전 시청, 일부 seed dropout으로 zero-seed)
  + 좋아요 쌍(zero-seed)을 함께 쓴다. video/channel/category 임베딩은 query/item 타워가 공유.
- **랭킹(ranking)**: DNN (2016). **weighted logistic regression** — positive(시청)는 시청시간
  가중, negative(비시청 샘플)는 가중 1. 서빙 score = `exp(logit)`(기대 시청시간). 자체 임베딩 보유.
- 두 모델 모두 입력에 **15차원 카테고리 가중치**가 concat된다.

## 설치

```bash
pip install -r video_web_src/backend/recommend_system/training/requirements.txt
```

웹 앱과 동일한 `.env`(`POSTGRESQL_URL`, `MONGO_URL`)가 필요하다.

## 실행 (리포지토리 루트에서)

순서대로 실행한다:

```bash
python -m video_web_src.backend.recommend_system.training.train_two_tower
python -m video_web_src.backend.recommend_system.training.train_ranking
python -m video_web_src.backend.recommend_system.training.export
```

산출물은 기본적으로 `video_web_src/backend/recommend_system/artifacts/`(gitignore)에 생성된다. 위치는 환경변수
`RECOMMENDER_ARTIFACT_DIR`로 바꿀 수 있다(서빙도 같은 변수를 읽는다).

기존 `ml/artifacts/` 번들은 새 기본 디렉터리로 옮기거나, 학습·서빙 환경 모두에서
`RECOMMENDER_ARTIFACT_DIR`를 기존 번들의 절대 경로로 지정하면 재학습 없이 사용할 수 있다.
이미 받은 공개 데이터셋은 기존 `ml/benchmarks/<dataset>/raw/`의 파일을
`video_web_src/backend/recommend_system/test/<dataset>/raw/`로 옮긴다.

## 서빙 연동

서비스는 `RECOMMENDER_ARTIFACT_DIR`(기본 `recommend_system/artifacts/`)의 번들을 로드한다:

```
meta.json  two_tower.pt  ranking_model.pt  item_embeddings.pt  item_ids.json
video_vocab.json  channel_vocab.json
```

홈 피드는 seed 없이(zero-seed) 쿼리 타워로 검색한다. 쿼리 타워에는 seed 슬롯이 남아 있어
(학습됨) 현재 영상을 seed로 넣어 검색하는 것도 가능하지만, 웹 앱은 현재 zero-seed 홈 피드만
서빙한다(플레이어 "관련 영상" 엔드포인트는 없다).

- 서빙은 `meta.json.category_order`가 현재 `core/config.py`의 `DEFAULT_CATEGORIES`와
  **동일한지 검증**한다. 다르면(카테고리 추가/순서 변경) 로드를 거부하고 최신순 피드로 폴백한다.
  → 카테고리 목록을 바꾸면 **재학습 후 재배포**해야 한다.
- 산출물이 없거나 torch 미설치면 서비스는 그냥 최신순 피드로 동작한다(임시 추천기 없음).

## 최종 점수

서빙은 랭킹 DNN 점수에 카테고리 가중치 softmax를 곱해 재랭킹한다:

```
final(video) = ranking_score(video) × softmax(weights / T)[video의 카테고리 인덱스]
```

`T`(온도)는 서비스의 `RECOMMEND_TEMPERATURE`(기본 3.0). 학습과 무관하게 런타임에 조정 가능.

## 테스트

웹 테스트는 리포지토리 루트의 `tests/`에서 기존처럼 실행한다:

```bash
python -m pytest
```

학습 환경에서 합성 데이터로 모델 출력과 산출물 저장·추론 로드 왕복을 점검한다:

```bash
python -m video_web_src.backend.recommend_system.test.test_smoke
```

공개 데이터셋 성능 테스트와 원본 데이터 배치는 [`test/README.md`](test/README.md)를 참고한다.
