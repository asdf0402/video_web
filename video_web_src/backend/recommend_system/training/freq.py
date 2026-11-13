"""스트리밍 빈도 추정기 — 2019 논문(Sampling-Bias-Corrected) Algorithm 1.

in-batch negatives는 인기 아이템이 더 자주 뽑혀 샘플링 편향이 생긴다. 이를 보정하려면
아이템 j의 샘플링 확률 p_j(≈ 평균 등장 간격의 역수)가 필요하다. 이 추정기는 고정 어휘
없이(해싱) 스트리밍으로 각 아이템의 "연속 등장 간격(step 차)"의 이동평균 B를 추정하고,
p = 1/B 를 돌려준다. 학습 손실에서 logits 에 -log(p_j) 를 더해(logQ 보정) 편향을 상쇄한다.

torch에 의존하지 않는 순수 파이썬/배열 구현(학습 스크립트에서만 사용).
"""


class StreamingFrequencyEstimator:
    def __init__(self, num_buckets: int = 1_000_000, alpha: float = 0.01):
        # A[h]: 아이템 해시 h가 마지막으로 등장한 글로벌 step. B[h]: 평균 등장 간격(EMA).
        self.num_buckets = num_buckets
        self.alpha = alpha
        self.A = [0] * num_buckets
        self.B = [0.0] * num_buckets

    def _hash(self, item_id) -> int:
        return hash(item_id) % self.num_buckets

    def update(self, item_id, step: int) -> None:
        """글로벌 step에서 item_id가 등장했을 때 간격 추정을 갱신한다."""
        h = self._hash(item_id)
        if self.A[h] == 0:
            # 첫 등장: 간격 정보가 없으므로 step 자체를 초기 간격으로 둔다.
            self.B[h] = float(step) if step > 0 else 1.0
        else:
            delta = step - self.A[h]
            self.B[h] = (1 - self.alpha) * self.B[h] + self.alpha * delta
        self.A[h] = step

    def prob(self, item_id) -> float:
        """샘플링 확률 추정치 p = 1/B. 미관측 아이템은 작은 확률로 둔다."""
        h = self._hash(item_id)
        b = self.B[h]
        if b <= 0:
            return 1.0 / self.num_buckets
        return min(1.0, 1.0 / b)
