from pathlib import Path

# 프론트엔드 정적 파일 디렉터리. 페이지/채널 라우트가 HTML을 서빙할 때 공용으로 쓴다.
FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "frontend"
