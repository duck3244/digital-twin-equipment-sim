"""합성 데이터셋 생성 — data/synthetic/ 에 신호(.npz)와 특징(features.csv) 저장.

2단계(합성데이터로 진단모델 학습)의 입력으로 사용. 기존 PHM 모델 학습/검증에 활용.

실행: python -m scripts.generate_dataset --per-class 200
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

import numpy as np

from common.config import load_config
from phm_models.features import extract
from physics_model.bearing_signal import FAULTS, BearingGeometry, characteristic_freqs, synth_signal

OUT_DIR = Path(__file__).resolve().parents[1] / "data" / "synthetic"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--per-class", type=int, default=200, help="클래스당 샘플 수")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    cfg = load_config()
    sig = cfg["signal"]
    geo = BearingGeometry.from_config(cfg["bearing"])
    cfreqs = characteristic_freqs(geo, sig["rpm"])
    tol = cfg["diagnosis"]["band_tol_hz"]
    rng = np.random.default_rng(args.seed)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    X, y, rows = [], [], []
    feat_keys: list[str] | None = None

    for fault in FAULTS:
        for _ in range(args.per_class):
            severity = 0.0 if fault == "normal" else float(rng.uniform(0.4, 1.0))
            x = synth_signal(
                fault, geo, sig["rpm"], fs=sig["fs"], duration=sig["window_sec"],
                severity=severity, resonance_hz=sig["resonance_hz"],
                damping=sig["damping"], snr_db=sig["snr_db"], rng=rng,
            )
            feats = extract(x, sig["fs"], cfreqs, tol)
            if feat_keys is None:
                feat_keys = list(feats.keys())
            X.append(x)
            y.append(fault)
            rows.append([feats[k] for k in feat_keys] + [fault])

    np.savez_compressed(OUT_DIR / "signals.npz", X=np.array(X, dtype=np.float32),
                        y=np.array(y), fs=sig["fs"])
    with open(OUT_DIR / "features.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(feat_keys + ["label"])
        w.writerows(rows)

    print(f"[dataset] {len(X)} samples ({args.per_class}/class × {len(FAULTS)} classes)")
    print(f"  → {OUT_DIR/'signals.npz'}  (X shape: {np.array(X).shape})")
    print(f"  → {OUT_DIR/'features.csv'}  ({len(feat_keys)} features)")


if __name__ == "__main__":
    main()
