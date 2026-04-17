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
- `video_web_src/frontend/` — Static HTML pages:
  - `index.html` — Main page with navigation (hot algorithm, hot videos, home, subscriptions, library)
  - `player.html` — Video player page (empty)
  - `upload.html` — Video upload page (empty)
  - `setting.html` — Settings page

## Notes

- The `.video_web/` directory is the Python virtual environment (not application code)
- Video/media files (mp4, avi, mov, mkv, webm) are gitignored
- Environment variables go in `.env` (gitignored)
