# API 명세서

Video Web 백엔드 (FastAPI) API 명세서입니다. 아래 **엔드포인트 한눈에 보기**로 전체 구조를 먼저 파악하고, 필요한 항목만 상세 절에서 찾아보세요.

## 엔드포인트 한눈에 보기

> 인증 표기: **—** 불필요 · **선택** 비로그인 가능(로그인 시 응답 달라짐) · **필수** 로그인 필요 · **쿠키** refresh 쿠키 필요
>
> 🔀 표시는 같은 경로가 화면(HTML)과 데이터(JSON)를 함께 제공하는 엔드포인트입니다 — [화면/데이터 공용 경로](#화면데이터-공용-경로-accept-헤더) 참고.

### 인증 (Auth)

| 메서드 | 경로 | 인증 | 요청 형식 | 성공 | 설명 |
|--------|------|:----:|-----------|:----:|------|
| `POST` | `/login` | — | JSON | `200` | 로그인 — 토큰 쿠키 발급 (10회/분) |
| `POST` | `/sign-in` | — | JSON | `200` | 회원 가입 (5회/분) |
| `POST` | `/refresh` | 쿠키 | — | `200` | access/refresh 토큰 회전 (30회/분) |
| `POST` | `/logout` | — | — | `200` | 토큰 쿠키 삭제 + 서버측 refresh 세션 폐기 |
| `GET` | `/me` | 필수 | — | `200` | 내 정보 (이메일·이름·아바타·채널ID) |

### 계정 (Account)

| 메서드 | 경로 | 인증 | 요청 형식 | 성공 | 설명 |
|--------|------|:----:|-----------|:----:|------|
| `POST` | `/me/password` | 필수 | JSON | `200` | 비밀번호 변경 — 다른 기기 세션 폐기 (5회/분) |
| `POST` | `/me/email` | 필수 | JSON | `200` | 이메일 변경 (5회/분) |
| `DELETE` | `/me` | 필수 | JSON | `204` | 계정 탈퇴 — 채널·영상·댓글 등 전체 삭제 (3회/분) |

### 채널 (Channel)

| 메서드 | 경로 | 인증 | 요청 형식 | 성공 | 설명 |
|--------|------|:----:|-----------|:----:|------|
| `POST` | `/channel` | 필수 | form-data | `201` | 채널 생성 (사용자당 1개) |
| `GET` | `/channel/{channel_id}` 🔀 | 선택 | `?page` | `200` | 채널 상세 + 영상 목록 |
| `PATCH` | `/channel/{channel_id}` | 필수 | form-data | `200` | 채널 정보 수정 (소유자만) |
| `GET` | `/channel/{channel_id}/playlists` | — | — | `200` | 채널 소유자의 공개 재생목록 |
| `POST` | `/channel/{channel_id}/subscribe` | 필수 | — | `200` | 구독 |
| `DELETE` | `/channel/{channel_id}/subscribe` | 필수 | — | `200` | 구독 취소 |
| `POST` | `/channel/upload` | 필수 | form-data | `202` | 동영상 업로드 접수 (백그라운드 변환) |

### 동영상 (Video)

| 메서드 | 경로 | 인증 | 요청 형식 | 성공 | 설명 |
|--------|------|:----:|-----------|:----:|------|
| `GET` | `/videos` | 선택 | `?page&seed&category` | `200` | 홈 피드 (로그인+추천 모델 시 개인화) |
| `GET` | `/videos/subscriptions` | 필수 | `?page` | `200` | 구독 채널 영상 피드 |
| `GET` | `/video/{video_id}` 🔀 | 선택 | `?count` | `200` | 재생 데이터 + 화질별 URL |
| `PATCH` | `/video/{video_id}` | 필수 | JSON | `200` | 제목·설명·공개 범위 수정 (소유자만) |
| `DELETE` | `/video/{video_id}` | 필수 | — | `204` | 영상 삭제 (소유자만) |
| `POST` | `/video/{video_id}/like` | 필수 | — | `200` | 좋아요 |
| `DELETE` | `/video/{video_id}/like` | 필수 | — | `200` | 좋아요 취소 |
| `POST` | `/video/{video_id}/progress` | 필수 | JSON | `204` | 시청 위치 저장 (이어보기) |

### 댓글 (Comment)

| 메서드 | 경로 | 인증 | 요청 형식 | 성공 | 설명 |
|--------|------|:----:|-----------|:----:|------|
| `GET` | `/video/{video_id}/comments` | 선택 | — | `200` | 댓글 목록 (최신순, 최대 50개) |
| `POST` | `/video/{video_id}/comments` | 필수 | JSON | `201` | 댓글 작성 |
| `DELETE` | `/video/{video_id}/comments/{comment_id}` | 필수 | — | `204` | 댓글 삭제 (작성자만) |

### 재생목록 (Playlist)

| 메서드 | 경로 | 인증 | 요청 형식 | 성공 | 설명 |
|--------|------|:----:|-----------|:----:|------|
| `POST` | `/playlist` | 필수 | JSON | `201` | 재생목록 만들기 |
| `GET` | `/playlists` | 필수 | `?video` | `200` | 내 재생목록 목록 |
| `GET` | `/playlist/{playlist_id}` 🔀 | 선택 | — | `200` | 재생목록 상세 + 영상 카드 |
| `DELETE` | `/playlist/{playlist_id}` | 필수 | — | `204` | 재생목록 삭제 (소유자만) |
| `POST` | `/playlist/{playlist_id}/video/{video_id}` | 필수 | — | `200` | 영상 추가 (멱등) |
| `DELETE` | `/playlist/{playlist_id}/video/{video_id}` | 필수 | — | `200` | 영상 제거 |

### 시청 기록 (History)

| 메서드 | 경로 | 인증 | 요청 형식 | 성공 | 설명 |
|--------|------|:----:|-----------|:----:|------|
| `GET` | `/history` | 필수 | — | `200` | 내 시청 기록 (최근 본 순, 최대 50개) |

### 카테고리 · 추천 (Category / Recommend)

| 메서드 | 경로 | 인증 | 요청 형식 | 성공 | 설명 |
|--------|------|:----:|-----------|:----:|------|
| `GET` | `/categories` | — | — | `200` | 카테고리 목록 (홈 칩 바) |
| `GET` | `/me/category-weights` | 선택 | — | `200` | 추천 카테고리 가중치 (비로그인은 기본값) |
| `PUT` | `/me/category-weights` | 필수 | JSON | `200` | 가중치 저장 + 개인화 피드 재계산 |

### 페이지 (HTML 서빙)

| 메서드 | 경로 | 설명 |
|--------|------|------|
| `GET` | `/` | 메인 페이지 |
| `GET` | `/video/{video_id}` 🔀 | 플레이어 페이지 |
| `GET` | `/channel/{channel_id}` 🔀 | 채널 페이지 |
| `GET` | `/channel/{channel_id}/manage` | 채널 관리 페이지 (소유자만) |
| `GET` | `/playlist/{playlist_id}` 🔀 | 재생목록 상세 페이지 |
| `GET` | `/library` | 라이브러리 페이지 |
| `GET` | `/setting` | 설정 페이지 |
| `GET` | `/login-page` | 로그인 페이지 |

---

## 공통 사항

### 인증

- 인증은 **HttpOnly 쿠키**로 처리합니다. `Authorization` 헤더가 아닌 쿠키를 사용합니다.
  - `access_token` — 접근 토큰 (JWT, HS256). 만료 30분.
  - `refresh_token` — 갱신 토큰 (JWT, HS256). 만료 7일. `Path=/refresh`로 제한되어 `/refresh` 요청에만 전송됩니다. 발급 시 토큰의 `jti`가 서버(PostgreSQL `refreshtoken` 테이블)에 세션으로 저장되며, 회전/로그아웃 시 폐기됩니다 — 폐기된 토큰은 만료 전이라도 갱신에 쓸 수 없습니다.
- 쿠키 속성: `HttpOnly`, `SameSite=Lax`, `Secure`(운영 환경 `ENV=production`에서만).
- 로그인/갱신 시 서버가 `Set-Cookie`로 토큰을 발급하므로 클라이언트는 토큰을 직접 다루지 않습니다.
- 브라우저 `fetch` 사용 시 `credentials: "include"`가 필요합니다(같은 출처면 기본값으로 전송).

토큰 만료/누락/타입 불일치 시 `401`을 반환합니다. 클라이언트는 `401`을 받으면 `POST /refresh` 후 한 번 재시도합니다. refresh 토큰은 1회용이라 동시에 난 여러 `401`이 각자 `/refresh`를 부르지 않도록 한 번만 보내 공유해야 합니다.

일부 엔드포인트는 **선택적 인증**으로, 비로그인도 호출 가능하지만 로그인 여부에 따라 응답 내용이 달라집니다.

### 화면/데이터 공용 경로 (Accept 헤더)

🔀 표시 경로(`/video/{id}`, `/channel/{id}`, `/playlist/{id}`)는 같은 URL이 화면과 데이터를 함께 제공하며, 요청의 `Accept` 헤더로 구분합니다.

| 요청 | 응답 |
|------|------|
| `Accept`에 `application/json` 포함 (`fetch`) | JSON 데이터 |
| 그 외 (브라우저 주소창 이동 등) | HTML 페이지 |

```js
// 데이터를 받을 때는 반드시 Accept를 지정한다.
fetch(`/video/${id}`, { headers: { Accept: 'application/json' } })
```

### 공통 에러 응답

모든 에러는 다음 형태의 JSON을 반환합니다.

```json
{ "detail": "사용자용 한국어 메시지" }
```

| 상태 코드 | 발생 상황 |
|-----------|-----------|
| `400` | 잘못된 요청 (예: 비밀번호 불일치, 자기 채널 구독, 지원하지 않는 파일 형식) |
| `401` | 토큰 누락/만료/유효하지 않음 |
| `403` | 권한 없음 (예: 타인 영상 수정·삭제) |
| `404` | 리소스 없음 (권한 없는 비공개 리소스도 존재를 숨기기 위해 `404`) |
| `409` | 중복 (아이디/이메일/채널 중복) |
| `413` | 업로드 파일 크기 초과 |
| `422` | 요청 검증 실패 — `"<필드> 형식이 올바르지 않습니다."` |
| `429` | Rate limit 초과 (slowapi, IP 기준) |
| `500` | 저장소 정리 실패 (영상 삭제·계정 탈퇴) |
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

### 이미지 업로드 (아바타)

`POST /channel`, `PATCH /channel/{id}`의 `avatar` 파일은 검증 후 재인코딩되어 저장됩니다. 채널 아바타는 계정 프로필 아바타와 같은 이미지입니다(하나를 바꾸면 둘 다 바뀜).

- `400` — `"지원하지 않는 이미지 형식입니다."` / `"이미지 파일을 해석할 수 없습니다."`
- `413` — `"이미지가 너무 큽니다. (최대 5MB)"` (`MAX_IMAGE_BYTES` 환경변수로 조정)

---

## 페이지 라우트 (HTML 서빙)

프론트엔드 진입점입니다. 🔀 경로는 `Accept`에 `application/json`이 없을 때 HTML을 반환합니다.

| 메서드 | 경로 | 반환 파일 |
|--------|------|-----------|
| `GET` | `/` | `index.html` |
| `GET` | `/video/{video_id}` 🔀 | `player.html` |
| `GET` | `/channel/{channel_id}` 🔀 | `channel.html` |
| `GET` | `/channel/{channel_id}/manage` | `channel-manage.html` |
| `GET` | `/playlist/{playlist_id}` 🔀 | `playlist.html` |
| `GET` | `/library` | `library.html` |
| `GET` | `/setting` | `setting.html` |
| `GET` | `/login-page` | `login.html` |

- HTML은 빈 화면 틀만 내려주고, 페이지 스크립트가 같은 경로를 JSON으로 다시 요청해 내용을 채웁니다.
- `/channel/{channel_id}/manage`는 서버에서 소유권을 확인합니다: 비로그인 → `303` `/login-page`, 다른 사람 채널 → `303` `/channel/{channel_id}`, 없는 채널 → `404`.
- 정적 자산(CSS/JS)은 `/static/<file>` 에서 서빙됩니다.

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

회원 가입. 가입 후 백그라운드로 기본 아바타가 생성됩니다. 가입만 하고 로그인 쿠키는 발급하지 않습니다.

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
- `429` — rate limit (5회/분)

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
- `429` — rate limit (5회/분)

---

### DELETE /me

계정을 탈퇴합니다. **인증 필요.** 비밀번호로 본인 확인 후, 채널·업로드 영상(MinIO 객체/Mongo 문서/PG 행)·댓글·시청기록·구독·좋아요·재생목록·아바타·refresh 세션·유저 행을 모두 삭제하고 인증 쿠키를 제거합니다. 중간 단계가 실패하면 `500`을 반환하며, 유저 행이 남아 있어 같은 요청으로 재시도할 수 있습니다(외부 저장소 삭제는 idempotent).

**요청** (JSON)

```json
{ "password": "string" }
```

**응답** `204` — 본문 없음.

**에러**
- `400` — `"비밀번호가 올바르지 않습니다."`
- `401` — 미로그인
- `429` — rate limit (3회/분)
- `500` — 저장소 정리 실패 (`"계정 삭제 중 오류가 발생했습니다. (MinIO|MongoDB|PostgreSQL)"`)

---

## 채널 (Channel)

### POST /channel

로그인 사용자 소유의 채널을 생성합니다. **인증 필요.** 사용자당 채널 1개만 허용됩니다.
채널 이름은 별도로 받지 않고 **계정 이름(`User.name`)을 그대로 씁니다**(채널 이름의 단일 소스). 아바타를 첨부하면 계정 프로필 아바타도 함께 바뀝니다.

**요청 본문** (`multipart/form-data`)

| 필드 | 타입 | 필수 | 설명 |
|------|------|------|------|
| `avatar` | file | 아니오 | 채널(=프로필) 아바타 이미지 — [이미지 업로드](#이미지-업로드-아바타) 규칙 |

**응답** `201`

```json
{ "id": "string", "name": "string (계정 이름)", "owner_id": "string" }
```

**에러**
- `400` / `413` — 아바타 이미지 오류
- `401` — 인증 실패
- `409` — `"이미 채널이 있습니다."`

---

### GET /channel/{channel_id} 🔀

채널 상세 + 동영상 목록(페이지당 12개). **선택적 인증** — 소유자면 `is_owner: true`, 구독 중이면 `is_subscribed: true`.

`Accept: application/json`이 없으면 `channel.html`을 반환합니다([화면/데이터 공용 경로](#화면데이터-공용-경로-accept-헤더)).

**쿼리 파라미터**

| 이름 | 타입 | 기본값 | 설명 |
|------|------|--------|------|
| `page` | int (≥1) | 1 | 동영상 페이지 번호 |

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
  "is_subscribed": false,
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

- `total_views` — 채널 전체 조회수 합(소개 탭).
- `videos[].description`, `videos[].visibility` — 채널 관리 화면의 수정 모달 프리필용.

**에러**
- `404` — `"채널을 찾을 수 없습니다."`
- `422` — `page`가 1 미만

---

### PATCH /channel/{channel_id}

채널 정보를 수정합니다. **인증 필요, 소유자만.** 보낸 필드만 바뀝니다(PATCH).
채널 이름은 계정 이름(`User.name`)과 같은 값이라 `name`을 바꾸면 계정 이름도 바뀝니다. 아바타 업로드는 DB 커밋 전에 수행되어, 업로드가 실패하면 아무것도 바뀌지 않습니다.

**요청 본문** (`multipart/form-data`)

| 필드 | 타입 | 필수 | 설명 |
|------|------|------|------|
| `name` | string (≤50) | 아니오 | 채널(=계정) 이름. 공백만은 불가 |
| `description` | string (≤1000) | 아니오 | 채널 설명 |
| `avatar` | file | 아니오 | 채널(=프로필) 아바타 — [이미지 업로드](#이미지-업로드-아바타) 규칙 |

**응답** `200`

```json
{
  "id": "string",
  "name": "string",
  "description": "string",
  "avatar_url": "presigned URL | null"
}
```

**에러**
- `400` / `413` — 아바타 이미지 오류
- `401` — 인증 실패
- `403` — `"수정 권한이 없습니다."`
- `404` — `"채널을 찾을 수 없습니다."`
- `422` — `"이름은 빈 값일 수 없습니다."` / 길이 초과

---

### GET /channel/{channel_id}/playlists

채널 소유자의 **공개** 재생목록 목록(채널 페이지 재생목록 탭). 인증 불필요.

**응답** `200` — [`GET /playlists`](#get-playlists)와 같은 형식(`contains_video`는 항상 `null`).

**에러**
- `404` — `"채널을 찾을 수 없습니다."`

---

### POST /channel/{channel_id}/subscribe · DELETE /channel/{channel_id}/subscribe

채널을 구독 / 구독 취소합니다. **인증 필요.** 이미 같은 상태여도 오류 없이 현재 상태를 돌려줍니다.

**응답** `200`

```json
{ "subscribed": true, "subscribe_num": 0 }
```

**에러**
- `400` — `"자신의 채널은 구독할 수 없습니다."`
- `401` — 인증 실패
- `404` — `"채널을 찾을 수 없습니다."`

---

### POST /channel/upload

동영상 업로드 접수. **인증 필요.** 원본만 즉시 저장하고 트랜스코딩(1080/720/480/360p, 업스케일 없음)과 썸네일 추출은 백그라운드에서 수행하므로 `202`를 즉시 반환합니다. 채널이 없으면 자동 생성됩니다.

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

> 처리 상태는 `GET /video/{video_id}?count=0` 또는 채널 응답의 `status` 필드(`processing` → `ready`/`failed`)로 폴링합니다.
> 서버가 재시작되어 `processing`에 멈춘 영상은 다음 시작 때 자동으로 정리됩니다.

---

## 동영상 (Video)

### GET /videos

홈 피드(페이지당 12개). **선택적 인증.** 공개(`public`)·처리 완료(`ready`) 영상만 나옵니다.

- **로그인 + 추천 모델 있음** → 개인화 순서(추천 점수 × 카테고리 가중치).
- **비로그인 또는 추천 모델 없음** → 최신순.
- **`category` 지정** → 해당 카테고리의 최신순(개인화 없음).

**쿼리 파라미터**

| 이름 | 타입 | 기본값 | 설명 |
|------|------|--------|------|
| `page` | int (≥1) | 1 | 페이지 번호 |
| `seed` | string | — | 개인화 피드 셔플용 값. 같은 seed면 같은 순서(무한 스크롤 페이지가 일관됨), 새 seed면 순서가 바뀜. 클라이언트가 페이지 로드마다 한 번 만들어 모든 페이지 요청에 같은 값을 보냄. 없으면 점수 내림차순. 최신순 피드에서는 무시 |
| `category` | int (≥1) | — | 카테고리 id (`GET /categories`) |

**응답** `200`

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
      "uploaded_at": "ISO 8601 문자열"
    }
  ],
  "total": 0,
  "page": 1
}
```

> 삭제된 영상이 캐시에 섞이면 한 페이지가 12개보다 적게(또는 0개) 올 수 있습니다. 빈 페이지가 오면 더 불러오지 않습니다.

**에러**
- `422` — `page`/`category`가 1 미만

---

### GET /videos/subscriptions

구독한 채널들의 공개 영상 피드(최신순, 페이지당 12개). **인증 필요.**

**쿼리 파라미터** — `page` (int ≥1, 기본 1)

**응답** `200` — [`GET /videos`](#get-videos)와 같은 형식.

**에러**
- `401` — 인증 실패

---

### GET /video/{video_id} 🔀

재생용 메타데이터 + 화질별 presigned URL을 반환합니다. **선택적 인증.**

`Accept: application/json`이 없으면 `player.html`을 반환합니다([화면/데이터 공용 경로](#화면데이터-공용-경로-accept-헤더)).

- `<video>`가 MinIO에서 직접 받도록 presigned URL(6시간 유효)을 내려줍니다(Range 요청 지원 → 구간 탐색 가능). 만료되면 `?count=0`으로 다시 받아 이어 재생합니다.
- `private` 영상은 채널 소유자에게만 노출, 그 외에는 존재를 숨기기 위해 `404`.
- `ready` 영상을 조회하면 백그라운드에서 조회수가 1 증가하고, 로그인 사용자는 시청 기록이 남습니다(개인화 피드도 다시 계산).
- 아직 `ready`가 아니면(`processing`/`failed`) 상태만 반환합니다.

**쿼리 파라미터**

| 이름 | 타입 | 기본값 | 설명 |
|------|------|--------|------|
| `count` | int | 1 | `0`이면 새 시청으로 세지 않음 — 조회수 증가·시청 기록을 건너뜀(URL 만료 복구, 처리 상태 폴링용) |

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
  "like_count": 0,
  "liked": false,
  "resume_position_sec": 0,
  "default_url": "presigned URL | null",
  "qualities": [
    { "resolution": 720, "url": "presigned URL" }
  ]
}
```

- `liked` — 로그인 사용자가 좋아요를 눌렀는지(비로그인은 `false`).
- `resume_position_sec` — 이어볼 위치(초). 비로그인이거나 기록이 없으면 `0`.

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

나머지 필드는 `null`입니다.

**에러**
- `404` — `"영상을 찾을 수 없습니다."` (없는 영상 또는 권한 없는 private)

---

### PATCH /video/{video_id}

영상의 제목·설명·공개 범위를 수정합니다. **인증 필요, 채널 소유자만.** 보낸 필드만 바뀝니다(`null`/생략 = 그대로). 공개 범위가 바뀌면 홈 피드 캐시를 비워 비공개로 바꾼 영상이 피드에 남지 않게 합니다.

**요청 본문** (`application/json`)

```json
{
  "title": "string (≤100, 공백만 불가) | null",
  "description": "string | null",
  "visibility": "public | unlisted | private | null"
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
- `422` — 빈 제목 / 허용되지 않는 공개 범위

---

### DELETE /video/{video_id}

영상을 삭제합니다. **인증 필요, 채널 소유자만.** MinIO(원본·변환본·썸네일) → MongoDB(댓글·시청 기록) → PostgreSQL 순서로 지우며, 중간에 실패하면 PG 행이 남아 같은 요청으로 재시도할 수 있습니다.

**응답** `204` — 본문 없음

**에러**
- `401` — 인증 실패
- `403` — `"삭제 권한이 없습니다."`
- `404` — `"영상을 찾을 수 없습니다."`
- `500` — `"영상 삭제 중 오류가 발생했습니다. (MinIO|MongoDB|PostgreSQL)"`

---

### POST /video/{video_id}/like · DELETE /video/{video_id}/like

좋아요 / 좋아요 취소. **인증 필요.** 이미 같은 상태여도 오류 없이 현재 상태를 돌려줍니다.

**응답** `200`

```json
{ "liked": true, "like_count": 0 }
```

**에러**
- `401` — 인증 실패
- `404` — `"영상을 찾을 수 없습니다."`

---

### POST /video/{video_id}/progress

현재 시청 위치를 저장합니다(이어보기, 라이브러리 진행바). **인증 필요.** 플레이어가 재생 중 주기적으로, 그리고 페이지를 떠날 때 보냅니다.

**요청 본문** (`application/json`)

```json
{ "position_sec": 0 }
```

- `position_sec` — 0 이상의 정수(초)

**응답** `204` — 본문 없음

**에러**
- `401` — 인증 실패
- `422` — 음수 또는 정수가 아님

---

## 댓글 (Comment)

### GET /video/{video_id}/comments

영상의 댓글 목록(최신순, 최대 50개). **선택적 인증.** 볼 수 없는 영상(없음, 권한 없는 private, 아직 `ready` 아님)이면 `404` — 비공개 영상 id만으로 댓글이 새지 않도록 막습니다.

**응답** `200`

```json
{
  "comments": [
    {
      "id": "string",
      "text": "string",
      "user_id": "string",
      "author_name": "string",
      "author_avatar": "presigned URL | null",
      "likes": 0,
      "created_at": "ISO 8601 문자열 | null"
    }
  ],
  "total": 0
}
```

**에러**
- `404` — `"영상을 찾을 수 없습니다."`

---

### POST /video/{video_id}/comments

댓글을 작성합니다. **인증 필요.** 볼 수 있는 영상에만 달 수 있습니다.

**요청 본문** (`application/json`)

```json
{ "text": "string (≤1000, 공백만 불가)" }
```

**응답** `201` — 작성된 댓글 1개 ([`GET`](#get-videovideo_idcomments)의 `comments[]` 항목과 같은 형식)

**에러**
- `401` — 인증 실패
- `404` — `"영상을 찾을 수 없습니다."`
- `422` — 빈 댓글 / 1000자 초과

---

### DELETE /video/{video_id}/comments/{comment_id}

댓글을 삭제합니다. **인증 필요, 작성자만.** 다른 사람 댓글이거나 없는 댓글이면 구분 없이 `404`입니다.

**응답** `204` — 본문 없음

**에러**
- `401` — 인증 실패
- `404` — `"댓글을 찾을 수 없습니다."`

---

## 재생목록 (Playlist)

### POST /playlist

재생목록을 만듭니다. **인증 필요.**

**요청 본문** (`application/json`)

```json
{ "name": "string (≤100, 공백만 불가)", "is_public": false }
```

- `is_public` — 생략하면 `false`(비공개).

**응답** `201`

```json
{ "id": 0, "name": "string", "is_public": false, "video_count": 0, "contains_video": null }
```

**에러**
- `401` — 인증 실패
- `422` — 빈 이름 / 100자 초과

---

### GET /playlists

내 재생목록 목록. **인증 필요.**

**쿼리 파라미터**

| 이름 | 타입 | 기본값 | 설명 |
|------|------|--------|------|
| `video` | string | — | 영상 id. 주면 항목마다 그 영상이 담겨 있는지(`contains_video`)를 채워 줌 — 플레이어의 「저장」 모달용 |

**응답** `200`

```json
{
  "playlists": [
    {
      "id": 0,
      "name": "string",
      "is_public": false,
      "video_count": 0,
      "contains_video": "boolean | null"
    }
  ]
}
```

- `contains_video` — `?video=`로 요청했을 때만 `true`/`false`, 아니면 `null`.
- 응답에 대표 썸네일은 없습니다.

**에러**
- `401` — 인증 실패

---

### GET /playlist/{playlist_id} 🔀

재생목록 상세 + 담긴 영상 카드. **선택적 인증.**

`Accept: application/json`이 없으면 `playlist.html`을 반환합니다([화면/데이터 공용 경로](#화면데이터-공용-경로-accept-헤더)).

- 비공개 재생목록은 소유자가 아니면 `404`(존재를 숨김).
- 담긴 영상 중 `ready`가 아니거나, `private`인데 보는 사람이 그 영상의 채널 소유자가 아닌 영상은 목록에서 빠집니다. `video_count`는 실제로 보이는 개수입니다.

**응답** `200` (JSON)

```json
{
  "id": 0,
  "name": "string",
  "is_public": false,
  "is_owner": true,
  "video_count": 0,
  "videos": [
    {
      "id": "string",
      "title": "string",
      "channel_id": "string",
      "channel_name": "string",
      "channel_avatar": "presigned URL | null",
      "thumbnail_url": "presigned URL | null",
      "views": 0,
      "uploaded_at": "ISO 8601 문자열"
    }
  ]
}
```

**에러**
- `404` — `"재생목록을 찾을 수 없습니다."`
- `422` — `playlist_id`가 정수가 아님

---

### DELETE /playlist/{playlist_id}

재생목록을 삭제합니다. **인증 필요, 소유자만.** 담긴 영상 자체는 지워지지 않습니다.

**응답** `204` — 본문 없음

**에러**
- `401` — 인증 실패
- `403` — `"권한이 없습니다."`
- `404` — `"재생목록을 찾을 수 없습니다."`

---

### POST /playlist/{playlist_id}/video/{video_id} · DELETE /playlist/{playlist_id}/video/{video_id}

내 재생목록에 영상을 추가 / 제거합니다. **인증 필요, 소유자만.** 추가는 멱등입니다(이미 담겨 있어도 오류 없음).

**응답** `200`

```json
{ "playlist_id": 0, "video_id": "string", "contains": true, "video_count": 0 }
```

**에러**
- `401` — 인증 실패
- `403` — `"권한이 없습니다."`
- `404` — `"재생목록을 찾을 수 없습니다."` / `"영상을 찾을 수 없습니다."`(추가 시 없는 영상)

---

## 시청 기록 (History)

### GET /history

내 시청 기록(최근 본 순, 최대 50개). **인증 필요.** 영상을 열 때(`GET /video/{id}`) 기록되고, 위치는 `POST /video/{id}/progress`로 갱신됩니다. 삭제된 영상은 빠집니다.

**응답** `200`

```json
{
  "history": [
    {
      "id": "string",
      "title": "string",
      "channel_id": "string",
      "channel_name": "string",
      "channel_avatar": "presigned URL | null",
      "thumbnail_url": "presigned URL | null",
      "uploaded_at": "ISO 8601 문자열",
      "duration_sec": 0,
      "position_sec": 0,
      "watched_at": "ISO 8601 문자열 | null"
    }
  ]
}
```

- `position_sec` / `duration_sec` — 이어보기 진행률 계산용.

**에러**
- `401` — 인증 실패

---

## 카테고리 · 추천 (Category / Recommend)

### GET /categories

카테고리 목록(홈 카테고리 칩 바). 인증 불필요. 서버 시작 시 기본 카테고리가 채워집니다.

**응답** `200`

```json
{ "categories": [{ "id": 1, "name": "엔터테인먼트" }] }
```

---

### GET /me/category-weights

추천 카테고리 가중치. **선택적 인증** — 비로그인은 균등 기본값(전부 5)을 내려줍니다.

**응답** `200`

```json
{
  "weights": [5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5],
  "categories": [
    { "category_index": 0, "category_name": "엔터테인먼트", "weight": 5 }
  ],
  "temperature": 3.0
}
```

- `weights` — 정해진 카테고리 순서의 15개 정수(0~10).
- `categories` — 슬라이더 표시용 이름 + 값. `category_index` 순서가 `weights` 순서와 같습니다.
- `temperature` — 재랭킹 softmax 온도(`RECOMMEND_TEMPERATURE`, 기본 3.0). 최종 점수 = 추천 점수 × softmax(weights / T)[영상 카테고리].

---

### PUT /me/category-weights

가중치를 저장합니다. **인증 필요.** 저장 후 새 가중치로 개인화 피드를 **다시 계산해 캐시에 채운 뒤** 응답하므로 몇 초 걸릴 수 있습니다(클라이언트는 "재조정 중" 안내를 띄움). 응답 직후 홈 피드를 다시 받으면 새 순서가 바로 반영됩니다.

**요청 본문** (`application/json`)

```json
{ "weights": [5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5] }
```

**응답** `200` — [`GET /me/category-weights`](#get-mecategory-weights)와 같은 형식.

**에러**
- `401` — 인증 실패
- `422` — `"카테고리 가중치는 정확히 15개여야 합니다."` / `"가중치는 0~10 정수여야 합니다."`
