# 공개 데이터셋 학습/평가 (`ml/datasets/`)

앱 DB가 비어 있어도 추천 파이프라인(Two-Tower 검색 + Ranking DNN)을 **공개 데이터셋으로
학습·평가**하기 위한 실험용 코드. 프로덕션 학습(`ml/train_*.py`, 앱 PostgreSQL/Mongo
소스)은 건드리지 않는다 — 모델·피처·헬퍼만 재사용하고, 데이터 출처를 어댑터로 바꾼다.

지원: **KuaiRec**(small_matrix) · **KuaiRand-Pure**. (예정: MTS Kion · MIND)

## 폴더 구조

**데이터셋별 폴더가 자기완결형**이다 — adapter/eda/run/train/evaluate + 자기 artifacts를
각자 가진다. `common.py`만 루트에서 공유한다. 새 데이터셋은 같은 폴더 패턴을 복사하고
`adapter.py`만 구현하면 된다.

```
ml/datasets/
  common.py            # RecData 계약, tag 해싱, leave-last-out (유일한 루트 공유)
  raw/                 # 원본 CSV (gitignore)
  kuairec/             # 자기완결형 패키지
    adapter.py         #   load() → RecData (small_matrix)
    eda.py             #   EDA (원천 신호 + RecData 분포)
    run.py             #   엔드투엔드 학습+평가 러너
    train.py evaluate.py  # Two-Tower/Ranking 학습·평가 (각 폴더에 복제)
    artifacts/         #   이 데이터셋 산출물만 (gitignore)
  kuairand/
    adapter.py eda.py run.py train.py evaluate.py artifacts/
    # eda.py = 6 CSV head/info 점검 + Two-Tower 벡터셋 빌더(아래)
  mts_kion/            # ⚠ 스텁 — adapter.py TODO 구현 필요
    adapter.py eda.py run.py train.py evaluate.py artifacts/
  mind/                # ⚠ 스텁 — adapter.py TODO 구현 필요
    adapter.py eda.py run.py train.py evaluate.py artifacts/
```

각 `<dataset>/__init__.py`가 `adapter.load`를 `load`로 재노출한다. `run`/`eda`는 자기 폴더의
`adapter`·`train`·`evaluate`만 임포트하므로 데이터셋끼리 독립적이다. `artifacts/`는
데이터셋별로 분리돼 전역 `ml/artifacts/`(프로덕션 서빙용)와 섞이지 않는다.

> 설계 메모: `train.py`/`evaluate.py`는 의도적으로 폴더마다 **동일 복제**한다(데이터셋별로
> 학습 로직을 자유롭게 갈라치기 위해). 공유 모델·피처 코어는 `video_web_src/...recommender`와
> `ml/train_*.py`에서 import하므로 모델 정의 자체가 중복되지는 않는다.

## 데이터 받기 (Zenodo, 리포지토리 루트에서)

```bash
mkdir -p ml/datasets/raw && cd ml/datasets/raw

# KuaiRec (~412MB)
wget https://zenodo.org/records/18164998/files/KuaiRec.zip
unzip -q KuaiRec.zip

# KuaiRand-Pure (~45MB)
wget https://zenodo.org/records/10439422/files/KuaiRand-Pure.tar.gz
tar xzf KuaiRand-Pure.tar.gz
```

`ml/datasets/raw/`·`ml/datasets/*/artifacts/`는 gitignore된다. 어댑터는 CSV를 이름으로
재귀 탐색하므로 압축 해제 후 폴더 구조가 조금 달라도 동작한다.

**MTS Kion · MIND**(예정)도 받은 원본을 `ml/datasets/raw/` 아래 풀면 된다. 두 어댑터는
아직 스텁이라 기대 파일·매핑이 각 `<dataset>/adapter.py` docstring에 적혀 있다 — 그 TODO를
채우면 같은 `run`/`eda`로 바로 동작한다.


## EDA (학습 전 점검)

데이터셋마다 자기 `eda.py`를 가진다. KuaiRec은 분포 점검, KuaiRand는 그에 더해
Two-Tower 벡터셋까지 만든다(다음 절).

```bash
python -m ml.datasets.kuairec.eda  --raw ml/datasets/raw
python -m ml.datasets.kuairand.eda --raw ml/datasets/raw   # 아래 절 참고(벡터셋도 생성)
```

`kuairec.eda`는 matplotlib 없이 텍스트로만 출력한다(헤드리스 OK). 두 층을 찍는다:

1. **원천 신호 — 양성 라벨 임계값 점검**: KuaiRec `watch_ratio` 분위수 + 임계값별
   양성 비율(0.5/1.0/2.0/5.0), KuaiRand `is_click`/`is_like`/`long_view`… 양성률과
   `play/duration` 분포. → 어댑터의 양성 정의(`watch_ratio≥2.0`, `is_click==1`)가
   타당한지 확인용.
2. **RecData 계약 — 학습 입력 형태**: 세 표의 `df.info()` 요약(컬럼·dtype·non-null·
   결측·메모리), 상호작용 행렬 밀도, 유저/영상별 양성 수 롱테일(leave-last-out에서
   빠지는 1건 유저 수 포함), 15슬롯 카테고리 히스토그램, duration/view/like 분포, 시간 범위.

읽을 때 주의:
- **카테고리 분포 불균형은 인공물**이다 — `tag % 15` 결정적 해싱 결과라 의미 없음.
- **KuaiRec `view_count`는 거의 상수**(small_matrix가 fully-observed라 모든 유저가 모든
  영상을 봄) — 피처로서 정보량이 사실상 0.
- KuaiRec은 조밀(밀도 ~4.6%)·소규모(1.4K user/3.3K video), KuaiRand는 희소(~0.4%)·
  대규모(27K user/7.6K video)·실제 다신호. 절대 수치 비교보다 상대 비교용.

`df.info()` 원본 포맷이 필요하면:

```python
from ml.datasets import kuairec
data = kuairec.load("ml/datasets/raw")
data.videos.info(); data.history.info(); data.likes.info()
```

## KuaiRand 정밀 EDA + Two-Tower 벡터셋 (`kuairand/eda.py`)

KuaiRand 6개 CSV를 하나씩 `head()`+`info()`로 점검하고, 그걸 조인·피처엔지니어링해
**Two-Tower 두 타워가 바로 먹는 벡터 데이터셋 2개**를 만든다. 피처 계약은 학습/서빙 공유
코어(`recommender/features.py`, `config.py`)를 그대로 따른다.

```bash
python -m ml.datasets.kuairand.eda --raw ml/datasets/raw --logs standard
# --logs {standard|random|all}  기본 standard(실제 추천 분포)
# --no-inspect  head/info 점검 생략하고 벡터셋만 빌드
```

산출물 → `ml/datasets/kuairand/artifacts/` (CSV):

| 파일 | 행(standard) | 의미 |
|------|--------------|------|
| `two_tower_video_vector_dataset.csv` | ~7.6K × 11 | **item 타워 입력** — 영상 1개=1행. video/channel **임베딩 인덱스** ⊕ category ⊕ `item_numeric`(log view/like/duration) |
| `two_tower_user_vector_dataset.csv` | ~27K × 83 | **query 타워 입력**(zero-seed 홈피드형) — 유저 1명=1행. `user_base`(16) ⊕ weights(15, 균등) ⊕ 최신순 시청 시퀀스 인덱스(50 패딩) |

피처 메모:
- **ID는 피처로 풀지 않고 임베딩 인덱스로 매핑**한다(`build_vocabs`) — 모델 안 `nn.Embedding`이 담당.
- `user_base` = 좋아요 카테고리 히스토그램(15, 합=1) ⊕ log1p(총 좋아요). likes=`is_like==1`.
- 시청 시퀀스 = `is_click==1`을 최신순 50개 패딩(`pad_history`, 0=pad). 데이터셋엔 유저 카테고리
  가중치가 없어 weights는 균등(0.5).
- **`--logs standard`가 기본** — standard(클릭 ~46%)/random(~18%)은 노출 방식이 달라 섞으면
  통계가 왜곡된다. 편향 없는 평가셋은 `--logs random`으로 따로 만든다.
- 학습엔 (유저, 양성영상) 쌍도 필요한데 `user_vector`의 `hist_*` 시퀀스로 next-item 복원하거나
  별도 pairs로 뽑는다. `run`(아래)은 이 과정을 `RecData`에서 자동으로 한다.


## 실행 (학습+평가)

데이터셋 폴더의 `run`을 직접 부른다:

```bash
python -m ml.datasets.kuairec.run
python -m ml.datasets.kuairand.run
# 옵션: --raw <dir> --tt-epochs 10 --rank-epochs 20 --no-eval --out <dir>
# python -m ml.datasets.mts_kion.run / mind.run  ← adapter.py 구현 후 동작
```

흐름: `adapter.load()` → leave-last-out 분할 → Two-Tower/Ranking 학습(train 절반) →
검색·랭킹 평가 → 그 폴더의 `artifacts/`에 산출물 + `eval_report.json`.


## 데이터 계약 (`common.RecData`)

어댑터는 출처와 무관하게 같은 스키마를 만든다 (= `ml/data_extraction.py`와 동일):

| 표 | 컬럼 |
|----|------|
| videos | video_id, channel_id, category_name, category_index, duration_sec, view_count, like_count |
| history | user_id, video_id, position_sec, watched_at |
| likes | user_id, video_id |
| weights_by_user | dict[user_id → 15-int], 없으면 균등 |

### 매핑 가정 (벤치마크용)

- **양성(history)** — KuaiRec: `watch_ratio ≥ 2.0`(유효 시청). KuaiRand: `is_click == 1`.
- **좋아요(likes)** — KuaiRec: 유효 시청과 동일(명시 신호 없음). KuaiRand: `is_like == 1`(실제 신호).
- **채널** ← author_id. **카테고리** ← 데이터셋 태그 첫 값을 15슬롯으로 결정적 해싱(`tag % 15`).
  앱의 한국어 카테고리 의미와는 **무관한 합성값** — 임베딩/히스토그램 입력일 뿐이다.
- **카테고리 가중치**는 균등(중립). 데이터셋엔 유저 가중치가 없다.

## 평가 지표

- **검색(Two-Tower)** — 각 유저의 query(zero-seed, history=학습 시퀀스)로 전체 아이템
  스코어 → 홀드아웃 1건의 순위로 **Recall@K / NDCG@K (K=10/50/100) / MRR**. 학습에서
  본 아이템은 마스킹.
- **랭킹(DNN)** — 홀드아웃 양성 1 vs 미시청 음성 N(기본 100)을 스코어 → **AUC**(전역) +
  **GAUC**(유저별 AUC를 양성 수로 가중 평균).

> 주의: 카테고리·채널 의미가 합성이라 절대 수치는 데이터셋 논문 SOTA와 직접 비교하기보다,
> **파이프라인이 학습되는지 + 상대 비교(데이터셋/하이퍼파라미터 간)** 용도로 본다.
