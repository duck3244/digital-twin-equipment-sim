"""진동 신호 특징 추출 — 시간영역 통계 + 엔벨로프(포락선) 스펙트럼.

기존 PHM 진단모델(sklearn/PyTorch)의 입력 특징으로 그대로 사용 가능.
"""
from __future__ import annotations

import numpy as np
from scipy.signal import hilbert
from scipy.stats import kurtosis, skew


def time_features(x: np.ndarray) -> dict[str, float]:
    """시간영역 통계 특징 (베어링 진단 표준 지표)."""
    x = np.asarray(x, dtype=np.float64)
    rms = float(np.sqrt(np.mean(x**2)))
    peak = float(np.max(np.abs(x)))
    mean_abs = float(np.mean(np.abs(x))) + 1e-12
    return {
        "rms": rms,
        "peak": peak,
        "std": float(np.std(x)),
        "kurtosis": float(kurtosis(x, fisher=True)),  # 충격성 → 베어링 결함에 민감
        "skewness": float(skew(x)),
        "crest_factor": peak / (rms + 1e-12),
        "shape_factor": rms / mean_abs,
        "impulse_factor": peak / mean_abs,
    }


def envelope_spectrum(x: np.ndarray, fs: int) -> tuple[np.ndarray, np.ndarray]:
    """힐베르트 변환 기반 엔벨로프 스펙트럼 (freqs, amplitude)."""
    x = np.asarray(x, dtype=np.float64)
    env = np.abs(hilbert(x))
    env = env - env.mean()
    n = len(env)
    spec = np.abs(np.fft.rfft(env * np.hanning(n))) * (2.0 / n)
    freqs = np.fft.rfftfreq(n, d=1.0 / fs)
    return freqs, spec


def band_amplitude(freqs: np.ndarray, spec: np.ndarray, f0: float, tol: float) -> float:
    """f0 ±tol 대역의 최대 엔벨로프 진폭."""
    mask = (freqs >= f0 - tol) & (freqs <= f0 + tol)
    return float(spec[mask].max()) if mask.any() else 0.0


def envelope_features(
    x: np.ndarray, fs: int, char_freqs: dict[str, float], tol: float
) -> dict[str, float]:
    """각 특성주파수 대역의 엔벨로프 진폭 + 노이즈 플로어 대비 비율."""
    freqs, spec = envelope_spectrum(x, fs)
    floor = float(np.median(spec)) + 1e-12
    out: dict[str, float] = {}
    for name in ("BPFO", "BPFI", "BSF"):
        amp = band_amplitude(freqs, spec, char_freqs[name], tol)
        out[f"env_{name}"] = amp
        out[f"env_{name}_ratio"] = amp / floor
    return out


def extract(x: np.ndarray, fs: int, char_freqs: dict[str, float], tol: float) -> dict[str, float]:
    """시간영역 + 엔벨로프 특징을 합쳐 반환."""
    feats = time_features(x)
    feats.update(envelope_features(x, fs, char_freqs, tol))
    return feats
