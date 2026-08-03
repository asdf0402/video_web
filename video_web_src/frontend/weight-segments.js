/* weight-segments.js — 0~10 가중치 세그먼트 컨트롤. 홈 팝오버와 설정 화면이 함께 쓴다.
 *
 * input[type=range]를 쓰지 않는다(브라우저마다 렌더가 다름). 대신 10개의 칸을 그리고
 * 컨테이너가 slider 역할을 맡는다 — 클릭만 되면 키보드 사용자가 값을 못 바꾸고,
 * 클릭으로는 1~10만 나와 0에 닿을 방법이 없기 때문에 방향키 조작이 필수다.
 *
 * 위젯은 DOM만 담당하고 상태는 모른다(값 변경은 onChange 콜백으로만 알린다).
 * 상태는 weights-store.js가 단독으로 들고 있다.
 */
const WeightSegments = (() => {
    const CELLS = 10;
    const MIN = 0;
    const MAX = 10;

    const clamp = v => Math.max(MIN, Math.min(MAX, v));

    /** 이미 만들어진 세그먼트의 칸 채움과 aria 값을 갱신한다(노드를 새로 만들지 않음). */
    function paint(seg, value) {
        const v = clamp(value);
        seg.setAttribute('aria-valuenow', String(v));
        [...seg.children].forEach((cell, k) => {
            cell.classList.toggle('filled', k < v);
        });
    }

    /**
     * @param {number} index      가중치 벡터에서의 위치(콜백으로 그대로 되돌려준다)
     * @param {number} value      현재 값 0~10
     * @param {string} label      스크린리더용 이름(카테고리명)
     * @param {(index:number, next:number)=>void} onChange
     */
    function build({ index, value, label, onChange }) {
        const seg = document.createElement('div');
        seg.className = 'wseg';
        seg.dataset.index = String(index);
        seg.setAttribute('role', 'slider');
        seg.setAttribute('tabindex', '0');
        seg.setAttribute('aria-label', `${label} 가중치`);
        seg.setAttribute('aria-valuemin', String(MIN));
        seg.setAttribute('aria-valuemax', String(MAX));

        for (let k = 0; k < CELLS; k++) {
            seg.appendChild(document.createElement('span')).className = 'wseg-cell';
        }
        paint(seg, value);

        // k번째 칸 클릭 → 값 k+1
        seg.addEventListener('click', (e) => {
            const k = [...seg.children].indexOf(e.target.closest('.wseg-cell'));
            if (k < 0) return;
            onChange(index, k + 1);
        });

        seg.addEventListener('keydown', (e) => {
            const current = Number(seg.getAttribute('aria-valuenow'));
            let next = null;
            if (e.key === 'ArrowLeft' || e.key === 'ArrowDown') next = current - 1;
            else if (e.key === 'ArrowRight' || e.key === 'ArrowUp') next = current + 1;
            else if (e.key === 'Home') next = MIN;
            else if (e.key === 'End') next = MAX;
            if (next === null) return;
            e.preventDefault();
            onChange(index, clamp(next));
        });

        return seg;
    }

    return { build, paint };
})();
