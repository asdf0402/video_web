# video_web

**사용자가 직접 조작할 수 있는 추천 시스템**을 중심으로 한 영상 웹 애플리케이션입니다. 일반적인 영상 플랫폼 기능을 갖추되, 홈 피드를 만드는 추천 알고리즘을 사용자가 직접 들여다보고 조정할 수 있게 만드는 것이 목표입니다.

| 항목 | AS-IS | TO-BE |
|---|---|---|
| 사용자 벡터 | 계정 하나에 묶인 취향 | 한 계정 안에서 여러 사용자 벡터 선택·전환 |
| 추천 가중치 | 사용자가 직접 조절하기 어려움 | 카테고리별 가중치 직접 조절 |

상단의 프로파일(예: **코딩**)을 누르면 카테고리별 추천 가중치를 조절할 수 있습니다.

![코딩 프로파일을 눌러 카테고리별 가중치 조절 패널을 연 화면](docs/images/category-weights.png)

*실제 페이지 UI에 mock 데이터를 넣어 촬영한 데모 화면입니다. 썸네일 사진은 Wikimedia Commons의 CC0 사진(원출처 Unsplash)입니다.*

기존 영상 플랫폼의 추천 알고리즘은 블랙박스로 동작합니다. 이 프로젝트는 사용자가 자신의 피드를 결정하는 요소(관심 카테고리 · 가중치 · 노출 빈도 · 필터 등)를 직접 조정할 수 있도록 하는 것을 지향합니다. 또한 한 계정 안에 여러 개의 추천 알고리즘을 두고 상황에 따라 바꿔 쓸 수 있게 하는 것을 목표로 합니다. 검색 · 영상 그리드 · 카테고리 · 구독 · 라이브러리 등 모든 기능은 이 추천 시스템을 중심으로 설계됩니다.

- **가중치 직접 조절** — 15개 카테고리에 0~10 가중치를 매기면 홈 피드가 그대로 재조정됩니다.
- **피드백 반영** — 「관심 없음」 · 「더 보기」 신호가 바로 추천에 반영
- **알고리즘 프로파일** — 여러 추천 설정을 저장하고 상황에 따라 전환

## 주요 기능

- **계정** — 회원가입 / 로그인 / 로그아웃, JWT를 httponly 쿠키로 발급. refresh 토큰은 서버측 세션(`jti`)으로 관리되어 실제로 회전하고, 로그아웃·비밀번호 변경 시 폐기됩니다.
- **채널** — 사용자당 채널 1개, 채널 소개/아바타 편집, 구독/구독취소, 채널 관리 화면
- **업로드 & 변환** — 업로드 즉시 접수(`202`)하고 백그라운드에서 ffmpeg로 1080/720/480/360p 변환 + 썸네일 자동 추출 (업스케일 없음)
- **재생** — 화질 전환, presigned URL 만료 시 자동 재발급, 변환 중인 영상은 상태 오버레이 후 완료 시 자동 반영
- **상호작용** — 좋아요, 댓글, 재생목록(생성/추가/삭제), 시청기록 및 이어보기
- **홈 피드** — 개인화 추천 피드, 카테고리 칩 필터, 무한 스크롤

남은 작업은 [`docs/ToDoList.md`](docs/ToDoList.md)에 정리돼 있습니다.

## 기술 스택

- **백엔드** — Python 3.13, FastAPI, SQLModel / SQLAlchemy
- **저장소** — PostgreSQL(관계 데이터), MinIO(S3 호환 오브젝트 스토리지), MongoDB(문서)
- **인증** — python-jose(JWT) + passlib[bcrypt], slowapi 레이트 리밋
- **미디어** — 시스템 `ffmpeg` / `ffprobe`, Pillow(기본 아바타 생성)
- **추천** — PyTorch. 서빙 전용이며, torch나 학습 산출물이 없으면 앱은 최신순 피드로 그대로 동작합니다.
- **프론트엔드** — 순수 HTML/CSS/JS. 프레임워크도 번들러도 없고 빌드 단계가 없습니다.
- **테스트** — pytest

## 시작하기

```bash
# 1) 저장소 3종 기동 (postgres:16 / minio / mongo:7)
docker compose up -d

# 2) 가상환경 + 의존성
source .video_web/bin/activate
pip install -r requirements.txt
sudo apt install -y ffmpeg          # 영상 변환에 필요

# 3) .env 작성

# 4) 실행
uvicorn video_web_src.backend.main:app --reload
```

첫 기동 시 `lifespan`이 테이블 생성 · 기본 카테고리 시드 · MongoDB 인덱스 · MinIO 버킷 생성 · 중단된 변환 작업 회수를 알아서 처리합니다. 별도 마이그레이션 단계는 아직 없습니다.

## 아키텍처

```
video_web_src/
  backend/
    main.py           앱 진입점 — lifespan 초기화, 예외 핸들러, 라우터 등록
    web/              라우터 (얇게 유지, 서비스가 만든 dict를 그대로 반환)
    services/         비즈니스 로직
    data/             저장소 접근 — 한 함수는 한 저장소만 건드림
      database_init/  PostgreSQL 엔진 / Mongo 클라이언트 / MinIO 클라이언트
      tables/         SQLModel 테이블
      docs/           MongoDB 문서 스키마
    recommend_system/ 추천 시스템
      core/           학습·추론 공통 모델·피처·설정·산출물 경로
      training/       데이터 추출·학습·export (별도 실행)
      inference/      산출물 로딩·검색·랭킹 추론
      test/           공개 데이터셋 벤치마크·EDA·ML 스모크 테스트
    model/            요청/응답 Pydantic 모델
  frontend/           HTML/CSS/JS — /static/ 으로 서빙
tests/                pytest
docs/                 API 명세 / DB 구조 / 할 일 목록
```

저장소는 셋으로 나뉩니다.

- **PostgreSQL** — 유저 · 채널 · 영상 · 화질 변형 · 카테고리 · 재생목록 · 구독 · 좋아요 · refresh 세션
- **MinIO** — 원본/변환 영상, 썸네일, 아바타. 클라이언트에는 presigned URL로 내려줍니다.
- **MongoDB** — 댓글, 시청기록

## 추천 시스템

**1단계 검색(Two-Tower)** — Sampling-Bias-Corrected Neural Retrieval(2019) 기반.
in-batch negatives에 logQ 보정을 적용해 인기 편향을 완화합니다.

**2단계 랭킹(DNN)** — Deep Neural Networks for YouTube Recommendations(RecSys 2016) 기반.
weighted logistic regression으로 시청시간을 가중해, 서빙 점수 exp(logit)이 기대 시청시간이 됩니다.

**최종 재랭킹** — `ranking_score × softmax(user_weights / T)[category]`.
온도 T는 환경변수로 조정 가능해 재학습 없이 개인화 강도를 바꿀 수 있습니다.

학습과 서빙이 동일한 `nn.Module` 정의를 공유하므로 구조 드리프트가 발생하지 않습니다.
카테고리 순서가 어긋나면 로드를 거부하고 폴백합니다.

자세한 내용과 학습 방법은 [`video_web_src/backend/recommend_system/README.md`](video_web_src/backend/recommend_system/README.md)에 있습니다.

## 테스트

```bash
source .video_web/bin/activate
python -m pytest
```

## 문서

| 문서 | 내용 |
|---|---|
| [`docs/API.md`](docs/API.md) | 엔드포인트 명세 |
| [`docs/DATABASE.md`](docs/DATABASE.md) | PostgreSQL·MongoDB·MinIO 데이터 구조 |
| [`docs/ToDoList.md`](docs/ToDoList.md) | 남은 작업과 우선순위 |
| [`video_web_src/backend/recommend_system/README.md`](video_web_src/backend/recommend_system/README.md) | 추천 모델 학습 파이프라인 |
| [`video_web_src/backend/recommend_system/test/README.md`](video_web_src/backend/recommend_system/test/README.md) | 공개 데이터셋(KuaiRand 등) 오프라인 평가 |
| [`CLAUDE.md`](CLAUDE.md) | 코드 작업용 상세 가이드 |
