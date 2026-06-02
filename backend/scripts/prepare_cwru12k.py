"""CWRU 48kHz → 12kHz 다운샘플 데이터셋 (sim→real 도메인 적응용 타깃 도메인).

합성 소스(fs=12000, 1s=12000샘플)와 시간축을 맞추기 위해 4배 데시메이트 후 윈도잉.
출력: data/cwru12k/{signals.npz, features.csv}  (fs=12000)

실행: python -m scripts.prepare_cwru12k --per-class 240
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

import numpy as np
import scipy.io
from scipy.signal import decimate

from common.cwru_io import CWRU_FS, file_rpm, file_to_class, _de_signal
from phm_models.features import extract
from physics_model.bearing_signal import BearingGeometry, characteristic_freqs

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "cwru"
OUT = ROOT / "data" / "cwru12k"
DECIM = 4                     # 48k → 12k
FS_OUT = CWRU_FS // DECIM     # 12000


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-class", type=int, default=240)
    ap.add_argument("--win", type=int, default=12000, help="출력 윈도우(12k 기준)")
    args = ap.parse_args()

    from common.config import load_config

    cfg = load_config()
    geo = BearingGeometry.from_config(cfg["bearing"])
    tol = cfg["diagnosis"]["band_tol_hz"]

    by_class: dict[str, list[Path]] = {}
    for f in sorted(RAW.glob("*.mat")):
        by_class.setdefault(file_to_class(f.name), []).append(f)

    X, y, rpm, rows = [], [], [], []
    feat_keys = None
    for cls, files in by_class.items():
        per_file = max(1, -(-args.per_class // len(files)))
        for f in files:
            mat = scipy.io.loadmat(f)
            sig = decimate(_de_signal(mat, f.name).astype(np.float64), DECIM,
                           ftype="fir", zero_phase=True).astype(np.float32)
            r = file_rpm(mat)
            cf = characteristic_freqs(geo, float(r))
            n_max = len(sig) - args.win
            if n_max <= 0:
                continue
            stride = max(1, n_max // max(1, per_file - 1)) if per_file > 1 else n_max
            cnt = 0
            for s in range(0, n_max + 1, stride):
                w = sig[s:s + args.win]
                X.append(w); y.append(cls); rpm.append(r)
                feats = extract(w, FS_OUT, cf, tol)
                if feat_keys is None:
                    feat_keys = list(feats.keys())
                rows.append([feats[k] for k in feat_keys] + [cls])
                cnt += 1
                if cnt >= per_file:
                    break

    OUT.mkdir(parents=True, exist_ok=True)
    X = np.array(X, dtype=np.float32)
    np.savez_compressed(OUT / "signals.npz", X=X, y=np.array(y),
                        rpm=np.array(rpm, dtype=np.float32), fs=FS_OUT)
    with open(OUT / "features.csv", "w", newline="") as fp:
        w = csv.writer(fp); w.writerow(feat_keys + ["label"]); w.writerows(rows)
    uniq, c = np.unique(y, return_counts=True)
    print(f"[cwru12k] {len(X)} windows @ fs={FS_OUT}, win={args.win}  분포={dict(zip(uniq.tolist(), c.tolist()))}")
    print(f"  → {OUT/'signals.npz'} (X {X.shape})")


if __name__ == "__main__":
    main()
