"""CWRU 실데이터 replay — 저장된 윈도우를 실시간 스트림으로 흘려보낸다.

시뮬레이터 대신 실제 베어링 신호를 디지털 트윈 대시보드에 공급(연동)한다.
진단은 CWRU로 재학습한 모델(tag=_cwru)을 사용.

사전: scripts.prepare_cwru + phm_models.train_cnn/train_sklearn --data cwru --tag _cwru
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Iterator

import numpy as np

from common.cwru_io import DEFAULT_RPM
from phm_models.diagnoser import build_diagnoser
from physics_model.bearing_signal import BearingGeometry, characteristic_freqs
from simulation.simulator import build_payload

ROOT = Path(__file__).resolve().parents[1]
NPZ = ROOT / "data" / "cwru" / "signals.npz"


def stream_cwru(config: dict, *, model: str = "cnn", loop: bool = True,
                shuffle: bool = True, seed: int = 0) -> Iterator[dict]:
    """CWRU 윈도우를 하나씩 payload로 변환해 방출."""
    d = np.load(NPZ, allow_pickle=True)
    X, y, rpm = d["X"].astype(np.float32), d["y"], d["rpm"].astype(np.float32)
    fs = int(d["fs"])

    geo = BearingGeometry.from_config(config["bearing"])
    cfreqs = characteristic_freqs(geo, DEFAULT_RPM)  # 표시/특징용 대표 rpm
    diagnoser = build_diagnoser(config, model, cfreqs, tag="_cwru", fs=fs)

    wf_pts = config["signal"]["waveform_points"]
    interval = config["simulation"]["interval_sec"]
    rng = np.random.default_rng(seed)
    order = np.arange(len(X))

    while True:
        if shuffle:
            rng.shuffle(order)
        for i in order:
            cf = characteristic_freqs(geo, float(rpm[i]))
            payload = build_payload(X[i], fs, float(rpm[i]), str(y[i]),
                                    cf, diagnoser, wf_pts)
            payload["source"] = "cwru"
            yield payload
            if interval > 0:
                time.sleep(interval)
        if not loop:
            return


if __name__ == "__main__":
    import sys

    from common.config import load_config

    cfg = load_config(); cfg["simulation"]["interval_sec"] = 0
    model = sys.argv[1] if len(sys.argv) > 1 else "cnn"
    print(f"=== CWRU replay (model={model}_cwru) ===")
    c = t = 0
    for n, p in enumerate(stream_cwru(cfg, model=model, loop=False)):
        t += 1; c += p["correct"]
        if n < 24:
            print(f"  true={p['fault_true']:6s} diag={p['diagnosis']:6s} "
                  f"{'OK' if p['correct'] else 'XX'} conf={p['confidence']:.2f}")
    print(f"\n  replay accuracy: {c}/{t} = {c/t:.1%}")
