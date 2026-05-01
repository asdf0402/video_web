# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

A video web application (Korean-language UI) built with a FastAPI backend and plain HTML frontend. The project is in early stages — the backend has a minimal FastAPI app and the frontend has skeleton HTML pages.

## Tech Stack

- **Backend**: Python 3.13, FastAPI
- **Frontend**: Plain HTML (no framework/bundler)
- **Virtual environment**: `.video_web/` (Python venv in project root)

## Development Commands

```bash
# Activate virtual environment
source .video_web/bin/activate

# Run the backend server
uvicorn video_web_src.backend.main:app --reload

# Install dependencies (after activating venv)
pip install -r requirements.txt  # if/when a requirements file is added
```

## Architecture

- `video_web_src/backend/main.py` — FastAPI application entry point (`app = FastAPI()`)
- `video_web_src/frontend/` — Static HTML pages served directly by the browser:
  - `index.html` + `index.css` + `index.js` — Main page. Two modes driven by URL params:
    - **Home mode** (no params) — fixed top search bar, fixed bottom nav (카테고리, 핫한 동영상, 홈, 구독, 라이브러리), 4-column video grid in `<main>`
    - **Channel mode** (`?channel=N`) — Variant A 컴팩트 수평 banner appears under the search bar (avatar / name / sub-info / 구독 button / tabs), and the grid below shows that channel's videos in latest-first order. Tabs (동영상/재생목록/게시판/소개/채널 관리) switch which container is visible. "채널 관리" tab is hidden unless `?owner=1` is also present (placeholder until real auth). All dynamic HTML uses `esc()` to prevent XSS — do not use raw `${...}` interpolation inside `innerHTML`.
  - `player.html` — Video player page (stub)
  - `upload.html` — Video upload page (stub)
  - `setting.html` — Settings page (stub)

The frontend JS fetches from the FastAPI backend. There is no bundler or build step — edit HTML/CSS/JS directly.

## Notes

- The `.video_web/` directory is the Python virtual environment (not application code)
- Video/media files (mp4, avi, mov, mkv, webm) are gitignored
- Environment variables go in `.env` (gitignored)
