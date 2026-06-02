"""FMU 물리모델 출력을 오프라인 시뮬레이션해 디스크에 캐시.

웹 백엔드(uvicorn)는 PythonFMU FMU(임베디드 CPython)를 워커스레드에서 직접 돌리면
호스트 인터프리터와 충돌(segfault)한다. 따라서 깨끗한 프로세스(본 스크립트)에서 한 번
시뮬레이션해 윈도우를 저장하고, 웹은 fmu_replay로 캐시를 재생한다(fmpy 미사용).

출력: data/fmu/signals.npz  (X, y, fs)
실행: python -m scripts.cache_fmu --per-fault 8
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from common.config import load_config
from physics_model.bearing_signal import FAULTS
from simulation.fmu_source import simulate_windows

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "fmu"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-fault", type=int, default=8)
    args = ap.parse_args()
    cfg = load_config()
    rng = np.random.default_rng(0)

    # 스케줄의 고장별 대표 severity (없으면 0.8 / normal 0)
    sev = {s["fault"]: float(s["severity"]) for s in cfg["simulation"]["schedule"]}
    X, y = [], []
    for fault in FAULTS:
        s = sev.get(fault, 0.0 if fault == "normal" else 0.8)
        wins = simulate_windows(cfg, fault, args.per_fault, s, rng)
        X.extend(wins); y.extend([fault] * len(wins))
        print(f"  {fault:6s} sev={s:.2f} → {len(wins)} windows")

    OUT.mkdir(parents=True, exist_ok=True)
    X = np.array(X, dtype=np.float32)
    np.savez_compressed(OUT / "signals.npz", X=X, y=np.array(y), fs=cfg["signal"]["fs"])
    print(f"[fmu-cache] {len(X)} windows → {OUT/'signals.npz'} (X {X.shape})")


if __name__ == "__main__":
    main()
