"""설비 시뮬레이터 — 물리모델 신호 생성 → 진단 → 텔레메트리 페이로드 스트림.

MQTT publisher와 대시보드 standalone 모드가 공통으로 사용한다.
"""
from __future__ import annotations

import time
from typing import Iterator

import numpy as np

from phm_models.diagnoser import build_diagnoser
from phm_models.features import time_features
from physics_model.bearing_signal import BearingGeometry, characteristic_freqs, synth_signal


def _expand_schedule(schedule: list[dict]) -> list[tuple[str, float]]:
    """[{fault, severity, windows}] → [(fault, severity), ...] 평탄화."""
    out: list[tuple[str, float]] = []
    for step in schedule:
        out.extend([(step["fault"], float(step["severity"]))] * int(step["windows"]))
    return out


def build_payload(
    x: np.ndarray,
    fs: int,
    rpm: float,
    fault_true: str,
    char_freqs: dict[str, float],
    diagnoser,
    waveform_points: int,
) -> dict:
    """한 윈도우 → 대시보드/DB용 텔레메트리 dict."""
    feats = time_features(x)
    diag = diagnoser.predict(x)
    step = max(1, len(x) // waveform_points)
    return {
        "ts": time.time(),
        "source": "sim",  # cwru/fmu/degradation 스트림은 호출 후 덮어씀
        "rpm": rpm,
        "fs": fs,
        "fault_true": fault_true,
        "diagnosis": diag["label"],
        "correct": bool(diag["label"] == fault_true),
        "confidence": round(diag["confidence"], 3),
        "scores": {k: round(v, 2) for k, v in diag["scores"].items()},
        "features": {k: round(v, 4) for k, v in feats.items()},
        "char_freqs": {k: round(v, 1) for k, v in char_freqs.items()},
        "waveform": x[::step][:waveform_points].astype(float).round(4).tolist(),
    }


def stream(config: dict, *, loop: bool = True, model: str = "envelope",
           rng: np.random.Generator | None = None) -> Iterator[dict]:
    """설정에 따라 텔레메트리 페이로드를 무한(또는 1회) 생성하는 제너레이터.

    model ∈ {envelope, rf, cnn} — 진단에 사용할 모델. 실시간 모사를 위해 interval_sec 만큼 sleep.
    """
    rng = rng or np.random.default_rng()
    sig = config["signal"]
    sim = config["simulation"]

    geo = BearingGeometry.from_config(config["bearing"])
    cfreqs = characteristic_freqs(geo, sig["rpm"])
    diagnoser = build_diagnoser(config, model, cfreqs)
    plan = _expand_schedule(sim["schedule"])
    duration = sig["window_sec"]
    interval = sim["interval_sec"]

    i = 0
    while True:
        fault, severity = plan[i % len(plan)]
        x = synth_signal(
            fault, geo, sig["rpm"],
            fs=sig["fs"], duration=duration, severity=severity,
            resonance_hz=sig["resonance_hz"], damping=sig["damping"],
            snr_db=sig["snr_db"], rng=rng,
        )
        yield build_payload(x, sig["fs"], sig["rpm"], fault, cfreqs,
                            diagnoser, sig["waveform_points"])
        i += 1
        if not loop and i >= len(plan):
            return
        if interval > 0:
            time.sleep(interval)


if __name__ == "__main__":
    # 간단 점검: 몇 개 윈도우의 진단 결과 출력  (선택: 인자로 모델 종류)
    import sys

    from common.config import load_config

    cfg = load_config()
    model = sys.argv[1] if len(sys.argv) > 1 else "envelope"
    print(f"=== diagnoser: {model} ===")
    for n, p in enumerate(stream(cfg, loop=False, model=model)):
        mark = "✓" if p["correct"] else "✗"
        print(f"[{n:02d}] true={p['fault_true']:6s} → diag={p['diagnosis']:6s} {mark} "
              f"conf={p['confidence']:.2f} rms={p['features']['rms']:.3f} "
              f"kurt={p['features']['kurtosis']:.2f}")
