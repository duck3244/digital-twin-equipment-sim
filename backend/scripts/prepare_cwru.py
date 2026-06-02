"""CWRU 실데이터 → 학습용 윈도우/특징 데이터셋.

입력: data/raw/cwru/*.mat
출력: data/cwru/{signals.npz, features.csv}  (fs=48000, 파일별 rpm 반영)

실행: python -m scripts.prepare_cwru --win 12000 --per-class 240
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

import numpy as np

from common.cwru_io import CWRU_FS, load_windows
from phm_models.features import extract
from physics_model.bearing_signal import BearingGeometry, characteristic_freqs

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "cwru"
OUT = ROOT / "data" / "cwru"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--win", type=int, default=12000, help="윈도우 길이(샘플)")
    ap.add_argument("--per-class", type=int, default=240)
    args = ap.parse_args()

    from common.config import load_config

    cfg = load_config()
    geo = BearingGeometry.from_config(cfg["bearing"])  # CWRU 6205와 동일 기하
    tol = cfg["diagnosis"]["band_tol_hz"]

    X, y, rpm = load_windows(RAW, win_len=args.win, target_per_class=args.per_class)
    print(f"[cwru] {len(X)} windows @ fs={CWRU_FS}, win={args.win}")
    uniq, cnt = np.unique(y, return_counts=True)
    print("  class 분포:", dict(zip(uniq.tolist(), cnt.tolist())))

    # 윈도우별 특징 (파일별 rpm으로 특성주파수 계산)
    rows, feat_keys = [], None
    for xi, yi, ri in zip(X, y, rpm):
        cfreqs = characteristic_freqs(geo, float(ri))
        feats = extract(xi, CWRU_FS, cfreqs, tol)
        if feat_keys is None:
            feat_keys = list(feats.keys())
        rows.append([feats[k] for k in feat_keys] + [yi])

    OUT.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(OUT / "signals.npz", X=X, y=y, rpm=rpm, fs=CWRU_FS)
    with open(OUT / "features.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(feat_keys + ["label"])
        w.writerows(rows)
    print(f"  → {OUT/'signals.npz'}  (X {X.shape})")
    print(f"  → {OUT/'features.csv'}  ({len(feat_keys)} features)")


if __name__ == "__main__":
    main()
