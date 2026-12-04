# API 명세서

Video Web 백엔드 (FastAPI) API 명세서입니다. 아래 **엔드포인트 한눈에 보기**로 전체 구조를 먼저 파악하고, 필요한 항목만 상세 절에서 찾아보세요.

## 엔드포인트 한눈에 보기

> 인증 표기: **—** 불필요 · **선택** 비로그인 가능(로그인 시 응답 달라짐) · **필수** 로그인 필요 · **쿠키** refresh 쿠키 필요

### 피드 (Videos)

| 메서드 | 경로 | 인증 | 요청 형식 | 성공 | 설명 |
|--------|------|:----:|-----------|:----:|------|
| `GET` | `/videos/home` | 선택 | `?page` `?seed` | `200` | 홈 피드 (로그인 + 추천 모델 → 개인화, 그 외 최신순) |
| `GET` | `/videos/subscriptions` | 필수 | `?page` | `200` | 구독한 채널의 영상 (최신순) |
| `GET` | `/videos/category/{category_id}` | — | `?page` | `200` | 특정 카테고리 영상 (최신순) |
| `GET` | `/videos/hot` | — | `?page` | `200` | 핫한 동영상 |
| `GET` | `/videos/library` | 필수 | — | `200` | 라이브러리 (시청기록 + 재생목록) |


### 채널 (Channel)

| 메서드 | 경로 | 인증 | 요청 형식 | 성공 | 설명 |
|--------|------|:----:|-----------|:----:|------|
| `POST` | `/channel` | 필수 | form-data | `201` | 채널 생성 (사용자당 1개) |
| `GET` | `/channel/{channel_id}` | 선택 | — | `200` | 채널 정보 (JSON/HTML 협상) |
| `GET` | `/channel/{channel_id}/videos` | 선택 | `?page` | `200` | 채널 영상 목록 (소유자는 비공개·처리 중 포함) |
| `POST` | `/channel/upload` | 필수 | form-data | `202` | 동영상 업로드 접수 (백그라운드 변환) |
| `PATCH` | `/channel/video/{video_id}` | 필수 | JSON | `200` | 영상 정보 수정 (소유자만) |
| `DELETE` | `/channel/video/{video_id}` | 필수 | — | `204` | 영상 삭제 (소유자만) |

### 동영상 (플레이어)

| 메서드 | 경로 | 인증 | 요청 형식 | 성공 | 설명 |
|--------|------|:----:|-----------|:----:|------|
| `GET` | `/video/{video_id}` | 선택 | — | `200` | 재생 데이터 + 화질별 URL (좋아요 수·내 좋아요 여부 포함) |
| `POST` | `/video/{video_id}/like` | 필수 | — | `200` | 좋아요 (이미 눌렀으면 그대로) |
| `DELETE` | `/video/{video_id}/like` | 필수 | — | `200` | 좋아요 취소 |
| `GET` | `/video/{video_id}/comments` | 선택 | — | `200` | 댓글 목록 |
| `POST` | `/video/{video_id}/comments` | 필수 | JSON | `201` | 댓글 작성 |
| `DELETE` | `/video/{video_id}/comments/{comment_id}` | 필수 | — | `204` | 댓글 삭제 (작성자만) |
| `POST` | `/video/{video_id}/progress` | 필수 | JSON | `204` | 시청 위치 저장 (이어보기용) |


### 인증 (Auth)

| 메서드 | 경로 | 인증 | 요청 형식 | 성공 | 설명 |
|--------|------|:----:|-----------|:----:|------|
| `POST` | `/login` | — | JSON | `200` | 로그인 — 토큰 쿠키 발급 (10회/분) |
| `POST` | `/sign-in` | — | JSON | `200` | 회원 가입 (5회/분) |
| `POST` | `/refresh` | 쿠키 | — | `200` | access/refresh 토큰 회전 (30회/분) |
| `POST` | `/logout` | — | — | `200` | 토큰 쿠키 삭제 + 서버측 refresh 세션 폐기 |
| `GET` | `/me` | 필수 | — | `200` | 내 정보 (이메일·이름·아바타·채널ID) |

### 계정 (Account)

| 메서드 | 경로 | 인증 | 본문 | 성공 | 설명 |
|---|---|---|---|---|---|
| `POST` | `/me/password` | 필수 | JSON | `200` | 비밀번호 변경 — 다른 기기 세션 폐기 (5회/분) |
| `POST` | `/me/email` | 필수 | JSON | `200` | 이메일 변경 (5회/분) |
| `DELETE` | `/me` | 필수 | JSON | `204` | 계정 탈퇴 — 채널·영상·댓글 등 전체 삭제 (3회/분) |

### 페이지 (React 라우트)

> 서버 API가 아니라 React Router(`frontend-react/src/App.jsx`)의 화면 주소입니다. 상세는 [페이지 라우트](#페이지-라우트-react)를 보세요.

| 경로 | 화면 |
|------|------|
| `/` | 홈 (피드·구독·라이브러리 탭, 하단 내비) |
| `/playlist/:playlistId` | 재생목록 상세 (홈 안에서 열림) |
| `/channel/video/:videoId` | 플레이어 |
| `/channel/:channelId` | 채널 |
| `/channel/:channelId/manage` | 채널 관리 (소유자) |
| `/setting` | 설정 |

---

## 공통 사항

### 인증

- 인증은 **HttpOnly 쿠키**로 처리합니다. `Authorization` 헤더가 아닌 쿠키를 사용합니다.
  - `access_token` — 접근 토큰 (JWT, HS256). 만료 30분.
  - `refresh_token` — 갱신 토큰 (JWT, HS256). 만료 7일. `Path=/refresh`로 제한되어 `/refresh` 요청에만 전송됩니다. 발급 시 토큰의 `jti`가 서버(PostgreSQL `refreshtoken` 테이블)에 세션으로 저장되며, 회전/로그아웃 시 폐기됩니다 — 폐기된 토큰은 만료 전이라도 갱신에 쓸 수 없습니다.
- 쿠키 속성: `HttpOnly`, `SameSite=Lax`, `Secure`(운영 환경 `ENV=production`에서만).
- 로그인/갱신 시 서버가 `Set-Cookie`로 토큰을 발급하므로 클라이언트는 토큰을 직접 다루지 않습니다.
- 브라우저 `fetch` 사용 시 `credentials: "include"`가 필요합니다.

토큰 만료/누락/타입 불일치 시 `401`을 반환합니다. 일부 엔드포인트는 **선택적 인증**으로, 비로그인도 호출 가능하지만 로그인 여부에 따라 응답 내용이 달라집니다.

### 공통 에러 응답

모든 에러는 다음 형태의 JSON을 반환합니다.

```json
{ "detail": "사용자용 한국어 메시지" }
```

| 상태 코드 | 발생 상황 |
|-----------|-----------|
| `401` | 토큰 누락/만료/유효하지 않음 |
| `403` | 권한 없음 (예: 타인 영상 삭제) |
| `404` | 리소스 없음 |
| `409` | 중복 (아이디/이메일/채널 중복) |
| `413` | 업로드 파일 크기 초과 |
| `422` | 요청 본문 검증 실패 — `"<필드> 형식이 올바르지 않습니다."` |
| `429` | Rate limit 초과 (slowapi, IP 기준) |
| `503` | DB 일시 오류 |

### Rate Limit (IP 기준)

| 엔드포인트 | 제한 |
|------------|------|
| `POST /login` | 10회/분 |
| `POST /sign-in` | 5회/분 |
| `POST /refresh` | 30회/분 |
| `POST /me/password` | 5회/분 |
| `POST /me/email` | 5회/분 |
| `DELETE /me` | 3회/분 |

---

## 페이지 라우트 (React)

프론트엔드는 React SPA입니다. 화면 주소는 React Router가 처리하며, 서버는 화면마다 다른 HTML을 주지 않습니다.

| 경로 | 컴포넌트 | 설명 |
|------|----------|------|
| `/` | `HomePage` | 홈. 피드·구독·라이브러리는 탭으로 전환 (별도 주소 없음) |
| `/playlist/:playlistId` | `HomePage` | 재생목록 상세. 홈과 같은 컴포넌트를 공유해 탭·피드 상태와 하단 내비가 유지됨 |
| `/video/:videoId` | `PlayerPage` | 플레이어 |
| `/channel/:channelId` | `ChannelPage` | 채널 |
| `/channel/:channelId/manage` | `ChannelManagePage` | 채널 관리 (소유자) |
| `/setting` | `SettingsPage` | 설정 |

로그인은 별도 페이지 없이 `LoginDialog`(모달)로 처리합니다.

### 화면 주소와 API 주소가 겹칠 때

`/video/{id}`, `/channel/{id}`, `/playlist/{id}`처럼 화면 주소와 API 주소가 같은 경우 **`Accept` 헤더로 구분**합니다.

| 요청 | `Accept` | 응답 |
|------|----------|------|
| 주소창 입력·새로고침 | `text/html` | React 앱 (`index.html`) |
| 앱 내부 `fetch` | `application/json` | JSON 데이터 |

- 앱 안에서 `<Link>`로 이동하면 서버에 페이지를 요청하지 않고, 화면 컴포넌트가 JSON만 요청합니다.
- 따라서 React에서 이 경로들로 데이터를 받을 때는 **반드시 `Accept: application/json`** 을 보내야 합니다.
- 개발 서버(Vite)도 같은 규칙으로 프록시합니다 (`vite.config.js`의 `bypass`).

> 향후 검토: API를 `/api/...` 아래로 모으면 `Accept` 분기 없이 경로만으로 화면/데이터를 구분할 수 있습니다.

---

## 동영상 (Video)

> **경로 규칙** — `/videos/...`는 사용자 기준 피드, `/channel/{channel_id}/videos`는 채널 영상 목록, `/video/{video_id}`는 영상 하나(시청), `/channel/video/{video_id}`는 소유자 관리입니다.
>
> **피드 응답 (`FeedOut`)** — `/videos/home`, `/videos/subscriptions`, `/videos/category/{category_id}`는 아래 형식을 공유합니다. 비공개(`private`)·미완료(`processing`/`failed`) 영상은 포함되지 않습니다.

```json
{
  "videos": [
    {
      "id": "string",
      "title": "string",
      "channel_id": "string",
      "channel_name": "string",
      "channel_avatar": "presigned URL | null",
      "thumbnail_url": "presigned URL | null",
      "views": 0,
      "uploaded_at": "datetime"
    }
  ],
  "total": 0,
  "page": 1
}
```

---

### GET /videos/home

홈 피드. **선택적 인증.**

- 로그인 + 추천 모델 로드 시: 개인화 순서(사용자별 캐시, 시청·카테고리 가중치 변경 시 재계산).
- 비로그인 또는 모델 없음: 최신순.

**쿼리 파라미터**

| 이름 | 타입 | 기본값 | 설명 |
|------|------|--------|------|
| `page` | int (≥1) | 1 | 페이지 번호 |
| `seed` | string | — | 새로고침별 셔플 시드. 같은 seed면 같은 순서(무한 스크롤 일관성), 없으면 점수 내림차순. 최신순 피드에서는 무시 |

**응답** `200` — `FeedOut`

**에러**
- `422` — `page` < 1

---

### GET /videos/subscriptions

구독한 채널들의 영상을 최신순으로 반환합니다. **인증 필요.**

**쿼리 파라미터**

| 이름 | 타입 | 기본값 | 설명 |
|------|------|--------|------|
| `page` | int (≥1) | 1 | 페이지 번호 |

**응답** `200` — `FeedOut` (구독 채널이 없으면 `videos: []`, `total: 0`)

**에러**
- `401` — 미로그인
- `422` — `page` < 1

---

### GET /videos/category/{category_id}

특정 카테고리의 영상을 최신순으로 반환합니다(개인화 없음). 인증 불필요.

카테고리 탐색 화면은 별도 묶음 API 없이, 클라이언트가 카테고리마다 이 엔드포인트를 호출해 섹션을 채웁니다.

**쿼리 파라미터**

| 이름 | 타입 | 기본값 | 설명 |
|------|------|--------|------|
| `page` | int (≥1) | 1 | 페이지 번호 |

**응답** `200` — `FeedOut`

**에러**
- `404` — `"카테고리를 찾을 수 없습니다."`
- `422` — `category_id` 또는 `page` < 1

---

### GET /videos/hot

핫한 동영상 목록. 인증 불필요.

**쿼리 파라미터**

| 이름 | 타입 | 기본값 | 설명 |
|------|------|--------|------|
| `page` | int (≥1) | 1 | 페이지 번호 |

**응답** `200` — `FeedOut`

- 선정 기준: TBD

---

### GET /videos/library

라이브러리 화면 데이터(시청기록 + 내 재생목록)를 한 번에 반환합니다. **인증 필요.**

**응답** `200` — 형식 TBD

**에러**
- `401` — 미로그인

---

### GET /video/{video_id}

재생용 메타데이터 + 화질별 presigned URL을 반환합니다. **선택적 인증.**

- `<video>`가 MinIO에서 직접 받도록 presigned URL을 내려줍니다(Range 요청 지원 → 구간 탐색 가능).
- `private` 영상은 채널 소유자에게만 노출, 그 외에는 존재를 숨기기 위해 `404`.
- `ready` 영상 조회 시 조회수가 백그라운드에서 1 증가합니다.
- 아직 `ready`가 아니면(`processing`/`failed`) 상태만 반환합니다.

**응답** `200` — `ready` 상태

```json
{
  "id": "string",
  "title": "string",
  "status": "ready",
  "description": "string",
  "views": 0,
  "uploaded_at": "datetime",
  "duration_sec": 0,
  "channel_id": "string",
  "channel_name": "string",
  "channel_avatar": "presigned URL | null",
  "default_url": "presigned URL | null",
  "qualities": [
    { "resolution": 720, "url": "presigned URL" }
  ]
}
```

**응답** `200` — `processing` / `failed` 상태

```json
{
  "id": "string",
  "title": "string",
  "status": "processing",
  "default_url": null,
  "qualities": []
}
```

**에러**
- `404` — `"영상을 찾을 수 없습니다."` (없는 영상 또는 권한 없는 private)

---

## 채널 (Channel)

### POST /channel

로그인 사용자 소유의 채널을 생성합니다. **인증 필요.** 사용자당 채널 1개만 허용됩니다.

**요청 본문** (`multipart/form-data`)

| 필드 | 타입 | 필수 | 설명 |
|------|------|------|------|
| `avatar` | file | 아니오 | 채널 아바타 이미지 |

**응답** `201`

```json
{ "id": "string", "name": "string", "owner_id": "string" }
```

**에러**
- `401` — 인증 실패
- `409` — `"이미 채널이 있습니다."`

---

### GET /channel/{channel_id}

채널 정보를 반환합니다. **선택적 인증** — 로그인 사용자가 소유자면 `is_owner: true`, 구독 중이면 `is_subscribed: true`. 영상 목록은 포함하지 않으며 [`GET /channel/{channel_id}/videos`](#get-channelchannel_idvideos)로 따로 가져옵니다.

콘텐츠 협상:
- `Accept: application/json` → JSON 응답
- 그 외 → `channel.html` (페이지가 같은 경로를 JSON으로 다시 요청해 채움)

**응답** `200` (JSON)

```json
{
  "id": "string",
  "name": "string",
  "description": "string | null",
  "owner_id": "string",
  "created_at": "datetime",
  "video_count": 0,
  "total_views": 0,
  "avatar_url": "presigned URL | null",
  "subscribe_num": 0,
  "is_owner": false,
  "is_subscribed": false
}
```

**에러**
- `404` — `"채널을 찾을 수 없습니다."`

---

### GET /channel/{channel_id}/videos

채널의 영상 목록. **선택적 인증** — 소유자에게는 비공개·처리 중·실패 영상도 포함되고, 그 외에는 공개된 `ready` 영상만 보입니다.

**쿼리 파라미터**

| 이름 | 타입 | 기본값 | 설명 |
|------|------|--------|------|
| `page` | int (≥1) | 1 | 페이지 번호 |

**응답** `200`

```json
{
  "videos": [
    {
      "id": "string",
      "title": "string",
      "thumbnail_url": "presigned URL | null",
      "views": 0,
      "uploaded_at": "datetime",
      "status": "ready | processing | failed",
      "description": "string",
      "visibility": "public | unlisted | private"
    }
  ],
  "total": 0,
  "page": 1
}
```

`description`/`visibility`는 채널 관리 탭의 수정 모달 프리필용입니다.

**에러**
- `404` — `"채널을 찾을 수 없습니다."`

---

### POST /channel/upload

동영상 업로드 접수. **인증 필요.** 원본만 즉시 저장하고 트랜스코딩(1080/720/480/360p)은 백그라운드에서 수행하므로 `202`를 즉시 반환합니다. 채널이 없으면 자동 생성됩니다.

**요청 본문** (`multipart/form-data`)

| 필드 | 타입 | 필수 | 기본값 | 설명 |
|------|------|------|--------|------|
| `file` | file | 예 | — | 동영상 파일 (`video/*` Content-Type 필수) |
| `title` | string | 예 | — | 제목 |
| `description` | string | 아니오 | `""` | 설명 |
| `visibility` | string | 아니오 | `public` | `public` / `unlisted` / `private` (그 외 값은 `public`으로 처리) |
| `channel` | string | 아니오 | `""` | (예약) |
| `thumbnail` | file | 아니오 | — | 사용자 지정 썸네일 (없으면 자동 추출). 허용 이미지 타입만. |

**제한**
- 업로드 최대 크기: 기본 2GB (`MAX_UPLOAD_BYTES` 환경변수로 조정)

**응답** `202`

```json
{
  "message": "업로드 접수됨, 처리 중입니다.",
  "id": "string",
  "title": "string",
  "status": "processing"
}
```

**에러**
- `400` — `"동영상 파일만 업로드할 수 있습니다."` / `"지원하지 않는 썸네일 형식입니다."`
- `401` — 인증 실패
- `413` — `"파일이 너무 큽니다."`
- `500` — `"동영상 업로드 중 오류가 발생했습니다."`

> 처리 상태는 `GET /video/{video_id}` 또는 `GET /channel/{channel_id}/videos` 응답의 `status` 필드(`processing` → `ready`/`failed`)로 폴링합니다.

---

### PATCH /channel/video/{video_id}

영상 정보를 수정합니다. **인증 필요.** 채널 소유자만 수정할 수 있습니다. 보낸 필드만 바뀌고, 생략하거나 `null`인 필드는 그대로 둡니다.

**요청 본문** (`application/json`)

```json
{
  "title": "string (≤100자, 공백만 불가)",
  "description": "string",
  "visibility": "public | unlisted | private"
}
```

**응답** `200`

```json
{
  "id": "string",
  "title": "string",
  "description": "string",
  "visibility": "public",
  "status": "ready"
}
```

**에러**
- `401` — 인증 실패
- `403` — `"수정 권한이 없습니다."`
- `404` — `"영상을 찾을 수 없습니다."`
- `422` — 제목 공백/100자 초과, 허용되지 않는 `visibility`

> 공개 범위(`visibility`)가 바뀌면 홈 피드 캐시를 비워, 비공개로 바꾼 영상이 피드에 남지 않게 합니다.

---

### DELETE /channel/video/{video_id}

영상을 삭제합니다. **인증 필요.** 채널 소유자만 삭제할 수 있습니다.

**응답** `204` — 본문 없음

**에러**
- `401` — 인증 실패
- `403` — `"삭제 권한이 없습니다."`
- `404` — `"영상을 찾을 수 없습니다."`

> 경로에 채널 ID를 넣지 않습니다(사용자당 채널 1개, 소유권은 서버가 로그인 사용자로 확인). 영상 ID는 UUID라 `/channel/{channel_id}/subscribe` 등과 경로 모양이 겹쳐도 실제로 충돌하지 않습니다.

---

## 인증 (Auth)

### POST /login

로그인. 성공 시 `access_token` / `refresh_token` 쿠키를 설정합니다.

**요청 본문** (`application/json`)

```json
{
  "username": "string",
  "password": "string"
}
```

**응답** `200`

```json
{ "message": "로그인 성공", "username": "string" }
```

**에러**
- `401` — `"아이디 또는 비밀번호가 올바르지 않습니다."` (아이디 없음/비밀번호 불일치 동일 메시지 — 계정 존재 여부 노출 방지)
- `429` — rate limit (10회/분)

---

### POST /sign-in

회원 가입. 가입 후 백그라운드로 기본 아바타가 생성됩니다.

**요청 본문** (`application/json`)

```json
{
  "username": "string",
  "password": "string",
  "name": "string",
  "email": "user@example.com"
}
```

**검증 규칙**
- `password` — UTF-8 기준 72바이트 이하 (bcrypt 제한)
- `username`, `name` — 공백만으로는 불가 (trim 후 비어있으면 거부)
- `email` — 이메일 형식

**응답** `200`

```json
{ "username": "string", "email": "user@example.com" }
```

**에러**
- `409` — `"이미 존재하는 아이디입니다."` / `"이미 사용 중인 이메일입니다."`
- `422` — `"아이디, 비밀번호, 이름, 이메일 형식이 올바르지 않습니다."`
- `429` — rate limit (5회/분)

---

### POST /refresh

`refresh_token` 쿠키로 새 `access_token`/`refresh_token`을 발급합니다(토큰 회전).
이전 refresh 토큰의 서버측 세션은 원자적으로 소비되어, **회전 이후 같은 토큰을 다시 쓰면 만료 전이라도 `401`** 입니다.

**요청** — 본문 없음. `refresh_token` 쿠키 필요 (`Path=/refresh`).

**응답** `200`

```json
{ "message": "토큰 갱신 완료" }
```

**에러**
- `401` — `"Refresh Token이 없습니다."` / `"올바른 토큰 타입이 아닙니다."` / `"이미 사용되었거나 폐기된 토큰입니다."` / `"유효하지 않은 토큰입니다."`
- `429` — rate limit (30회/분)

---

### POST /logout

`access_token` / `refresh_token` 쿠키를 삭제하고, access 토큰의 `sid`로 해당 refresh 세션을 서버에서도 폐기합니다(best-effort — access 쿠키가 이미 만료됐으면 쿠키 삭제만 수행).

**요청** — 본문 없음.

**응답** `200`

```json
{ "message": "로그아웃 성공" }
```

---

### GET /me

현재 로그인 사용자 정보를 반환합니다. **인증 필요.**

**응답** `200`

```json
{
  "username": "string",
  "email": "user@example.com",
  "name": "string",
  "avatar_url": "https://... (presigned URL) | null",
  "channel_id": "string | null"
}
```

**에러**
- `401` — `"유효하지 않은 토큰입니다."`

---

## 계정 (Account)

### POST /me/password

비밀번호를 변경합니다. **인증 필요.** 성공 시 다른 기기의 refresh 세션을 전부 폐기하고, 요청한 기기에는 새 세션 쿠키를 재발급합니다(로그인 유지). 다른 기기의 access 토큰은 만료(최대 30분)까지 유효합니다.

**요청** (JSON)

```json
{ "current_password": "string", "new_password": "string (≤72바이트, 공백만 불가)" }
```

**응답** `200`

```json
{ "message": "비밀번호가 변경되었습니다." }
```

**에러**
- `400` — `"현재 비밀번호가 올바르지 않습니다."`
- `401` — 미로그인
- `422` — 새 비밀번호 형식 오류

---

### POST /me/email

이메일을 변경합니다. **인증 필요.** 비밀번호로 본인 확인을 거칩니다.

**요청** (JSON)

```json
{ "new_email": "user@example.com", "password": "string" }
```

**응답** `200`

```json
{ "message": "이메일이 변경되었습니다.", "email": "user@example.com" }
```

**에러**
- `400` — `"비밀번호가 올바르지 않습니다."`
- `401` — 미로그인
- `409` — `"이미 사용 중인 이메일입니다."`
- `422` — 이메일 형식 오류

---

### DELETE /me

계정을 탈퇴합니다. **인증 필요.** 비밀번호로 본인 확인 후, 채널·업로드 영상(MinIO 객체/Mongo 문서/PG 행)·댓글·시청기록·구독·좋아요·아바타·refresh 세션·유저 행을 모두 삭제하고 인증 쿠키를 제거합니다. 중간 단계가 실패하면 `500`을 반환하며, 유저 행이 남아 있어 같은 요청으로 재시도할 수 있습니다(외부 저장소 삭제는 idempotent).

**요청** (JSON)

```json
{ "password": "string" }
```

**응답** `204` — 본문 없음.

**에러**
- `400` — `"비밀번호가 올바르지 않습니다."`
- `401` — 미로그인
- `500` — 저장소 정리 실패 (`"계정 삭제 중 오류가 발생했습니다. (MinIO|MongoDB|PostgreSQL)"`)
