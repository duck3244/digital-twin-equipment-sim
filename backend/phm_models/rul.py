"""잔존수명(RUL) 추정 — Wiener-process 열화 모델 (온라인).

건강지표 HI(t)를 X(t)=x0+μt+σB(t) 드리프트-확산 과정으로 보고, 고장 임계값 D 까지의
최초도달시간(first-passage-time)으로 RUL을 추정한다. 국소 드리프트 μ를 최근 윈도우에서
재추정해 비선형 열화에도 적응(국소 선형 근사). RUL 분포는 역가우시안(IG).

  RUL_mean = (D - x_c)/μ,   Var(RUL) = (D - x_c)·σ²/μ³   (IG)
"""
from __future__ import annotations

import math
from collections import deque


class WienerRUL:
    def __init__(self, threshold: float, *, window: int = 12, ewma: float = 0.35,
                 z: float = 1.645, dt: float = 1.0, rul_cap: float = 999.0):
        self.D = threshold
        self.window = window
        self.alpha = ewma
        self.z = z              # 90% 구간
        self.dt = dt
        self.rul_cap = rul_cap
        self._hi = None         # EWMA 평활 HI
        self._hist: deque[float] = deque(maxlen=window + 1)
        self.step = 0

    def reset(self) -> None:
        self._hi = None
        self._hist.clear()
        self.step = 0

    def update(self, hi_raw: float) -> dict:
        # EWMA 평활
        self._hi = hi_raw if self._hi is None else self.alpha * hi_raw + (1 - self.alpha) * self._hi
        hi = self._hi
        self._hist.append(hi)
        self.step += 1

        failed = hi >= self.D
        # 국소 드리프트/확산 (증분 통계)
        incs = [self._hist[i + 1] - self._hist[i] for i in range(len(self._hist) - 1)]
        rul = self.rul_cap
        rul_lo = rul_hi = self.rul_cap
        drift = 0.0
        if incs:
            drift = sum(incs) / (len(incs) * self.dt)
            remain = self.D - hi
            if failed:
                rul = rul_lo = rul_hi = 0.0
            elif drift > 1e-6:
                rul = min(self.rul_cap, remain / drift)
                # IG 분산 → 정규근사 신뢰구간
                mean_inc = sum(incs) / len(incs)
                var_inc = sum((d - mean_inc) ** 2 for d in incs) / max(1, len(incs) - 1)
                sigma2 = var_inc / self.dt
                var_rul = remain * sigma2 / (drift ** 3) if drift > 0 else 0.0
                sd = math.sqrt(max(0.0, var_rul))
                rul_lo = max(0.0, rul - self.z * sd)
                rul_hi = min(self.rul_cap, rul + self.z * sd)
        health = max(0.0, min(1.0, 1.0 - hi / self.D))  # 0~1 잔존건강 (표시용)
        return {
            "hi": round(hi, 5),
            "hi_threshold": self.D,
            "health": round(health, 3),
            "drift": round(drift, 6),
            "rul": round(rul, 1),
            "rul_lower": round(rul_lo, 1),
            "rul_upper": round(rul_hi, 1),
            "failed": bool(failed),
            "fail_step": round(self.step + rul, 1),  # 예측 고장 스텝
        }
