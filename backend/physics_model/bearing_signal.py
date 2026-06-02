"""물리 기반 베어링 진동 신호 합성 (phenomenological model).

OpenModelica/FMU 도입 전, 1단계 MVP용으로 베어링 특성주파수에서의 충격열(impact
train)을 공진 감쇠 사인으로 모델링한다. 2단계에서 OpenModelica 5-DoF 모델로 교체 가능.

특성주파수 (n=볼 수, d=볼 지름, D=피치 지름, phi=접촉각, fr=축 회전수):
  BPFO = n/2 * fr * (1 - (d/D)cos phi)     # 외륜 결함
  BPFI = n/2 * fr * (1 + (d/D)cos phi)     # 내륜 결함
  BSF  = D/(2d) * fr * (1 - ((d/D)cos phi)^2)  # 볼 결함
  FTF  = 1/2 * fr * (1 - (d/D)cos phi)     # 케이지
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

FAULTS = ("normal", "BPFO", "BPFI", "BSF")


@dataclass
class BearingGeometry:
    n_balls: int = 9
    ball_dia: float = 7.94      # mm
    pitch_dia: float = 39.04    # mm
    contact_angle: float = 0.0  # rad

    @classmethod
    def from_config(cls, b: dict) -> "BearingGeometry":
        return cls(
            n_balls=int(b["n_balls"]),
            ball_dia=float(b["ball_dia_mm"]),
            pitch_dia=float(b["pitch_dia_mm"]),
            contact_angle=np.deg2rad(float(b["contact_angle_deg"])),
        )


def characteristic_freqs(geo: BearingGeometry, rpm: float) -> dict[str, float]:
    """축 회전수(rpm)에서의 베어링 특성주파수 [Hz]."""
    fr = rpm / 60.0
    ratio = (geo.ball_dia / geo.pitch_dia) * np.cos(geo.contact_angle)
    return {
        "fr": fr,
        "BPFO": geo.n_balls / 2.0 * fr * (1.0 - ratio),
        "BPFI": geo.n_balls / 2.0 * fr * (1.0 + ratio),
        "BSF": geo.pitch_dia / (2.0 * geo.ball_dia) * fr * (1.0 - ratio**2),
        "FTF": 0.5 * fr * (1.0 - ratio),
    }


def synth_signal(
    fault: str,
    geo: BearingGeometry,
    rpm: float,
    *,
    fs: int = 12000,
    duration: float = 1.0,
    severity: float = 0.8,
    resonance_hz: float = 3000.0,
    damping: float = 0.05,
    snr_db: float = 8.0,
    rng: np.random.Generator | None = None,
) -> np.ndarray:
    """한 윈도우의 진동 가속도 신호를 합성한다.

    구성: 축 회전 고조파(baseline) + (고장 시) 특성주파수 충격열 + 가우시안 잡음.
    BPFI는 내륜 결함 특성상 축 회전에 의한 진폭 변조(AM)를 추가한다.
    """
    if fault not in FAULTS:
        raise ValueError(f"unknown fault {fault!r}, expected one of {FAULTS}")
    rng = rng or np.random.default_rng()

    n = int(round(fs * duration))
    t = np.arange(n) / fs
    fr = rpm / 60.0

    # baseline: 축 회전 고조파
    x = np.zeros(n)
    for h in range(1, 4):
        x += (0.5 / h) * np.sin(2 * np.pi * h * fr * t + rng.uniform(0, 2 * np.pi))

    # 고장 충격열
    if fault != "normal":
        freqs = characteristic_freqs(geo, rpm)
        fc = freqs[fault]
        period = 1.0 / fc
        # 슬립으로 인한 미세 지터(±1%)
        jitter = 0.01
        impact_times = []
        ti = rng.uniform(0, period)
        while ti < duration:
            impact_times.append(ti)
            ti += period * (1.0 + rng.normal(0, jitter))

        decay_rate = damping * 2 * np.pi * resonance_hz
        for it in impact_times:
            idx0 = int(it * fs)
            if idx0 >= n:
                break
            tau = t[idx0:] - it
            amp = severity
            if fault == "BPFI":  # 내륜 결함: 축 회전 AM
                amp *= 1.0 + 0.6 * np.cos(2 * np.pi * fr * it)
            x[idx0:] += amp * np.sin(2 * np.pi * resonance_hz * tau) * np.exp(-decay_rate * tau)

    # SNR 기준 잡음
    sig_pow = float(np.mean(x**2)) + 1e-12
    snr_lin = 10 ** (snr_db / 10.0)
    noise_std = np.sqrt(sig_pow / snr_lin)
    x += rng.normal(0, noise_std, size=n)
    return x.astype(np.float32)
