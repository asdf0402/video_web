# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

A video web application with a Korean-language UI: a FastAPI backend and a plain HTML/CSS/JS frontend (no framework or bundler). Users sign up/log in (JWT in httponly cookies), create a channel, upload videos, stream them, like videos, and subscribe to channels. Uploaded videos are transcoded with ffmpeg into multiple resolutions (1080/720/480/360p) with auto-extracted thumbnails, and served via presigned URLs. Data is split across three stores: PostgreSQL (relational), MinIO (object storage for media), and MongoDB (documents).

## Tech Stack

- **Language**: Python 3.13
- **Web framework**: FastAPI (+ SQLModel / SQLAlchemy for the ORM)
- **Relational DB**: PostgreSQL (SQLite in-memory is used for tests)
- **Object storage**: MinIO (S3-compatible, accessed via `boto3`) — raw uploads, transcoded variants, thumbnails, avatars
- **Document store**: MongoDB (via `motor`, async)
- **Auth**: `python-jose` (JWT) + `passlib[bcrypt]` for password hashing
- **Rate limiting**: `slowapi`
- **Images**: `Pillow` (generates default avatars)
- **Transcoding**: system `ffmpeg`/`ffprobe` binaries invoked via `subprocess`
- **Other**: `python-dotenv`, `pydantic[email]`
- **Testing**: `pytest`
- **Frontend**: Plain HTML/CSS/JS (no framework/bundler)
- **Virtual environment**: `.video_web/` (Python venv in project root)

> Note: dependencies are declared in `requirements.txt` (pinned to the versions in the `.video_web` venv). `pyproject.toml` currently only holds pytest config.

## Development Commands

```bash
# Activate virtual environment
source .video_web/bin/activate

# Install dependencies
pip install -r requirements.txt

# Run the backend server
uvicorn video_web_src.backend.main:app --reload

# Run tests (config lives in pyproject.toml: testpaths=tests, pythonpath=.)
python -m pytest

# ffmpeg must be installed on the system for transcoding
sudo apt install -y ffmpeg
```

Required environment variables (read at import time from `.env`, gitignored): `POSTGRESQL_URL`, `MONGO_URL`, `MINIO_ENDPOINT`, `MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY`, `SECRET_KEY`. Optional: `ENV` (`production` disables SQL echo and enables `secure` cookies), `MAX_UPLOAD_BYTES` (default 2GB), `FFMPEG_TIMEOUT_SEC`, `FFPROBE_TIMEOUT_SEC`.

## Architecture

The backend is layered by responsibility, and within each layer files are named by domain (`video`, `channel`, `auth`), so the same domain lines up across `web/`, `services/`, and `data/`.

### Backend (`video_web_src/backend/`)

**Entry point**
- `main.py` — FastAPI app. `lifespan` startup runs `create_db_and_tables()`, `create_indexes()` (Mongo), `ensure_bucket()` (MinIO), and `reap_stuck_processing_videos()`. Registers exception handlers (`UserAlreadyExists`→409, `RequestValidationError`→Korean 422 message, `SQLAlchemyError`→503), wires the slowapi limiter, mounts `/static`, and includes the `web` router. HTML pages are served by explicit routes (not StaticFiles) to avoid duplicate URLs.

**`web/` — routers (thin; each returns a ready-to-serialize dict from a service), aggregated in `web/__init__.py`**
- `pages.py` — HTML page routes: `GET /`, `/setting`, `/library`, `/login-page`.
- `auth.py` — `POST /login`, `/refresh`, `/logout`, `/sign-in`, `GET /me` (login/sign-in/refresh are rate-limited).
- `account.py` — `POST /me/password` (change password; revokes all refresh sessions, re-issues the caller's), `POST /me/email` (change email, password-confirmed), `DELETE /me` (account deletion with cross-store cascade + cookie clearing). All rate-limited and login-required.
- `category.py` — `GET /categories` (public id+name list for the home chip bar; rows are seeded at startup by `seed_categories`).
- `channel.py` — `POST /channel`, `GET /channel/{channel_id}` (one endpoint serves both: `channel.html` for browser navigation, or JSON when the request sends `Accept: application/json` — `channel.js` fetches the same path to fill the page), `PATCH /channel/{channel_id}` (owner-only channel edit: name = owner's `User.name` single source, description, avatar via multipart), `GET /channel/{channel_id}/playlists` (owner's public playlists, anonymous OK), `POST`/`DELETE /channel/{channel_id}/subscribe` (subscribe/unsubscribe), `POST /channel/upload`.
- `playlist.py` — `POST /playlist` (create), `GET /playlists` (mine, login-required; `?video=` adds a per-item `contains_video` flag for the player save modal), `GET /playlist/{id}` (same `Accept` split: `playlist.html` or `PlaylistDetailOut` JSON; private playlists are 404 to non-owners), `DELETE /playlist/{id}`, `POST`/`DELETE /playlist/{id}/video/{video_id}` (add/remove, add is idempotent).
- `video.py` — `GET /videos` (home feed; async — awaits Mongo watch-history for the personalized query tower when a model is loaded, then offloads the sync/torch work to a threadpool; `?category=` serves a category-filtered recency feed instead, bypassing personalization), `GET /video/{video_id}` (same single-endpoint `Accept` split as channel: `player.html` for browser navigation, JSON playback data otherwise; increments view count for `ready` videos in a background task on the JSON path, and records watch history with the video's channel/category/duration meta), `PATCH /video/{video_id}` (owner-only title/description/visibility edit; a visibility change clears both feed caches so a newly-private video can't linger in the 18h personalized cache), `DELETE /video/{video_id}`, `POST`/`DELETE /video/{video_id}/like` (like/unlike), `GET`/`POST /video/{video_id}/comments` + `DELETE /video/{video_id}/comments/{comment_id}` (comments; GET allows anonymous, POST/DELETE require login, DELETE is author-only).
- `paths.py` — `FRONTEND_DIR` constant shared by page-serving routes.

**`services/` — business logic (domain-named)**
- `auth.py` — JWT access/refresh tokens, `login()`, `register_user()`, `get_current_user()` / `get_current_user_optional()`, `refresh_access_token()`, `logout()`. Refresh tokens carry a `jti` stored server-side (`RefreshToken` table): `/refresh` atomically consumes the old jti row (reuse of a rotated/revoked token → 401) and verifies the user still exists; access tokens carry the jti as `sid` so logout can revoke the session row. Cookies are httponly + samesite=lax; refresh cookie scoped to `/refresh`.
- `account.py` — `change_password()`, `change_email()`, `delete_account()` (계정 탈퇴: per-video `delete_video_storage` → user Mongo docs → MinIO avatar → PG rows last, so failures stay retryable — same contract as 영상 삭제).
- `security.py` — `hash_password()` / `verify_password()` (passlib bcrypt).
- `avatar.py` — generates a default avatar image (Pillow) and uploads it in a background task on signup.
- `category.py` — `list_categories()` (chip-bar list).
- `channel.py` — `create_channel()`, `get_channel_data()` (includes `total_views` for the about tab), `update_channel_owned()` (name/description/avatar; MinIO avatar upload happens before the DB commit, same rationale as channel creation), `set_subscription()`.
- `playlist.py` — `create_playlist()`, `get_my_playlists()`, `delete_playlist_owned()`, `set_playlist_video()`, `get_playlist_detail()` (private → 404 for non-owners; filters out non-ready videos and other users' private videos from the cards), `get_channel_public_playlists()`. Ownership checks mirror `delete_video_owned` (404/403).
- `video.py` — `get_videos_feed()` (builds the home-feed response dict; served from a shared `TTLCache` keyed by `(category_id, page)` — `None` for the global feed), `get_playback_data()`, `set_video_like()`, `update_video_owned()` (PATCH; clears both feed caches only when visibility changed), `delete_video_owned()` / `delete_video_storage()` (the latter is the permission-free MinIO→Mongo→PG cleanup shared with account deletion); also watch-history and comment helpers (`add_video_comment()`/`get_video_comments()`/`delete_video_comment()`, enriching Mongo docs with PostgreSQL author meta).
- `upload.py` — `create_video_upload()` (fast path: stream raw to MinIO with a size cap, create `Video(status="processing")`), `process_video()` (background: ffmpeg transcode → variants/thumbnail → `status="ready"`), `reap_stuck_processing_videos()` (recover videos stuck in `processing` after a worker restart).
- `transcode.py` — ffmpeg/ffprobe `subprocess` helpers: `probe()`, `target_resolutions()`, `transcode()`, `extract_thumbnail()`. Resolution ladder 1080/720/480/360, no upscaling.

**`data/` — storage access, organized like `web/`/`services/`: one domain module per file**
- `database_init/` — per-store client/engine setup: `postgresql.py` (engine, `get_session`/`SessionDep`, `create_db_and_tables`), `mongodb.py` (motor client, `get_database`, `create_indexes`), `minio.py` (lazy boto3 client, `BUCKET_NAME`, `ensure_bucket`). Common names are re-exported via `database_init/__init__.py`, so callers write `from ..data.database_init import SessionDep`.
- Domain modules at `data/` root — each function touches a single store; the store is visible in the function name where domains span stores. PostgreSQL: `channel.py`, `category.py`, `playlist.py` (Playlist/PlaylistVideo CRUD: per-user lists, video-count aggregation, contains-lookup, idempotent add via `uq_playlistvideo`), `subscription.py`, `video_like.py`, `refresh_token.py` (server-side refresh-token sessions: create/consume/delete/purge, plus per-user revocation). MongoDB: `comment.py`, `watch_history.py`. MinIO: `objects.py` (shared presign/download/delete helpers; `get_presigned_url()` defaults to 1h expiry, video URLs 6h), `user_avatar.py`. Multi-store modules with per-store sections: `video.py` (`delete_video_rows` / `delete_video_documents` / `delete_video_objects`) and `user.py` (PG user CRUD + `delete_user_rows`, Mongo `delete_user_documents`). Callers import domain modules with a `_data` alias mirroring the web→service convention: `from ..data import video as video_data` (the bare `objects`/`user_avatar` names are used as-is).
- `tables/` — SQLModel tables (`user`, `channel`, `video`, `video_variant`, `category`, `playlist`, `playlist_video`, `subscription`, `video_like`, `recommend`, `refresh_token`), all re-exported via `tables/__init__.py` (which also registers SQLModel metadata).
- `docs/` — Pydantic MongoDB document schemas mirroring `tables/` (`CommentDocument`, `WatchHistoryDocument`, …) — schema/serialization only; CRUD stays in the domain modules.
- The data layer never raises `HTTPException` or orchestrates other stores — it raises domain exceptions from `data/exceptions.py` (e.g. `ChannelAlreadyExists`, `VideoDeletionError`) and HTTP mapping happens in `services/` or `main.py`. Cross-store cleanup (영상 삭제: MinIO→MongoDB→PostgreSQL) lives in `services/video.py:delete_video_owned`, while `data/video.py:delete_video_rows` only deletes PG rows.
- `exceptions.py` — domain exceptions raised by the data layer (no HTTP coupling): `UserAlreadyExists`/`ChannelAlreadyExists` (mapped to 409 by handlers in `main.py`), `VideoDeletionError`/`AccountDeletionError` (mapped to 500 by `services/video.py`/`services/account.py`).

**`model/` — request & response models**
- Request: `user.py` (`UserLogin`, `UserSignup`, `PasswordChangeForm`, `EmailChangeForm`, `AccountDeleteForm` — password/blank validation shared via `_check_bcrypt_limit`), `upload.py` (`VideoUploadForm`), `channel.py` (`ChannelCreateForm`, `ChannelUpdateForm` — multipart dataclasses, so blank-name validation lives in the service), `video.py` (`VideoUpdateForm` — PATCH semantics, None = leave unchanged), `playlist.py` (`PlaylistCreateForm`), `history.py` (`WatchProgressForm`), `comment.py` (`CommentCreateForm` with blank/length validation).
- Response: `response.py` (`MeOut`, `CategoryOut`/`CategoryListOut`, `FeedOut`/`VideoCardOut`, `PlaybackOut`/`QualityOut`, `ChannelDetailOut`/`ChannelVideoOut`, `ChannelCreateOut`, `ChannelUpdateOut`, `VideoUpdateOut`, `PlaylistOut`/`PlaylistListOut`/`PlaylistDetailOut`/`PlaylistVideoStateOut`, `SubscriptionOut`, `LikeStateOut`, `CommentOut`/`CommentListOut`, `HistoryItemOut`/`HistoryListOut`) — wired to routes via `response_model=` for OpenAPI typing and contract fixing. Services still return plain dicts; FastAPI serializes/validates them. The dual HTML/JSON routes (`GET /video/{id}`, `GET /channel/{id}`, `GET /playlist/{id}`) set `response_model` for the JSON branch — returning a `Response` (e.g. `FileResponse`) bypasses it so the HTML branch is unaffected.
- All re-exported from `model/__init__.py`.

**Shared utilities**
- `limiter.py` — slowapi `Limiter` + rate-limit constants (`LOGIN_RATE_LIMIT`, `SIGNIN_RATE_LIMIT`, `REFRESH_RATE_LIMIT`, `PASSWORD_CHANGE_RATE_LIMIT`, `EMAIL_CHANGE_RATE_LIMIT`, `ACCOUNT_DELETE_RATE_LIMIT`).
- `cache.py` — `TTLCache`, a thread-safe in-memory shared cache (single process; would need Redis under multiple workers).

### Frontend (`video_web_src/frontend/`)

CSS/JS assets are served at `/static/<file>` by FastAPI; all HTML `<link>` and `<script>` refs use `/static/` absolute paths. There is no bundler or build step — edit HTML/CSS/JS directly.

- `index.html` + `index.css` + `index.js` — Home page (served at `/`). Fixed top search bar, a horizontally-scrolling category chip bar under it (fetches `GET /categories`; a chip click reloads the grid with `GET /videos?category=`), fixed bottom nav (카테고리, 핫한 동영상, 홈, 구독, 라이브러리 — 홈/라이브러리 navigate via `data-route`), and a video grid that fetches `GET /videos`.
- `channel.html` + `channel.css` + `channel.js` — Channel page, served by `GET /channel/{id}` (static HTML); `channel.js` reads the channel id from the URL path and fetches the same path with `Accept: application/json` to populate it. Compact horizontal banner (avatar / name / sub-info / 구독 button) plus tabs: 동영상 (grid), 재생목록 (lazy-loads `GET /channel/{id}/playlists` on first activation), 게시판 ("준비 중" notice), 소개 (description + subscriber/`total_views`/created-at stats), 채널 관리 (owner-only: channel-info edit form → `PATCH /channel/{id}`, upload modal, per-video 수정 modal → `PATCH /video/{id}`).
- `player.html` + `player.css` + `player.js` — Video player, served by `GET /video/{id}` (same single-endpoint pattern as channel — there is no separate `/player` route); `player.js` reads the video id from the URL path and fetches the same path with `Accept: application/json`. Supports per-quality switching, a like button, a 저장 button (playlist save modal: `GET /playlists?video=` checkbox list + inline create), presigned-URL refresh on source-load failure (403 expiry), and a status overlay for non-ready videos (processing → polls every ~10s and reloads when ready; failed → failure notice). Consumes `vw_settings` playback prefs: `quality` ("1080p" form → starts at the highest available ≤ preference; "자동" keeps default behavior) and `speed` ("1.25×" form → `playbackRate`, re-applied on every `loadedmetadata` since `load()` resets it).
- `playlist.html` + `playlist.css` + `playlist.js` — Playlist detail page, served by the HTML branch of `GET /playlist/{id}` (reuses `index.css` for the card grid). Owners get per-card 제거 buttons and a 재생목록 삭제 button (redirects to `/library`).
- `library.html` + `library.css` + `library.js` — Library page (served at `/library`): watch history rows (`GET /history`, thumbnail + resume-progress bar) and my playlists (`GET /playlists`, inline create/delete). Logged-out (401 after one `/refresh` retry) shows a login prompt card.
- `setting.html` + `setting.css` + `setting.js` — Settings page. Playback prefs persist to `localStorage` key `vw_settings` (consumed by `player.js`); profile card loads from `GET /me` (401 → one `/refresh` retry, else a logged-out card); account actions hit the real `account.py` endpoints via form-mode modals (`MODALS[key].form`); logout calls `POST /logout`. Notification/connected-account/subtitle/terms rows are intentional stubs (their backing systems don't exist yet).
- `login.html` + `login.css` + `login.js` + `auth.css` + `auth.js` — Login/signup page (served at `/login-page`).

**Frontend conventions**: All dynamic HTML uses `esc()` to prevent XSS — do not use raw `${...}` interpolation inside `innerHTML`. Event handling uses data attributes + JS event listeners (no inline `onclick`/`onchange`) to allow a future CSP.

### Recommendation (YouTube-style two-stage: retrieval + ranking)

A two-stage recommender (2019 Two-Tower retrieval + 2016 ranking DNN) personalizes the home feed, re-ranked by per-user category weights. The paper-faithful core uses **learned ID embeddings** (video_id/channel_id/category as `nn.Embedding`, not one-hot) and a **past-watch sequence** in the query tower. (The query tower retains a seed-item slot from the 2019 diagram, but the web app currently only serves the zero-seed home feed — there is no player "related videos" endpoint.)

- **`recommender/` (shared core, torch-based)** — `config.py` is the single source for `DEFAULT_CATEGORIES` (= the canonical 15-dim weight-vector order; `data/category.py` imports it) plus embedding/feature dims (`VIDEO_EMB_DIM`/`CHANNEL_EMB_DIM`=128, `CATEGORY_EMB_DIM`=32, `EMBEDDING_DIM`=128, `MAX_WATCH_HISTORY`, derived `*_TOWER_INPUT_DIM`). `models.py` (`TwoTower` with shared video/channel/category embeddings + `embed_items`/`embed_query`; `RankingDNN` with its own embeddings; towers are `input→512→256→128`), `features.py` (pure-python `item_numeric`/`seed_numeric`/`user_base_feature_vector`/`pad_history`; torch imported lazily in `to_tensor`), `freq.py` (`StreamingFrequencyEstimator` for logQ correction), `serving.py` (`get_recommender()` lazy singleton — reconstructs models from `meta.json` vocab sizes and `load_state_dict`; on missing artifacts/torch or a `category_order`/`embedding_dim` mismatch returns `_NullRecommender`). The web app stays functional without torch (feed falls back to recency).
- **Query tower (2019 diagram)** — `embed_query` input = seed video features (video/channel/category embedding ⊕ `seed_numeric`[log views, log likes], gated by `has_seed`) ⊕ mean-pooled past-watch video embeddings ⊕ `user_base`(16) ⊕ normalized weights(15). The **home feed** uses `seed=None` (zero-seed); the seed slot is still trained (the model can score with a seed) but is not exposed by any web endpoint. Vocab (video_id/channel_id→index, 0=pad/unknown) is built deterministically by `data_extraction.build_vocabs` and shared by training + serving (`video_vocab.json`/`channel_vocab.json`).
- **Ranking DNN** — 2016 **weighted logistic regression**: positives (watches) weighted by watch time, sampled non-watch negatives weight 1; serving score = `exp(logit)` (expected watch time). Input = candidate item (embeddings ⊕ `item_numeric`) ⊕ past-watch mean ⊕ user_base ⊕ weights.
- **Category weights** — stored as a 15-int (0–10) JSON vector on `RecommendProfile` (the old `CategoryWeight` join table was removed). `services/recommend.py` validates/serves weights and provides `softmax_category_multipliers(weights, T)` (T=`RECOMMEND_TEMPERATURE` env, default 3.0). Final score = `ranking_score × softmax(weights/T)[video category index]`.
- **Feed** — `web/video.py` awaits Mongo watch-history only when a model is loaded and the personalized order is not already cached, then calls `services/video.py:get_videos_feed` in a threadpool. `_get_personalized_feed` **caches the scored `(video_id, weight)` list per user** (`_personalized_cache`, keyed by `user_id`): the expensive `_compute_personalized_ranking` (candidate pool → `recommender.rank(seed=None, …)` → category multiplier re-rank via `_rerank_scored` → cold-start leftover at a small baseline weight) runs only on a cache miss; pagination/scroll just re-orders the cached list and slices it (`_serve_ranked_page` re-fetches the page's rows via `get_videos_by_ids`, so presigned URLs are always fresh and deleted ids are skipped). **Refresh shuffle**: the `/videos?seed=…` query param drives per-refresh score-proportional sampling (`_weighted_sample_order`, Efraimidis–Spirakis weighted sampling-without-replacement) — same seed ⇒ same order (consistent infinite-scroll pagination), new seed ⇒ new order, and no model recompute (only the cheap reshuffle). The frontend (`index.js`) generates one `FEED_SEED` per page load and sends it on every page request; a browser refresh makes a new seed. No seed ⇒ pure score-descending order. **Cache warming = recommendation inputs changing**: instead of invalidating, `refresh_personalized_feed(user_id)` **recomputes the ranking and re-fills the cache** when inputs change — on video click (`record_watch_history`, as a background task) and on category-weight change (`web/recommend.update_my_category_weights`, awaited synchronously so the settings PUT returns only once the feed is re-warmed; the frontend shows a "재조정 중" message meanwhile). The expensive recompute happens off the `/videos` path (only a truly cold cache — never watched / first visit — still computes inline on `/videos`), so the first home-feed page is served straight from cache. The warm helper opens its own DB session via `_open_session()` (monkeypatched in tests) since it runs outside the request. An 18h TTL is the safety net for inactive users / new uploads. The global recency feed (`_get_recency_feed`) stays shared/cached for logged-out or no-model requests and ignores `seed`. Candidates carry `channel_id`/`like_count` (via `data/video.py:get_like_counts`). API: `GET`/`PUT /me/category-weights` (`web/recommend.py`); UI: "추천" sliders in `setting.html`/`setting.js`.
- **watch_history** — `WatchHistoryDocument`/`data/watch_history.py` store `channel_id`/`category_id`/`duration_sec` (Optional for legacy docs; backfilled on next watch via `$set`); recorded on video open with meta already present in the playback data (no extra query).
- **`ml/` (standalone PyTorch training)** — `data_extraction.py` (videos+channel+like_count, `build_vocabs`, watch sequences), `train_two_tower.py` (next-item pairs with seed dropout + like pairs, in-batch negatives + logQ), `train_ranking.py` (weighted LR with negatives), `export.py` import the shared `recommender/` core. Run from repo root; exports `meta.json` (incl. vocab sizes) + `two_tower.pt`/`ranking_model.pt` + item embeddings + vocab json to `RECOMMENDER_ARTIFACT_DIR` (default `ml/artifacts/`, gitignored). `torch` is in `requirements.txt` for serving. See `ml/README.md`.

## Notes

- The `.video_web/` directory is the Python virtual environment (not application code).
- Video/media files (mp4, avi, mov, mkv, webm) are gitignored.
- Environment variables go in `.env` (gitignored); see the required list under Development Commands.
- Tests use an in-memory SQLite DB and monkeypatch MinIO/MongoDB, so they run without any external services (`tests/conftest.py`).
