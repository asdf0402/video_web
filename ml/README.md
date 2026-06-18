# 추천 모델 학습 파이프라인 (`ml/`)

YouTube식 2단계 추천의 **오프라인 학습** 코드. 모델 정의·피처·카테고리 순서는 웹 서비스와
공유한다(`video_web_src/backend/recommender/`). 학습은 여기서 돌리고, 산출물(state_dict +
아이템 임베딩)을 서비스에 배포하면 서빙이 같은 구조로 `load_state_dict` 해서 추론한다.

- **검색(retrieval)**: Two-Tower (2019, Sampling-Bias-Corrected). in-batch negatives + logQ 보정.
- **랭킹(ranking)**: DNN (2016). 시청시간(log1p) 회귀.
- 두 모델 모두 user tower / 랭킹 입력에 **15차원 카테고리 가중치**가 concat된다.

## 설치

```bash
pip install -r ml/requirements.txt
```

웹 앱과 동일한 `.env`(`POSTGRESQL_URL`, `MONGO_URL`)가 필요하다.

## 실행 (리포지토리 루트에서)

순서대로 실행한다:

```bash
python -m ml.train_two_tower   # user_tower.pt, item_embeddings.pt, item_ids.json 생성
python -m ml.train_ranking     # ranking_model.pt 생성
python -m ml.export            # meta.json 작성 + 번들 검증
```

산출물은 기본적으로 `ml/artifacts/`(gitignore)에 생성된다. 위치는 환경변수
`RECOMMENDER_ARTIFACT_DIR`로 바꿀 수 있다(서빙도 같은 변수를 읽는다).

## 서빙 연동

서비스는 `RECOMMENDER_ARTIFACT_DIR`(기본 `ml/artifacts/`)의 번들을 로드한다:

```
meta.json  item_embeddings.pt  item_ids.json  user_tower.pt  ranking_model.pt
```

- 서빙은 `meta.json.category_order`가 현재 `recommender/config.py`의 `DEFAULT_CATEGORIES`와
  **동일한지 검증**한다. 다르면(카테고리 추가/순서 변경) 로드를 거부하고 최신순 피드로 폴백한다.
  → 카테고리 목록을 바꾸면 **재학습 후 재배포**해야 한다.
- 산출물이 없거나 torch 미설치면 서비스는 그냥 최신순 피드로 동작한다(임시 추천기 없음).

## 최종 점수

서빙은 랭킹 DNN 점수에 카테고리 가중치 softmax를 곱해 재랭킹한다:

```
final(video) = ranking_score(video) × softmax(weights / T)[video의 카테고리 인덱스]
```

`T`(온도)는 서비스의 `RECOMMEND_TEMPERATURE`(기본 3.0). 학습과 무관하게 런타임에 조정 가능.
