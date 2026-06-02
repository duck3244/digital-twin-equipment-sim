"""FMU 물리모델 데이터소스 — BearingRotor.fmu(FMI 2.0)를 fmpy로 구동해 진동 스트림 생성.

디지털 트윈의 '물리 시뮬레이션 레이어'를 phenomenological 파이썬 생성기 대신 표준 FMU로
교체한 경로. 초기 과도를 폐기하고 센서 잡음을 더한 뒤 윈도우 단위로 진단·payload화.

사전: physics_model/fmu/BearingRotor.fmu 빌드 (build_fmu.sh)
"""
from __future__ import annotations

import ctypes
import os
import time
from pathlib import Path
from typing import Iterator

# PythonFMU 바이너리가 요구하는 GLIBCXX_3.4.30 해결:
# conda 번들 libstdc++ 대신 시스템 libstdc++를 전역(RTLD_GLOBAL) 프리로드.
_SYS_STDCXX = "/usr/lib/x86_64-linux-gnu/libstdc++.so.6"
if os.path.exists(_SYS_STDCXX):
    try:
        ctypes.CDLL(_SYS_STDCXX, mode=ctypes.RTLD_GLOBAL)
    except OSError:
        pass

import numpy as np  # noqa: E402
from fmpy import simulate_fmu  # noqa: E402

from phm_models.diagnoser import build_diagnoser  # noqa: E402
from physics_model.bearing_signal import (  # noqa: E402
    FAULTS, BearingGeometry, characteristic_freqs,
)
from simulation.simulator import _expand_schedule, build_payload  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
_FAULT_IDX = {name: i for i, name in enumerate(FAULTS)}  # normal=0,BPFO=1,BPFI=2,BSF=3


def simulate_windows(config: dict, fault: str, n_windows: int,
                     severity: float, rng: np.random.Generator) -> list[np.ndarray]:
    """FMU를 (warmup + n_windows*window) 만큼 구동해 윈도우 리스트 반환."""
    sig, fmu = config["signal"], config["fmu"]
    fs, win_sec = sig["fs"], sig["window_sec"]
    warm = float(fmu["warmup_sec"])
    win_len = int(fs * win_sec)
    stop = warm + n_windows * win_sec

    res = simulate_fmu(
        str(ROOT / fmu["path"]), stop_time=stop, output_interval=1.0 / fs,
        start_values={"fault": _FAULT_IDX[fault], "severity": severity,
                      "rpm": sig["rpm"]},
        output=["acceleration"],
    )
    acc = np.asarray(res["acceleration"], dtype=np.float64)[int(warm * fs):]
    acc = acc + rng.normal(0, float(fmu["sensor_noise"]), size=len(acc))  # 센서 잡음
    return [acc[i * win_len:(i + 1) * win_len].astype(np.float32)
            for i in range(n_windows) if (i + 1) * win_len <= len(acc)]


def stream_fmu(config: dict, *, model: str = "envelope", loop: bool = True,
               rng: np.random.Generator | None = None) -> Iterator[dict]:
    """schedule를 따라 FMU 윈도우를 payload로 방출."""
    rng = rng or np.random.default_rng(0)
    sig = config["signal"]
    geo = BearingGeometry.from_config(config["bearing"])
    cfreqs = characteristic_freqs(geo, sig["rpm"])
    diagnoser = build_diagnoser(config, model, cfreqs)
    wf_pts, interval = sig["waveform_points"], config["simulation"]["interval_sec"]
    schedule = config["simulation"]["schedule"]

    # 스케줄 단계별로 FMU를 그때그때 구동(lazy) → 첫 프레임 지연을 1개 고장 시뮬로 단축
    while True:
        for step in schedule:
            wins = simulate_windows(config, step["fault"], int(step["windows"]),
                                    float(step["severity"]), rng)
            for x in wins:
                payload = build_payload(x, sig["fs"], sig["rpm"], step["fault"],
                                        cfreqs, diagnoser, wf_pts)
                payload["source"] = "fmu"
                yield payload
                if interval > 0:
                    time.sleep(interval)
        if not loop:
            return


if __name__ == "__main__":
    import sys

    from common.config import load_config

    cfg = load_config(); cfg["simulation"]["interval_sec"] = 0
    model = sys.argv[1] if len(sys.argv) > 1 else "envelope"
    print(f"=== FMU source (BearingRotor.fmu, model={model}) ===")
    c = t = 0
    for p in stream_fmu(cfg, model=model, loop=False):
        t += 1; c += p["correct"]
        print(f"  true={p['fault_true']:6s} -> diag={p['diagnosis']:6s} "
              f"{'OK' if p['correct'] else 'XX'} rms={p['features']['rms']:.3f} "
              f"conf={p['confidence']:.2f}")
    print(f"\n  FMU diagnosis accuracy: {c}/{t} = {c/t:.0%}")
