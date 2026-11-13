# 공개 데이터셋 벤치마크 (`video_web_src/backend/recommend_system/test/`)

앱이 실제 서빙하는 추천 모델(`../core/models.py`의 `TwoTower`·`RankingDNN`)을 공개
추천 데이터셋(KuaiRand 등)에서 오프라인 평가한다. 데이터셋 차이는 `data.py`의 로더가
표준 포맷으로 흡수하므로, 학습/평가 코드는 데이터셋과 무관하게 동작한다.

## 1) EDA — 원본 들여다보기

선택한 데이터셋의 `raw/` 밑 모든 표 파일을 재귀로 찾아 `head()`/`info()`/컬럼 설명을 출력하고,
KuaiRand는 끝에 **원본 컬럼 → 표준 포맷 → 모델 입력 벡터** 변환 계약까지 설명한다.

```bash
python -m video_web_src.backend.recommend_system.test.eda --dataset kuairand
# --dataset {kuairand|kuairec|mind|mts_kion}  (raw 폴더 = video_web_src/backend/recommend_system/test/<dataset>/raw)
```

## 2) benchmark — 학습 + 평가 (단일 명령)

로드 → 피처 엔지니어링 → 학습 → 평가를 한 번에 수행한다(산출물 저장 없이 인메모리).

```bash
# 검색(retrieval): leave-last-out 홀드아웃 → recall@k / ndcg@k / mrr
python -m video_web_src.backend.recommend_system.test.benchmark --model two_tower --dataset kuairand

# 랭킹(weighted LR): 홀드아웃 양성 vs 샘플 음성 → auc / gauc
python -m video_web_src.backend.recommend_system.test.benchmark --model ranking --dataset kuairand

# 옵션: --epochs N(기본 two_tower=10/ranking=20) --batch-size --lr --device --sample N
#       --sample 은 로그 행 수를 캡해 빠른 스모크 테스트에 쓴다.
python -m video_web_src.backend.recommend_system.test.benchmark --model two_tower --dataset kuairand --epochs 1 --sample 50000
```

- `--model two_tower`: zero-seed next-item 쌍 + in-batch negatives(logQ 보정)로 학습,
  전체 아이템 스코어링으로 홀드아웃 순위 → **recall@{10,50,100} / ndcg@k / mrr**.
- `--model ranking`: 시청=양성(시청시간 가중) + 미시청 음성으로 weighted LR 학습 → **auc / gauc**.
- 현재 **kuairand만 구체 구현**. kuairec/mind/mts_kion은 호출 시 `NotImplementedError`(추후 확장).

## 폴더 구조

```
video_web_src/backend/recommend_system/test/
  eda.py                 # EDA 진입점 (--dataset X → raw 표 head/info + 피처 파이프라인 설명)
  data.py                # 데이터셋 로더(load_kuairand) + 공통 헬퍼(vocab/split/item_index/...)
  test_smoke.py          # 합성 데이터로 모델·산출물 로드 검증
  benchmark.py           # 학습+평가 진입점 (--model X --dataset Y)
  kuairand/raw/          # 데이터셋별 원본 (gitignore)
  kuairec/raw/
  mind/raw/
  mts_kion/raw/
```

`video_web_src/backend/recommend_system/test/*/raw/`는 gitignore된다. 벤치마크 의존성은 `../training/requirements.txt`로 설치한다.

## 데이터 받기 (Zenodo, 리포지토리 루트에서)

```bash
# KuaiRec (~412MB) → kuairec/raw/
mkdir -p video_web_src/backend/recommend_system/test/kuairec/raw && cd video_web_src/backend/recommend_system/test/kuairec/raw
wget https://zenodo.org/records/18164998/files/KuaiRec.zip
unzip -q KuaiRec.zip
cd -

# KuaiRand-Pure (~45MB) → kuairand/raw/
mkdir -p video_web_src/backend/recommend_system/test/kuairand/raw && cd video_web_src/backend/recommend_system/test/kuairand/raw
wget https://zenodo.org/records/10439422/files/KuaiRand-Pure.tar.gz
tar xzf KuaiRand-Pure.tar.gz
cd -
```

MTS Kion · MIND도 받은 원본을 각 `video_web_src/backend/recommend_system/test/<dataset>/raw/` 아래 풀면 같은 명령으로
바로 동작한다(`eda.py`는 데이터셋 고유 지식 없이 raw 밑 표 파일을 통째로 훑는다).
