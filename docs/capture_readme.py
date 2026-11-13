"""Capture the real home UI with isolated mock API responses.

Run from any directory: python docs/capture_readme.py
Requires Playwright and Chromium (PLAYWRIGHT_CHROMIUM may override its path).
No backend, database, external images, or production data are used.
"""

import ast
import base64
import json
import mimetypes
import os
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "video_web_src/frontend"
OUTPUT = ROOT / "docs/images/home.png"
WEIGHTS_OUTPUT = ROOT / "docs/images/category-weights.png"
CONFIG = ROOT / "video_web_src/backend/recommender/config.py"
# Read the canonical list without importing backend dependencies.
tree = ast.parse(CONFIG.read_text())
CATEGORIES = next(
    ast.literal_eval(node.value)
    for node in tree.body
    if isinstance(node, ast.Assign)
    and any(isinstance(t, ast.Name) and t.id == "DEFAULT_CATEGORIES" for t in node.targets)
)
WEIGHTS = [5] * len(CATEGORIES)


def svg_url(body):
    svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 360">' + body + '</svg>'
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def thumbnail(kind, title, subtitle, bg, ink, accent):
    art = {
        "code": f'''<rect x="345" y="71" width="250" height="210" rx="15" fill="{ink}"/>
            <g fill="{accent}"><circle cx="368" cy="94" r="5"/><circle cx="386" cy="94" r="5"/><circle cx="404" cy="94" r="5"/></g>
            <g stroke="{bg}" stroke-width="9" stroke-linecap="round" opacity=".8">
            <path d="M372 135h82m-82 27h140m-116 27h102m-126 27h70m-46 27h140"/></g>''',
        "mountain": f'''<circle cx="515" cy="105" r="44" fill="{accent}"/>
            <path d="M290 310 430 100 580 310Z" fill="{ink}"/>
            <path d="m382 172 48-72 51 72-32-15-19 23-20-22Z" fill="{bg}"/>
            <path d="M400 310 530 174 660 310Z" fill="{accent}"/>
            <path d="M285 310q100-35 200 0t180 0v50H285Z" fill="{ink}" opacity=".3"/>''',
        "music": f'''<circle cx="478" cy="180" r="117" fill="{ink}"/>
            <g fill="none" stroke="{bg}" opacity=".25" stroke-width="2"><circle cx="478" cy="180" r="97"/><circle cx="478" cy="180" r="83"/><circle cx="478" cy="180" r="69"/></g>
            <circle cx="478" cy="180" r="40" fill="{accent}"/><circle cx="478" cy="180" r="8" fill="{bg}"/>
            <path d="M585 70v100l-35 52" fill="none" stroke="{accent}" stroke-width="12" stroke-linecap="round"/>''',
        "food": f'''<circle cx="480" cy="181" r="119" fill="{ink}" opacity=".12"/>
            <circle cx="480" cy="175" r="108" fill="{bg}" stroke="{ink}" stroke-width="5"/>
            <path d="M407 186q73-118 148 0-75 95-148 0Z" fill="{accent}"/>
            <g stroke="{ink}" stroke-width="8" stroke-linecap="round"><path d="m430 172 30 32m8-56 30 48m12-39 20 28"/></g>
            <g fill="{ink}"><ellipse cx="431" cy="152" rx="15" ry="7" transform="rotate(-30 431 152)"/><ellipse cx="514" cy="218" rx="18" ry="8" transform="rotate(20 514 218)"/></g>''',
        "nodes": f'''<g stroke="{ink}" stroke-width="3" opacity=".5">
            <path d="M370 100 480 70 575 130 540 260 410 275 370 100 540 260 480 70 410 275 575 130 370 100"/></g>
            <g fill="{ink}"><circle cx="370" cy="100" r="20"/><circle cx="575" cy="130" r="24"/><circle cx="410" cy="275" r="22"/></g>
            <g fill="{accent}"><circle cx="480" cy="70" r="26"/><circle cx="540" cy="260" r="30"/><circle cx="467" cy="174" r="41"/></g>
            <text x="467" y="186" text-anchor="middle" fill="{ink}" font-size="32" font-weight="700">AI</text>''',
        "game": f'''<path d="M388 132q-35 15-42 95t48 35l40-36h92l40 36q55 44 48-35t-42-95Z" fill="{ink}"/>
            <g stroke="{bg}" stroke-width="12" stroke-linecap="round"><path d="M385 181h50m-25-25v50"/></g>
            <g fill="{accent}"><circle cx="552" cy="167" r="12"/><circle cx="577" cy="192" r="12"/></g>''',
    }[kind]
    return svg_url(f'''<rect width="640" height="360" fill="{bg}"/>
        <circle cx="620" cy="15" r="180" fill="{ink}" opacity=".04"/>
        <g font-family="Noto Sans CJK KR, sans-serif">{art}
        <text x="32" y="48" fill="{ink}" font-size="14" letter-spacing="3">VIDEO WEB / ORIGINAL</text>
        <text x="32" y="150" fill="{ink}" font-size="44" font-weight="900">{escape(title)}</text>
        <text x="34" y="190" fill="{ink}" font-size="18">{escape(subtitle)}</text>
        <path d="M34 236h58" stroke="{ink}" stroke-width="4"/>
        <text x="34" y="302" fill="{ink}" font-size="13" letter-spacing="2">EXPLORE YOUR INTERESTS</text></g>''')


ITEMS = [
    ("code", "BUILD IT.", "작게 만들고, 깊게 이해하기", "#d9f5f2", "#124c4b", "#70d7bc", "FastAPI로 만드는 나만의 영상 플랫폼", "코드노트", 38200),
    ("mountain", "SLOW TRIP", "제주에서 보낸 느린 주말", "#e4eff4", "#265b64", "#e5b263", "제주 동쪽, 조용한 바다를 찾아서", "여행의 온도", 12800),
    ("nodes", "FOR YOU", "추천 알고리즘의 작동 원리", "#e9e6fa", "#393166", "#b9a1f0", "내 취향은 어떻게 벡터가 될까? 추천 시스템 입문", "데이터 산책", 26400),
    ("music", "DEEP FOCUS", "집중이 필요한 모든 순간", "#f1e5d9", "#604532", "#d6a06a", "오후의 작업실 | 집중을 위한 재즈 플레이리스트", "오후의 선율", 153000),
    ("food", "ONE PAN", "간단하지만 근사한 한 끼", "#f9ebcf", "#6c5428", "#e8a145", "팬 하나로 완성하는 주말 브런치", "작은 식탁", 8700),
    ("code", "PYTHON", "매일 조금씩, 더 나은 코드", "#e0eaf7", "#23456b", "#83b5e5", "파이썬 비동기, 그림으로 이해하기", "코드노트", 41900),
    ("game", "NEXT LEVEL", "게임 속에서 발견한 이야기", "#f1dff0", "#61325b", "#d28bbc", "인디 게임 속 아름다운 세계들", "플레이 로그", 19300),
    ("mountain", "OFFLINE", "알림을 끄고, 숲으로", "#e1ecdd", "#34583e", "#a7bc7c", "가볍게 떠나는 숲길 산책 | 주말 아웃도어", "느린 걸음", 6200),
    ("nodes", "TWO TOWER", "검색에서 랭킹까지", "#e0f1f1", "#17545b", "#70c5ca", "Two-Tower 모델을 직접 구현해 봤습니다", "데이터 산책", 14700),
    ("music", "BLUE HOUR", "하루의 끝에 듣는 음악", "#e1e6f5", "#333f6c", "#a6b4e2", "퇴근길에 듣기 좋은 음악 모음", "오후의 선율", 72400),
    ("food", "COFFEE LAB", "나에게 맞는 커피를 찾는 시간", "#eee3d8", "#5b4332", "#b48a60", "집에서 내리는 커피, 추출 비율부터 알아보기", "작은 식탁", 21500),
    ("game", "PLAY TIME", "새로운 취향을 발견하는 법", "#e7e9d8", "#454c2a", "#b6c175", "주말에 즐기기 좋은 협동 게임 5가지", "플레이 로그", 32800),
]


def main():
    videos = []
    now = datetime.now(timezone.utc)
    for i, (kind, heading, sub, bg, ink, accent, title, channel, views) in enumerate(ITEMS):
        avatar = svg_url(f'<rect width="640" height="360" fill="{ink}"/><text x="320" y="235" text-anchor="middle" font-family="sans-serif" font-size="170" fill="{bg}">{escape(channel[0])}</text>')
        videos.append(dict(id=f"demo-{i}", title=title, channel_id=f"channel-{i}",
                           channel_name=channel, channel_avatar=avatar,
                           thumbnail_url=thumbnail(kind, heading, sub, bg, ink, accent),
                           views=views, uploaded_at=(now-timedelta(days=i+1)).isoformat()))
    profiles = {
        "profiles": [
            {"id": "default", "name": "기본", "weights": WEIGHTS},
            {"id": "music", "name": "음악", "weights": [10 if name == "음악" else 3 for name in CATEGORIES]},
            {"id": "game", "name": "게임", "weights": [10 if name == "게임" else 3 for name in CATEGORIES]},
            {"id": "entertainment", "name": "예능", "weights": [10 if name == "엔터테인먼트" else 3 for name in CATEGORIES]},
        ],
        "activeId": "default",
    }
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("PLAYWRIGHT_CHROMIUM", "/usr/bin/chromium"), headless=True, args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 1440, "height": 1000}, device_scale_factor=2)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.add_init_script("localStorage.setItem('vw_weight_profiles', " + json.dumps(json.dumps(profiles, ensure_ascii=False)) + ");")

        def respond(route):
            url = urlparse(route.request.url)
            path = url.path
            if url.hostname != "readme-demo.local":
                route.abort()
                return
            payload = None
            if path == "/me":
                payload = dict(username="demo", name="데모 사용자", email="demo@example.com", channel_id="demo")
            elif path == "/categories":
                payload = {"categories": [{"id": i+1, "name": n} for i, n in enumerate(CATEGORIES)]}
            elif path == "/me/category-weights":
                payload = {"weights": WEIGHTS, "temperature": 3, "categories": [
                    {"category_index": i, "category_name": n, "weight": WEIGHTS[i]}
                    for i, n in enumerate(CATEGORIES)]}
            elif path == "/videos":
                payload = {"videos": videos, "total": len(videos), "page": 1}
            if payload is not None:
                route.fulfill(json=payload)
            elif path == "/":
                route.fulfill(path=str(FRONTEND / "index.html"), content_type="text/html")
            elif path.startswith("/static/") and (FRONTEND / path.removeprefix("/static/")).is_file():
                file = FRONTEND / path.removeprefix("/static/")
                route.fulfill(path=str(file), content_type=mimetypes.guess_type(file)[0] or "text/plain")
            else:
                route.fulfill(status=404, body="Mock preview: unknown route")

        page.route("**/*", respond)
        page.goto("http://readme-demo.local/", wait_until="networkidle")
        page.locator('.profile-chip').first.wait_for()
        assert page.locator('.video-card').count() == 12
        assert page.locator('.profile-chip').all_text_contents() == ["기본", "음악", "게임", "예능"]
        assert page.locator('#profile-panel').is_hidden()
        page.locator('.thumbnail img').evaluate_all("imgs => Promise.all(imgs.map(i => i.decode()))")
        page.evaluate("document.fonts.ready")
        assert not errors, errors
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(OUTPUT))
        page.get_by_role("button", name="기본", exact=True).click()
        assert page.locator('#profile-panel').is_visible()
        assert page.locator('#pp-name').input_value() == "기본"
        assert page.get_by_role("slider").count() == len(CATEGORIES)
        assert not errors, errors
        page.screenshot(path=str(WEIGHTS_OUTPUT))
        browser.close()
    print(f"Saved {OUTPUT}: 12 mock videos, 4 profiles (기본/음악/게임/예능), editor closed; no page errors")
    print(f"Saved {WEIGHTS_OUTPUT}: 기본 profile editor with {len(CATEGORIES)} category weights; no page errors")


if __name__ == "__main__":
    main()
