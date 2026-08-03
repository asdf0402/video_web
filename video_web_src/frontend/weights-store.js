/* weights-store.js — 홈(index)과 설정(setting)이 공유하는 추천 가중치 프로파일 스토어.
 *
 * 서버(RecommendProfile)는 유저당 활성 가중치 벡터 "하나"만 저장한다. 여러 개의 이름 붙은
 * 프로파일은 아직 프런트 전용 개념이라 localStorage(=저장 전 초안)에 두고, 「저장」에서
 * 활성 프로파일의 벡터만 기존 PUT /me/category-weights 로 커밋한다.
 *
 * 두 화면이 같은 소스를 읽어야 값이 갈라지지 않으므로, 상태 변경은 반드시 이 모듈을 통한다.
 * 다른 탭에서의 변경은 storage 이벤트로 따라간다.
 */
const WeightStore = (() => {
    const KEY = 'vw_weight_profiles';
    const ENDPOINT = '/me/category-weights';

    // { profiles: [{ id, name, weights: number[] }], activeId }
    let state = null;
    // { names: string[] }  — 정규 순서(category_index)의 카테고리 이름
    let meta = { names: [] };
    let serverWeights = null;   // 마지막으로 서버에서 본 커밋 값
    const listeners = new Set();

    const clamp = v => Math.max(0, Math.min(10, Math.round(Number(v) || 0)));
    const newId = () => (window.crypto?.randomUUID?.() ?? `p${Date.now()}${Math.random()}`).slice(0, 12);

    function emit() {
        listeners.forEach(fn => { try { fn(); } catch { /* 구독자 하나가 죽어도 나머지는 계속 */ } });
    }

    function read() {
        try {
            const raw = localStorage.getItem(KEY);
            if (!raw) return null;
            const parsed = JSON.parse(raw);
            if (!Array.isArray(parsed?.profiles) || !parsed.profiles.length) return null;
            // 손상된 값이 들어와도 UI가 죽지 않도록 형태를 강제한다.
            const profiles = parsed.profiles.map(p => ({
                id: String(p?.id ?? newId()),
                name: String(p?.name ?? '기본').slice(0, 20),
                weights: normalize(p?.weights),
            }));
            const activeId = profiles.some(p => p.id === parsed.activeId) ? parsed.activeId : profiles[0].id;
            return { profiles, activeId };
        } catch {
            return null;
        }
    }

    function write() {
        try {
            localStorage.setItem(KEY, JSON.stringify(state));
        } catch {
            /* 사파리 프라이빗 모드 등 — 저장만 실패하고 화면 동작은 유지한다 */
        }
    }

    /** 길이를 카테고리 수에 맞추고 각 값을 0~10 정수로 강제한다. */
    function normalize(weights) {
        const n = meta.names.length || (Array.isArray(weights) ? weights.length : 0);
        const src = Array.isArray(weights) ? weights : [];
        return Array.from({ length: n }, (_, i) => clamp(src[i] ?? 5));
    }

    function mutate(fn) {
        fn();
        write();
        emit();
    }

    /** 서버에서 카테고리 순서/이름과 현재 커밋된 가중치를 받아온 뒤 로컬 초안과 맞춘다. */
    async function init() {
        if (state) return state;
        try {
            const res = await fetch(ENDPOINT, { headers: { Accept: 'application/json' } });
            if (!res.ok) throw new Error('load failed');
            const data = await res.json();
            const ordered = [...data.categories].sort((a, b) => a.category_index - b.category_index);
            meta = { names: ordered.map(c => c.category_name) };
            serverWeights = ordered.map(c => clamp(c.weight));
        } catch {
            meta = { names: [] };
            serverWeights = null;
        }
        state = read();
        if (!state) {
            // 초안이 없으면 서버 값으로 "기본" 프로파일 하나를 만든다.
            state = {
                profiles: [{ id: newId(), name: '기본', weights: normalize(serverWeights) }],
                activeId: null,
            };
            state.activeId = state.profiles[0].id;
            write();
        } else {
            state.profiles.forEach(p => { p.weights = normalize(p.weights); });
        }
        return state;
    }

    // 다른 탭/다른 화면에서 바뀐 값을 따라간다 (홈 ↔ 설정이 동시에 열려 있는 경우).
    window.addEventListener('storage', e => {
        if (e.key !== KEY) return;
        const next = read();
        if (next) { state = next; emit(); }
    });

    return {
        init,
        subscribe(fn) { listeners.add(fn); return () => listeners.delete(fn); },
        categoryNames: () => meta.names.slice(),
        /** 서버에 커밋된 값과 활성 프로파일이 다른지 (= 저장 안 된 변경) */
        isDirty() {
            const a = getActive();
            if (!a || !serverWeights) return false;
            return a.weights.some((w, i) => w !== serverWeights[i]);
        },
        profiles: () => (state ? state.profiles.map(p => ({ ...p, weights: p.weights.slice() })) : []),
        activeId: () => state?.activeId ?? null,
        active: () => { const a = getActive(); return a ? { ...a, weights: a.weights.slice() } : null; },

        setActive(id) {
            if (!state || !state.profiles.some(p => p.id === id)) return;
            mutate(() => { state.activeId = id; });
        },
        rename(name) {
            mutate(() => { getActive().name = String(name).slice(0, 20); });
        },
        setWeight(index, value) {
            mutate(() => { getActive().weights[index] = clamp(value); });
        },
        setAllWeights(value) {
            mutate(() => { getActive().weights = getActive().weights.map(() => clamp(value)); });
        },
        /** 현재 프로파일을 복제해 새 프로파일을 만들고 활성으로 바꾼다. */
        duplicateActive() {
            let id;
            mutate(() => {
                const src = getActive();
                id = newId();
                state.profiles.push({ id, name: nextName(src.name), weights: src.weights.slice() });
                state.activeId = id;
            });
            return id;
        },
        /** 프로파일이 2개 이상일 때만 삭제된다. */
        removeActive() {
            if (!state || state.profiles.length < 2) return false;
            mutate(() => {
                const i = state.profiles.findIndex(p => p.id === state.activeId);
                state.profiles.splice(i, 1);
                state.activeId = state.profiles[Math.min(i, state.profiles.length - 1)].id;
            });
            return true;
        },

        /** 활성 프로파일의 벡터를 서버에 커밋한다. → 'ok' | 'unauthorized' | 'error' */
        async save() {
            const a = getActive();
            if (!a) return 'error';
            try {
                const res = await fetch(ENDPOINT, {
                    method: 'PUT',
                    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
                    body: JSON.stringify({ weights: a.weights }),
                });
                if (res.status === 401) return 'unauthorized';
                if (!res.ok) return 'error';
                serverWeights = a.weights.slice();
                emit();
                return 'ok';
            } catch {
                return 'error';
            }
        },
    };

    function getActive() {
        return state?.profiles.find(p => p.id === state.activeId) ?? null;
    }

    /** "기본" → "기본 2", "기본 2" → "기본 3" */
    function nextName(base) {
        const m = /^(.*?)\s*(\d+)$/.exec(base);
        const stem = (m ? m[1] : base).trim() || '기본';
        let n = m ? Number(m[2]) + 1 : 2;
        const taken = new Set(state.profiles.map(p => p.name));
        while (taken.has(`${stem} ${n}`)) n++;
        return `${stem} ${n}`.slice(0, 20);
    }
})();
