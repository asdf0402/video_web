# 미구현 기능의 보류된 스키마 설계 (Deferred Schema Designs)

이 문서는 **아직 읽기/쓰기 로직과 엔드포인트가 없는** 기능의 데이터 스키마 설계를
보존한다. 예전에는 이 스키마들이 빈 골격(테이블/문서 클래스)으로 라이브 코드에
등록돼 있었는데, "구현된 기능"과 "선점된 구조"가 코드상 구분되지 않아 추적 비용이
컸다. 그래서 M1 정리에서 라이브 등록을 걷어내고 설계만 여기로 옮겼다.

기능을 실제로 붙일 때는 아래 정의를 해당 위치로 되살린 뒤(테이블은
`postgresql_table/__init__.py`, 문서는 `mongodb_doc/__init__.py`에 재등록),
CRUD 로직(`*_logic/`)과 라우터(`web/`)·서비스(`services/`)를 함께 추가한다.

---

## 1. 플레이리스트 (PostgreSQL)

영상을 사용자가 모아 담는 재생목록. 영상 삭제 시
`services.video.delete_video_owned`가 `PlaylistVideo` 행도 함께 정리하도록
되살려야 한다(현재는 플레이리스트가 없어 정리 대상도 없다).

```python
# postgresql_table/playlist_table.py
from sqlmodel import Field, SQLModel


class Playlist(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: str = Field(foreign_key="user.id")
    name: str
    is_public: bool = False
```

```python
# postgresql_table/playlist_video_table.py
from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


class PlaylistVideo(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint("playlist_id", "video_id", name="uq_playlistvideo"),
    )
    playlist_id: int = Field(foreign_key="playlist.id", primary_key=True)
    video_id: str = Field(foreign_key="video.id", primary_key=True)
    sort_order: int = 0
```

---

## 2. 추천 프로필 (PostgreSQL)

카테고리 가중치 기반의 개인화 추천 프로필. `user_feedback`(아래) 신호로 가중치를
산정하는 것을 전제로 설계됐다.

```python
# postgresql_table/recommend_table.py
from datetime import datetime, timezone

from sqlmodel import Field, SQLModel


class RecommendProfile(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: str = Field(foreign_key="user.id")
    name: str
    is_active: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class CategoryWeight(SQLModel, table=True):
    profile_id: int = Field(foreign_key="recommendprofile.id", primary_key=True)
    category_id: int = Field(foreign_key="category.id", primary_key=True)
    weight: float = 1.0
```

---

## 3. 채널 게시판 글 (MongoDB `channel_posts`)

채널 페이지의 "게시판" 탭(`channel.html`)은 현재 UI만 있고 백엔드가 없다.
`CommentDocument`와 같은 스타일(작성자/본문/좋아요/작성시각).

```python
# mongodb_doc/channel_post.py
from datetime import datetime, timezone

from pydantic import BaseModel, Field


class ChannelPostDocument(BaseModel):
    channel_id: str
    user_id: str
    text: str
    likes: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
```

되살릴 때 인덱스도 함께(`mongodb_init.create_indexes`):

```python
await db.channel_posts.create_index("channel_id")
```

---

## 4. 유저 피드백 신호 (MongoDB `user_feedback`)

`(user_id, video_id)`당 한 문서. 추천 프로필 가중치 산정에 쓸 명시 피드백 신호
(`kind`: 예 `"like"` / `"dislike"` / `"not_interested"`).

```python
# mongodb_doc/user_feedback.py
from datetime import datetime, timezone

from pydantic import BaseModel, Field


class UserFeedbackDocument(BaseModel):
    user_id: str
    video_id: str
    kind: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
```

되살릴 때:
- 인덱스(`mongodb_init.create_indexes`): `await db.user_feedback.create_index([("user_id", 1), ("video_id", 1)])`
- 영상 삭제 정리(`mongodb_logic.delete_video_documents`):
  `await db.user_feedback.delete_many({"video_id": video_id})`
