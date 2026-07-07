// ── 공용 인증 fetch 헬퍼 ─────────────────────────────────
// 모든 페이지 스크립트보다 먼저 로드된다(각 HTML의 <script> 순서 참고).
// 401이면 /refresh 후 한 번 재시도한다 — 예전엔 파일별로 복사돼 있던 관례를 통합.
//
// refresh 토큰은 서버에서 회전(rotate)되는 1회용이라, 동시 401 두 개가 각자
// /refresh를 부르면 늦은 쪽이 이미 소비된 토큰으로 401을 받아 정상 세션인데도
// 로그아웃처럼 보였다. 진행 중인 refresh Promise를 공유(single-flight)해
// 페이지 전체에서 /refresh가 한 번만 나가게 한다.
(function () {
    let refreshPromise = null;

    function refreshOnce() {
        if (!refreshPromise) {
            refreshPromise = fetch('/refresh', { method: 'POST' })
                .finally(() => { refreshPromise = null; });
        }
        return refreshPromise;
    }

    /**
     * @param {RequestInfo} url
     * @param {RequestInit} [opts]
     * @param {{redirectOn401?: boolean}} [cfg] redirectOn401: 재시도 후에도 401이면
     *        로그인 페이지로 보낸다(사용자 액션 버튼용 — 조용한 실패 방지).
     */
    window.authRetryFetch = async function (url, opts, { redirectOn401 = false } = {}) {
        let res = await fetch(url, opts);
        if (res.status === 401) {
            const r = await refreshOnce();
            if (r.ok) res = await fetch(url, opts);
        }
        if (redirectOn401 && res.status === 401) location.href = '/login-page';
        return res;
    };
})();
