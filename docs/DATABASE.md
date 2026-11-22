# 데이터베이스 구조

Video Web은 데이터를 성격에 따라 세 저장소에 나눠 둡니다.

| 저장소 | 용도 | 접근 코드 |
|---|---|---|
| **PostgreSQL** | 관계형 데이터: 유저·채널·영상·구독·좋아요·재생목록·세션·추천 프로필 | `data/tables/` (SQLModel), `data/<도메인>.py` |
| **MongoDB** (`video_web` DB) | 쓰기가 잦거나 형태가 유연한 문서: 댓글·시청 기록 | `data/docs/` (Pydantic), `data/comment.py`, `data/watch_history.py` |
| **MinIO** (`media` 버킷) | 미디어 파일: 원본·화질별 영상·썸네일·아바타 | `data/objects.py`, `data/video.py`, `data/user_avatar.py` |

> 경로는 모두 `video_web_src/backend/` 기준입니다. 테스트는 PostgreSQL 대신 인메모리 SQLite를 쓰고 MongoDB/MinIO는 monkeypatch합니다(`tests/conftest.py`).

---

## 1. PostgreSQL

테이블은 서버 시작 시 `create_db_and_tables()`가 생성합니다(별도 마이그레이션 도구 없음). 카테고리 행은 `seed_categories()`가 멱등하게 시드합니다.

### ER 다이어그램

```mermaid
erDiagram
    user ||--o| channel : "소유 (1:1)"
    user ||--o{ subscription : ""
    channel ||--o{ subscription : ""
    channel ||--o{ video : ""
    category ||--o{ video : ""
    video ||--o{ videovariant : "화질별 파일"
    user ||--o{ videolike : ""
    video ||--o{ videolike : ""
    user ||--o{ playlist : ""
    playlist ||--o{ playlistvideo : ""
    video ||--o{ playlistvideo : ""
    user ||--o{ refreshtoken : "로그인 세션"
    user ||--o{ recommendprofile : ""

    user {
        str id PK "로그인 아이디(username)"
        str password "bcrypt 해시"
        str name
        str email UK
        str avatar_url "MinIO 키"
    }
    channel {
        str id PK "uuid4"
        str owner_id FK,UK
        str description
        int subscribe_num
        datetime created_at
    }
    category {
        int id PK
        str name UK
    }
    video {
        str id PK "uuid4"
        str channel_id FK
        int category_id FK
        str title
        str description
        str minio_key
        str visibility "public / private"
        str status "processing / ready / failed"
        str thumbnail_key
        int duration_sec
        int view_count
        datetime uploaded_at
    }
    videovariant {
        int id PK
        str video_id FK
        int resolution "1080/720/480/360"
        str minio_key
    }
    subscription {
        str user_id PK,FK
        str channel_id PK,FK
        datetime created_at
    }
    videolike {
        int id PK
        str user_id FK
        str video_id FK
        bool is_like
    }
    playlist {
        int id PK
        str user_id FK
        str name
        bool is_public
    }
    playlistvideo {
        int playlist_id PK,FK
        str video_id PK,FK
        int sort_order
    }
    refreshtoken {
        str jti PK
        str user_id FK
        datetime expires_at
        datetime created_at
    }
    recommendprofile {
        int id PK
        str user_id FK
        str name
        bool is_active
        json weights "15-int 벡터"
        datetime created_at
    }
```

### 테이블 설명

| 테이블 | 파일 | 설명 | 제약·인덱스 |
|---|---|---|---|
| `user` | `tables/user.py` | 계정. `id`는 가입 시 입력한 아이디이고, `name`은 채널 이름으로도 쓰인다(단일 출처). | `email` unique |
| `channel` | `tables/channel.py` | 유저당 최대 1개 채널. `subscribe_num`은 구독자 수 캐시 값. | `owner_id` unique |
| `category` | `tables/category.py` | 영상 카테고리. `recommend_system/core/config.py`의 `DEFAULT_CATEGORIES`로 시드. | `name` unique |
| `video` | `tables/video.py` | 영상 메타데이터. `minio_key`는 재생 기본 파일, `status`는 트랜스코딩 상태. | `status` 인덱스 (멈춘 `processing` 복구용) |
| `videovariant` | `tables/video_variant.py` | 한 영상의 화질별 mp4. 업스케일 없이 원본 이하 해상도만 생성. | `(video_id, resolution)` unique |
| `subscription` | `tables/subscription.py` | 유저 → 채널 구독. | 복합 PK `(user_id, channel_id)` |
| `videolike` | `tables/video_like.py` | 좋아요/싫어요(`is_like`). | `(user_id, video_id)` unique |
| `playlist` | `tables/playlist.py` | 재생목록. 비공개(`is_public=false`)는 소유자 외에는 404. | — |
| `playlistvideo` | `tables/playlist_video.py` | 재생목록–영상 연결. 같은 영상 중복 추가는 멱등. | 복합 PK + `uq_playlistvideo` |
| `refreshtoken` | `tables/refresh_token.py` | refresh 토큰 서버측 세션. `/refresh` 시 행을 원자적으로 소비하고 새로 발급. 행이 없으면 재사용·폐기된 토큰으로 보고 401. | `user_id` 인덱스 |
| `recommendprofile` | `tables/recommend.py` | 유저별 추천 프로필. `weights`는 `DEFAULT_CATEGORIES` 순서의 15개 정수(0–10, 기본 5) JSON 배열. | `user_id` 인덱스 |

### 영상 상태 흐름 (`video.status`)

```
업로드 → processing ──(ffmpeg 트랜스코딩 성공)──▶ ready
                   └─(실패)────────────────────▶ failed
```

- `processing` 중 서버가 재시작되면 `reap_stuck_processing_videos()`가 시작 시 정리합니다.
- 피드·재생목록·채널 목록에는 `ready` 영상만 노출되고, 조회수도 `ready` 영상만 올라갑니다.

---

## 2. MongoDB

DB 이름은 `video_web`이며, 인덱스는 서버 시작 시 `create_indexes()`가 만듭니다. 문서 스키마는 `data/docs/`에 있습니다.

| 컬렉션 | 스키마 | 상태 | 인덱스 |
|---|---|---|---|
| `comments` | `CommentDocument` | 사용 중 | `(video_id, created_at desc)` |
| `watch_history` | `WatchHistoryDocument` | 사용 중 | `user_id`, `(user_id, video_id)` |
| `user_feedback` | `UserFeedbackDocument` | 스키마만 있음 (읽기/쓰기 로직 없음) | `(user_id, video_id)` |
| `channel_posts` | `ChannelPostDocument` | 스키마만 있음 (채널 게시판 UI만 존재) | `channel_id` |

### `comments`

| 필드 | 타입 | 설명 |
|---|---|---|
| `_id` | ObjectId | 응답에서는 문자열로 변환 |
| `video_id` | str | PG `video.id` |
| `user_id` | str | 작성자 PG `user.id` (응답 시 PG에서 이름·아바타를 붙임) |
| `text` | str | 본문 |
| `likes` | int | 기본 0 |
| `created_at` | datetime (UTC) | 최신순 정렬 기준 |

### `watch_history`

`(user_id, video_id)`당 문서 하나를 upsert합니다. 이어보기 위치와 추천 모델 학습·서빙 입력으로 쓰입니다.

| 필드 | 타입 | 갱신 방식 |
|---|---|---|
| `user_id`, `video_id` | str | upsert 필터 키 |
| `watched_at` | datetime | 열 때마다 `$set` (최근 본 순 정렬) |
| `created_at` | datetime | 최초 삽입 시에만 |
| `position_sec` | int | 값이 주어질 때만 `$set` (페이지를 열기만 해서는 0으로 덮어쓰지 않음) |
| `channel_id`, `category_id`, `duration_sec` | 메타 | 주어지면 `$set`. 옛 문서에는 없을 수 있어 Optional이고, 다음 시청 때 채워짐 |

---

## 3. MinIO

모든 객체는 `media` 버킷 하나에 저장합니다(`ensure_bucket()`이 시작 시 생성). 클라이언트에는 presigned URL로만 내보냅니다. 기본 만료는 1시간, 영상 재생 URL은 6시간입니다.

| 키 | 내용 | 참조하는 곳 |
|---|---|---|
| `videos/{video_id}/raw` | 업로드 원본 (트랜스코딩 입력) | `video.minio_key` (변환 전) |
| `videos/{video_id}/{resolution}p.mp4` | 화질별 변환본 | `videovariant.minio_key` |
| `videos/{video_id}/thumbnail.jpg` | 자동 추출 썸네일 | `video.thumbnail_key` |
| `videos/{video_id}/thumbnail{ext}` | 직접 업로드한 썸네일 | `video.thumbnail_key` |
| `avatars/{user_id}.png` | 가입 시 생성되는 기본 아바타 | `user.avatar_url` |
| `avatars/{user_id}{ext}` | 채널 관리에서 바꾼 아바타 | `user.avatar_url` |

영상 하나의 파일은 모두 `videos/{video_id}/` 아래에 있어서, 삭제할 때 이 prefix 단위로 한꺼번에 지웁니다.

---

## 4. 저장소 간 관계와 삭제 순서

저장소 사이에는 외래 키가 없어서 문자열 ID(`user.id`, `video.id`, `channel.id`)로 연결됩니다. 그래서 정합성은 삭제 순서로 지킵니다.

**영상 삭제** (`services/video.py:delete_video_owned` → `delete_video_storage`):

```
MinIO videos/{id}/*  →  MongoDB (comments, watch_history, user_feedback)  →  PostgreSQL 행
```

**계정 탈퇴** (`services/account.py:delete_account`):

```
영상마다 delete_video_storage  →  유저 Mongo 문서  →  MinIO 아바타  →  PostgreSQL 행
```

외부 저장소(MinIO, MongoDB)를 먼저 지우고 PostgreSQL 행을 마지막에 지웁니다. 중간에 실패해도 PG 행이 남아 있으니 같은 요청을 다시 보내면 이어서 정리됩니다(앞 단계들은 멱등).

**캐시**: 홈 피드(`_feed_cache`)와 개인화 피드(`_personalized_cache`)는 DB가 아니라 프로세스 메모리 `TTLCache`입니다. 영상 공개 여부가 바뀌거나 삭제되면 비워집니다.
