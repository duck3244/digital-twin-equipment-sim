"""FMU 캐시 replay — data/fmu/signals.npz 의 FMU 생성 윈도우를 스트림으로 재생.

웹 백엔드용(fmpy 미사용, 안전). 캐시는 scripts.cache_fmu 로 사전 생성.
스케줄 순서를 따라 고장별 윈도우를 순환 재생한다.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Iterator

import numpy as np

from phm_models.diagnoser import build_diagnoser
from physics_model.bearing_signal import BearingGeometry, characteristic_freqs
from simulation.simulator import build_payload

ROOT = Path(__file__).resolve().parents[1]
NPZ = ROOT / "data" / "fmu" / "signals.npz"


def stream_fmu_replay(config: dict, *, model: str = "envelope", loop: bool = True,
                      rng: np.random.Generator | None = None) -> Iterator[dict]:
    if not NPZ.exists():
        raise FileNotFoundError(
            "FMU 캐시 없음 — 먼저 'scripts/run_mvp.sh fmu-cache' 실행 필요")
    rng = rng or np.random.default_rng(0)
    d = np.load(NPZ, allow_pickle=True)
    X, y = d["X"].astype(np.float32), d["y"]
    fs = int(d["fs"])

    # 고장별 윈도우 풀
    pools: dict[str, list[np.ndarray]] = {}
    for xi, yi in zip(X, y):
        pools.setdefault(str(yi), []).append(xi)
    ptr = {k: 0 for k in pools}

    sig = config["signal"]
    geo = BearingGeometry.from_config(config["bearing"])
    cfreqs = characteristic_freqs(geo, sig["rpm"])
    diagnoser = build_diagnoser(config, model, cfreqs)
    wf_pts, interval = sig["waveform_points"], config["simulation"]["interval_sec"]
    schedule = config["simulation"]["schedule"]

    while True:
        for step in schedule:
            fault = step["fault"]
            pool = pools.get(fault, [])
            if not pool:
                continue
            for _ in range(int(step["windows"])):
                x = pool[ptr[fault] % len(pool)]
                ptr[fault] += 1
                payload = build_payload(x, fs, sig["rpm"], fault, cfreqs, diagnoser, wf_pts)
                payload["source"] = "fmu"
                yield payload
                if interval > 0:
                    time.sleep(interval)
        if not loop:
            return
