# 프로젝트 비판적 평가 리포트

> 작성일: 2026-08-07 · 대상 브랜치: `claude/cool-keller-a3d44t`
> 범위: 백엔드(FastAPI, ~9.5k LOC) · 프론트엔드(순수 HTML/CSS/JS, ~7.7k LOC) · 추천(recommender/ + ml/) · 테스트(206개 함수)
> 톤: 요청에 따라 **비판적·냉정하게**. 잘한 부분도 근거가 있을 때만 인정한다.

---

## 총평 (냉정하게)

엔지니어링 **완성도(공학적 품질)는 이 규모의 1인 프로젝트로서는 상위 5% 수준**이다. 계층 분리, refresh 토큰 회전, cross-store 정리 순서, 캐시 워밍, 자기고백형 `FUTURE` 주석까지 — 대부분의 결정에 이유가 있고 문서화돼 있다.

그러나 **냉정한 진실은 하나다: 이 프로젝트의 존재 이유(=사용자가 직접 조작하는 추천)가 실제로는 작동하지 않는다.** README가 1번으로 내세우는 "가중치를 조절하면 홈 피드가 재조정된다"는, 학습된 torch 산출물이 없으면 **코드 경로 자체를 타지 않는다**(아래 2장 B1). 나머지 두 기둥("피드백 반영", "알고리즘 프로파일 전환")은 아직 코드가 없다. 즉 **플랫폼의 배관(plumbing)은 과할 만큼 잘 닦였는데, 정작 차별점인 제품 기능은 증명되지 않은 상태**다.

전략적 조언을 한 문장으로: **배관 도금(gold-plating)을 멈추고, "슬라이더를 움직이면 내 피드가 눈에 띄게 바뀐다"는 단 하나의 경험을 ML 파이프라인 의존 없이 먼저 증명하라.**

---

## 1. 폴더 구조 & 확장성

### [평가]
- **3계층(web → services → data) 분리가 말뿐이 아니라 실제로 지켜진다.** 라우터는 얇고(서비스 dict를 그대로 반환), 데이터 계층은 `HTTPException`을 던지지 않으며(도메인 예외만), 도메인별 파일명이 세 계층에 걸쳐 정렬돼 있어 기능 추적이 쉽다.
- 데이터 계층의 store별 분리(`database_init/`)를 `__init__.py` 재수출로 감춰 호출부 인체공학이 좋다.
- 테스트 하네스가 완전 격리형(in-memory SQLite `StaticPool`, MinIO/Mongo monkeypatch, 캐시 자동 초기화)이라 외부 서비스 없이 돈다.
- 프론트도 순수 JS치고는 `tokens.css`(OKLCH 단일 색상 소스)·`authfetch.js` 공용화로 최악은 면했다.

**결론: 새 도메인 추가 경로는 오늘 이미 거의 기계적이다** — `web/x.py` + `services/x.py` + `data/x.py` + `model/x.py` 만들고 두 `__init__`에 등록. 이 구조는 팀이 늘어도 버틴다.

### [문제점]
1. **중앙 설정 모듈이 없다 (가장 큰 구조적 결함).** `os.getenv`가 최소 10개 파일에 흩어져 import 시점에 읽힌다(`services/auth.py:12`, `services/upload.py:27`, `services/transcode.py:17`, `data/objects.py:16`, `database_init/*` 등). 결과: 테스트가 `conftest.py`에서 6개 변수를 강제 `setdefault` 해야 하고, 앱의 설정 표면을 한눈에 볼 수 없으며, 기본값(2GB·1800초·T=3.0)이 산재한다. `recommender/`엔 `config.py`가 있는데 정작 백엔드 본체엔 없다.
2. **계층 역참조 leak:** `data/user.py:13`이 `from ..model.user import UserSignup` — 데이터 계층이 HTTP 요청 DTO를 import한다(위로 향하는 의존). 저장소가 요청 형태에 결합된다.
3. **서비스 간 private(`_`) 심볼 침투:** `services/account.py`가 `auth._issue_session`, `video._feed_cache`/`_personalized_cache`/`delete_video_storage`를 직접 import하고, `services/playlist.py`가 `video._serialize_video_cards`를 import한다. `services/video.py`가 사실상 **god-module**로 비대해지는 중(현재 순환은 없지만 `recommend → video` import 하나면 순환).
4. **응답 모델만 비대칭.** 요청 모델은 도메인별로 쪼개졌는데 응답 모델 ~20개가 `model/response.py` 한 파일(228줄)에 몰려 있다. 새 도메인 추가 시 요청은 새 파일, 응답은 모놀리스에 append — 신규 인력이 헷갈리는 지점.
5. **프론트 `esc()`가 8개 파일에 복붙.** XSS 안전 관례가 `esc()`에 걸려 있는데 사본이 8개면 하나만 낡아도 구멍이다. `authfetch.js`는 잘 뽑았으면서 `esc`는 안 뽑았다. 30개 flat 파일은 지금은 견디지만 폴더화(`pages/`, `shared/`, `styles/`) 임계점에 근접.

### [개선안]
| 우선순위 | 작업 | 효과 |
|---|---|---|
| 1 | `config.py` (pydantic `BaseSettings`) 도입 → 모든 `os.getenv` 제거, `conftest`의 `setdefault` 제거 | 테스트성·온보딩 ROI 최고 |
| 2 | `data/user.py`의 `UserSignup` 의존 제거(원시값 전달), 서비스 간 `_`심볼 침투를 공개 헬퍼/공용 모듈로 대체 | god-module 완화, 리팩터 안전성 |
| 3 | `model/response.py`를 도메인별로 분할(`model/response/`) | 요청/응답 레이아웃 대칭 |
| 4 | `esc()` 등 프론트 헬퍼를 `dom-utils.js`로 추출 | 8중복 제거, XSS 관례 단일화 |

---

## 2. 비즈니스 로직

### [평가]
정상 경로 로직의 견고함은 인정할 만하다:
- **영상 삭제/계정 탈퇴의 cross-store 순서**(MinIO → Mongo → PG)가 idempotent 재시도를 전제로 설계됐고, 서비스 계층이 오케스트레이션을 책임진다.
- **업로드 접수(202) ↔ 백그라운드 변환 분리**, 좀비 회수(`reap_stuck_processing_videos`)까지 있어 정상/실패 경로가 촘촘하다.
- **피드 캐시 워밍**(무효화가 아니라 재계산·재적재)과 seed 기반 새로고침 셔플(Efraimidis–Spirakis)은 영리하다.

### [문제점]
**B1. (치명적) 플래그십 기능이 학습 산출물 없이는 무력화된다.**
`services/video.py:92-95` — `get_videos_feed`는 `recommender.available()`가 참일 때만 개인화 경로로 진입한다. 그렇지 않으면 `_get_recency_feed`(최신순)로 폴백하고, **카테고리 가중치는 이 경로에서 전혀 반영되지 않는다.** 가중치는 오직 `_compute_personalized_ranking`(torch 추론 포함)에서만 곱해진다. 즉 신규 배포·학습 데이터 없음 상태에서 **사용자가 슬라이더를 아무리 움직여도 홈 피드는 바뀌지 않는다.** README가 1번으로 파는 기능이 사실상 죽어 있다. 이것이 이 프로젝트의 가장 큰 비즈니스 리스크다.

**B2. 3대 차별점 중 2개가 미구현.**
- "피드백 반영(관심없음/더보기)" — `db.user_feedback` 컬렉션이 삭제 코드엔 등장하지만 **쓰기 경로(엔드포인트)가 없다.** 기능 부재.
- "알고리즘 프로파일 다중 저장/전환" — `RecommendProfile`에 `name`/`is_active` 컬럼은 있으나 목록/생성/전환 API가 없다. 현재 프로파일은 localStorage 초안이라 기기 간 안 따라감(ToDoList도 인지).

**B3. 추천 재계산 비용이 시청 1건마다 발생(병목).**
`web/video.py:88-95` → 로그인 유저가 영상을 열 때마다 background로 `record_watch_history` → `refresh_personalized_feed` → **torch 재추론**이 돈다(`services/video.py:231-254`). 디바운스/스로틀이 없어 활성 유저의 연속 클릭이 CPU를 계속 태운다. 게다가 후보풀 전체(`get_candidate_pool`)를 매번 `rank()` 하는 구조로 보이는데, 이는 2단계 추천(retrieval로 후보 축소 후 ranking)의 취지와 어긋난다 — 카탈로그가 커지면 유저당 전량 스코어링이 병목이 된다.

**B4. 조회수·상호작용에 무결성 로직 부재.**
- 조회수: `increment_view_count`에 (유저/IP, 영상, 시간창) 중복 제거가 없어 새로고침만으로 부풀릴 수 있다.
- 좋아요 목록 정렬 불가: `VideoLike`에 타임스탬프 컬럼이 없어(ToDoList도 인지) 라이브러리의 "좋아요한 영상"이 못 나온다.

**B5. 계정 복구 기본기 전무.** 비밀번호 찾기/재설정, 이메일 인증이 아예 없다(ToDoList 우선순위 0). 비번 분실 = 계정 영구 상실. 실사용 직전 필수.

**B6. 검색 부재.** `/search` 라우트가 없어 헤더 검색바·채널 내 검색이 죽어 있다. 영상 플랫폼에서 탐색의 절반이 비어 있는 셈.

### [개선안]
1. **B1 최우선 — 가중치 적용을 ML에서 분리하라.** 모델이 없어도 카테고리 가중치를 최신순/인기 기반 점수에 직접 곱해 재랭킹하는 **model-free 경로**를 `_get_recency_feed` 위에 얹어라. 그러면 학습 데이터 0인 상태에서도 "슬라이더 → 피드 변화"가 즉시 증명된다. torch 모델은 데이터가 쌓인 뒤 이 경로를 대체/보강.
2. **B3 — `refresh_personalized_feed`에 유저별 스로틀**(예: N초 내 재계산 skip) + retrieval 단계로 후보 상한(top-K) 도입.
3. **B4 — 조회수 중복 제거**(시간창 dedup)와 `VideoLike.created_at` 추가(단, Alembic 선행 필요 — 3장/4장 참조).
4. **B2 — 피드백 쓰기 엔드포인트**부터 최소 구현(관심없음 → 해당 영상/카테고리 하향). 프로파일 전환은 그 다음.
5. **B5/B6 — 이메일 발송 인프라(비번 재설정·이메일 인증 공유) → 검색** 순으로.

---

## 3. 보안 취약점

### [평가]
**핵심 인증 스택은 예상보다 훨씬 탄탄하다. Critical 이슈 없음.**
검증 후 문제없음으로 확인된 항목:
- **JWT**: `algorithms=["HS256"]` 고정(alg=none/혼동 불가), `SECRET_KEY` fallback 없이 import 시 필수화.
- **refresh 회전/재사용 차단**: jti 원자적 소비(rowcount), 재사용 → 401, sid 기반 로그아웃 폐기, 비번 변경 시 유저 전체 세션 폐기. 교과서적.
- **인가/IDOR**: 모든 변경 엔드포인트가 소유자/작성자 검사, private 영상·재생목록은 비소유자에게 404(존재 은닉). IDOR 없음.
- **인젝션**: SQL 파라미터화, Mongo 필터는 리터럴 값만(연산자 인젝션 없음), `ObjectId` 검증, ffmpeg는 인자 배열 호출(`shell=True` 없음)이라 명령 인젝션 없음.
- **XSS**: `esc()` 일관 적용, localStorage 값은 HTML에 주입 안 됨, 아바타는 Pillow 재인코딩으로 폴리글롯 무력화.
- **정보 노출**: 일반화된 한국어 메시지, DB 오류 503, 스택트레이스 미노출, CORS 미들웨어 없음(=동일 출처).

### [문제점]

| 등급 | 위치 | 내용 & 시나리오 |
|---|---|---|
| **High** | `web/channel.py:113` `POST /channel/upload` | **rate limit 없음** → 인증 유저가 대량 동시 업로드로 디스크·트랜스코드 스레드풀·MinIO 고갈(DoS). 코드 자신도 `upload.py:122`에서 경고. |
| **High** | `services/transcode.py:60`, `upload.py:138` | **트랜스코드 출력 무제한** → 작지만 길거나 압축률 높은 원본이 임의 크기 변형으로 디스크 고갈(decompression-bomb류). timeout은 시간만 제한, 바이트는 아님. |
| Medium | `services/auth.py:155` | **로그인 타이밍으로 아이디 열거** — 없는 아이디는 bcrypt 검증을 건너뛰어 응답이 빠르다(메시지는 동일해도 side-channel). |
| Medium | `main.py:28`, `data/user.py:31,62` | **가입/이메일 변경 409 메시지로 계정 열거** ("이미 존재하는 아이디/이메일"). |
| Medium | `web/video.py:68` `GET /video/{id}` | **조회수 조작 + torch 재계산 DoS** — rate limit·dedup 없음. 로그인 유저 반복 열람 시 재추론 반복(CPU DoS). |
| Medium | comments POST / like / subscribe / playlist | **변경 엔드포인트 전반 무제한** → 댓글 도배·좋아요/구독 조작. auth/account만 제한됨. |
| Medium | `services/auth.py:75` | **CSRF는 SameSite=Lax에만 의존**, 토큰 없음. 현재 GET 부작용이 없어 노출은 제한적이나 방어심층성 부족. |
| Medium | `database_init/minio.py:34`, `avatar.py` | **아바타 버킷 public-read + 키가 `avatars/{username}.png`** → `엔드포인트/media/avatars/<이름>.png`의 200/404로 아이디 열거, 전 아바타 영구 공개. |
| Low | `model/upload.py:9`, `model/video.py:9` | 영상 설명 길이 무제한(제목만 100자 제한) → 행/응답 비대. |
| Low | `services/upload.py:38` | 원본 Content-Type을 클라이언트 값 그대로 신뢰·저장(실검증은 ffprobe 단계). |
| Low | `data/video.py:234` | 재생 presigned URL 6시간 — 유출 시(로그/리퍼러/공유) private/unlisted도 접근 가능. |
| Low | `services/playlist.py:60` | 재생목록 추가가 visibility 게이트 없이 존재만 확인 → private 영상 id 존재 여부 탐지 가능. |
| Low | `database_init/postgresql.py` | 비운영 환경 SQL echo가 이메일 등 로그 노출 가능(운영은 `ENV=production` 필수). |

### [개선안]
우선순위: **H1·H2(업로드/트랜스코드 DoS) → M3·M4(무제한 비싼/스팸 엔드포인트) → M1·M2·M6(열거) → M5(CSRF 심층방어) → Low.**
- H1: 업로드 라우트에 엄격한 per-user 제한(예: 2/min) + 동시 트랜스코드 세마포어 상한.
- H2: ffmpeg `-fs <bytes>` 출력 상한 + `probe()`에서 duration 상한 거부 + 변형 전후 디스크 감시.
- M1: `user is None`일 때 고정 해시로 더미 `verify_password` 수행(경로 비용 동일화).
- M3/M4: 재생 JSON·댓글·좋아요·구독·재생목록에 modest per-user 제한, 조회수 dedup.
- M6: 아바타 public 정책 제거 후 presigned로 서빙(코드가 이미 `/me`에서 presign 중) 또는 uuid 키.

---

## 4. 프로젝트 방향성 & 이정표

### 무엇을 잘했나 (냉정하게 인정)
1. **공학적 규율.** 계층 분리·예외 매핑·idempotent cross-store 정리·refresh 회전은 실무 팀 코드보다 낫다.
2. **정직한 자기문서화.** `FUTURE`/한계 주석, `CLAUDE.md`, 근거 있는 `ToDoList.md`(우선순위·의존관계까지) — 자기 프로젝트를 냉정히 보는 시선이 이미 있다.
3. **테스트 격리와 커버리지.** 206개 함수, 외부 서비스 없이 도는 하네스.
4. **보안 기본기.** 위 3장대로, 초심자가 흔히 뚫리는 것들을 대부분 막았다.

### 무엇을 못했나 (핵심)
1. **제품 가설을 증명하지 않고 배관만 도금했다.** 가장 많은 노력이 인프라·정확성에 갔는데, 정작 차별점(조작 가능한 추천)은 **동작 증명 0**이다(2장 B1/B2). 이건 우선순위 판단 실패다.
2. **"프로덕션 준비됨"과 "동작함"을 혼동할 위험.** 트랜스코드가 웹 프로세스 안(BackgroundTasks)에서 돌고, 피드 캐시가 in-process라 **멀티워커에서 유저가 요청마다 다른 피드를 받는다**(아키텍처 리뷰 #4). 즉 현재 구조는 사실상 단일 워커에 묶여 있다.
3. **스키마 진화 수단 부재(Alembic 없음).** `create_all`은 새 테이블만 만들고 **기존 테이블 컬럼 추가는 반영 안 한다** — `VideoLike.created_at`, 통계 스냅샷 등 여러 기능이 여기 묶여 있다.
4. **계정 복구·검색 같은 "당연히 있어야 할 것"이 비었다.**

### 구체적 이정표 (단계별 로드맵)

**Phase 0 — 가설 증명 (2~3주, 지금 당장):**
- [ ] **model-free 가중치 재랭킹**을 최신순 피드 위에 구현 → 슬라이더가 즉시 피드를 바꾸는 데모 확보 (B1). *← 이 프로젝트에서 가장 중요한 단일 작업.*
- [ ] **피드백 쓰기 엔드포인트**(관심없음/더보기) 최소 구현 (B2).
- [ ] **검색**(`/search`, 제목/채널 LIKE부터) — 탐색 경험 절반 복구 (B6).
- *목표: "무엇이 남과 다른가"를 화면으로 보여줄 수 있는 상태.*

**Phase 1 — 프로덕션 하드닝 (실데이터 유입 직전, 반드시 선행):**
- [ ] 트랜스코드를 외부 큐(Celery/Arq)로 이전 + 업로드 rate limit + 동시 변환 상한 (보안 H1, 아키 #5).
- [ ] 트랜스코드 출력/길이 상한 (보안 H2).
- [ ] 피드 캐시 Redis 외부화 → 멀티워커 정합성 + `account.py`의 private 캐시 침투 제거 (아키 #4).
- [ ] `config.py`(pydantic BaseSettings) 도입 (아키 #1).
- [ ] **Alembic 도입** — 이후 스키마 변경(좋아요 타임스탬프·통계 스냅샷)의 전제.

**Phase 2 — 계정 완성도:**
- [ ] 이메일 발송 인프라 → 비밀번호 찾기/재설정 → 이메일 인증 (보안 M1/M2 열거도 함께 완화).
- [ ] 나머지 rate limit(댓글/좋아요/구독) + 조회수 dedup (보안 M3/M4).

**Phase 3 — 추천 심화 & 스케일:**
- [ ] 학습 데이터 축적 후 torch 2단계 추천을 model-free 경로 위에 얹기 + retrieval top-K로 후보 상한 (B3).
- [ ] 알고리즘 프로파일 다중 저장/전환(서버화) — 3대 차별점 마지막 조각.
- [ ] ToDoList의 1-A/1-B 응답필드·집계 API, 서버 정렬.

### 한 줄 요약
> **"잘 만든 인프라 위에, 아직 증명 안 된 제품"** — 다음 스프린트는 새 배관이 아니라, 슬라이더 하나가 피드를 바꾸는 그 순간을 만드는 데 전부 쓰여야 한다.
