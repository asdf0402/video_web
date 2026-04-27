// 더미 데이터
const DURATIONS = ['4:21','7:05','12:38','2:54','18:02','9:17','6:44','3:58'];
const AGOS = ['2일 전','1주 전','3주 전','1개월 전','2개월 전'];
const BG_COLORS = ['#e8e8e8','#e4ecf0','#ece8e4','#e4ece8','#ece4ec','#eceae4'];

const POSTS = [
    { id:0, title:'새 영상 업로드 안내드립니다', time:'1시간 전', likes:42, comments:8 },
    { id:1, title:'이번 주 브이로그 촬영 준비 중입니다', time:'3일 전', likes:128, comments:23 },
    { id:2, title:'구독자 1만명 감사 이벤트 안내', time:'1주 전', likes:304, comments:67 },
    { id:3, title:'다음 시리즈 주제 투표해주세요!', time:'2주 전', likes:89, comments:41 },
    { id:4, title:'촬영 장비 바꿨습니다 — 후기 올릴게요', time:'3주 전', likes:56, comments:12 },
    { id:5, title:'잠시 휴재 공지', time:'1개월 전', likes:203, comments:88 },
];

const PLAYLISTS = [
    { id:0, title:'입문 시리즈', count:8, update:'2주 전' },
    { id:1, title:'심화 강의 모음', count:12, update:'1개월 전' },
    { id:2, title:'브이로그 컬렉션', count:5, update:'3주 전' },
    { id:3, title:'추천 영상 모음', count:20, update:'5일 전' },
    { id:4, title:'리뷰 시리즈', count:9, update:'2개월 전' },
    { id:5, title:'Q&A 모음', count:6, update:'1주 전' },
];

function videoCard(v) {
    return `
    <div class="video-card" onclick="location.href='player.html'">
        <div class="thumb-box" style="background:${BG_COLORS[v.id % BG_COLORS.length]}">
            <div class="thumb-duration">${DURATIONS[v.id % DURATIONS.length]}</div>
        </div>
        <div class="card-info">
            <div class="card-title">${v.title}</div>
            <div class="card-meta">조회수 ${(v.id * 1234 + 500).toLocaleString()}회 · ${AGOS[v.id % AGOS.length]}</div>
        </div>
    </div>`;
}

function genVideos(count, offset) {
    return Array.from({length: count}, (_, i) => ({
        id: i + offset,
        title: `영상 제목 ${i + offset + 1} — 설명이 들어가는 자리입니다`
    }));
}

// 탭 전환
document.querySelectorAll('.tab-btn').forEach(btn => {
    btn.addEventListener('click', () => {
        document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
        document.querySelectorAll('.tab-panel').forEach(p => p.classList.remove('active'));
        btn.classList.add('active');
        document.getElementById('tab-' + btn.dataset.tab).classList.add('active');
    });
});

// 구독 토글
function toggleSub() {
    const btn = document.getElementById('subBtn');
    btn.classList.toggle('subscribed');
    btn.textContent = btn.classList.contains('subscribed') ? '구독 중' : '구독';
}

// 동영상 그리드 / 가로 스크롤 채우기
document.getElementById('grid-latest').innerHTML = genVideos(12, 0).map(videoCard).join('');
document.getElementById('grid-popular').innerHTML = genVideos(12, 12).map(videoCard).join('');
document.getElementById('latest-grid-full').innerHTML = genVideos(24, 0).map(videoCard).join('');
document.getElementById('popular-grid-full').innerHTML = genVideos(24, 12).map(videoCard).join('');

// 섹션 펼치기 / 접기
function toggleExpand(hscrollId, gridId, btn) {
    const hscroll = document.getElementById(hscrollId);
    const grid = document.getElementById(gridId);
    const tab = document.getElementById('tab-videos');
    const isExpanded = grid.style.display !== 'none';
    if (isExpanded) {
        grid.style.display = 'none';
        hscroll.style.display = 'flex';
        btn.classList.remove('expanded');
        tab.classList.remove('expanded');
        document.body.style.overflow = 'hidden';
        document.documentElement.style.overflow = 'hidden';
        document.body.classList.remove('expanded-view');
    } else {
        hscroll.style.display = 'none';
        grid.style.display = 'grid';
        btn.classList.add('expanded');
        tab.classList.add('expanded');
        document.body.style.overflow = '';
        document.documentElement.style.overflow = '';
        document.body.classList.add('expanded-view');
    }
}

// 게시판
document.getElementById('board-list').innerHTML = POSTS.map(p => `
    <div class="board-item">
        <div class="board-avatar"></div>
        <div class="board-body">
            <div class="board-title">${p.title}</div>
            <div class="board-meta">
                <span>${p.time}</span>
                <span>댓글 ${p.comments}</span>
            </div>
        </div>
        <div class="board-likes">♡ ${p.likes}</div>
    </div>
`).join('');

// 채널 관리 영상 목록
document.getElementById('manage-video-list').innerHTML = genVideos(6, 0).map(v => `
    <div class="manage-video-row">
        <div class="manage-thumb" style="background:${BG_COLORS[v.id % BG_COLORS.length]}"></div>
        <div class="manage-video-info">
            <div class="manage-video-title">${v.title}</div>
            <div class="manage-video-meta">${AGOS[v.id % AGOS.length]} 업로드</div>
        </div>
        <div class="manage-video-stats">
            <span>${(v.id * 1234 + 500).toLocaleString()}<small>조회수</small></span>
            <span>${(v.id * 23 + 10).toLocaleString()}<small>좋아요</small></span>
        </div>
        <button class="manage-btn">수정</button>
    </div>
`).join('');

// 재생목록
document.getElementById('playlist-grid').innerHTML = PLAYLISTS.map(p => `
    <div class="playlist-card">
        <div class="playlist-thumb" style="background:${BG_COLORS[p.id % BG_COLORS.length]}">
            <div class="playlist-count-badge">${p.count}<small>개</small></div>
        </div>
        <div class="playlist-info">
            <div class="playlist-name">${p.title}</div>
            <div class="playlist-meta">최근 업데이트 ${p.update}</div>
        </div>
    </div>
`).join('');
