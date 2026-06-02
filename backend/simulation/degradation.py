"""열화(run-to-failure) 시나리오 + RUL 스트림.

대상 고장의 심각도를 점증시켜 설비 열화를 모사하고, 진동에서 건강지표(HI)를 뽑아
WienerRUL로 잔존수명을 온라인 추정한다. 고장 임계 도달 시 새 유닛으로 리셋(데모 루프).
HI = 활성 고장 특성주파수 대역의 엔벨로프 진폭(env_<fault>).
"""
from __future__ import annotations

import time
from typing import Iterator

import numpy as np

from phm_models.diagnoser import build_diagnoser
from phm_models.features import envelope_features
from phm_models.rul import WienerRUL
from physics_model.bearing_signal import BearingGeometry, characteristic_freqs, synth_signal
from simulation.simulator import build_payload


def stream_degradation(config: dict, *, model: str = "envelope", loop: bool = True,
                       rng: np.random.Generator | None = None) -> Iterator[dict]:
    rng = rng or np.random.default_rng(0)
    sig, rcfg = config["signal"], config["rul"]
    geo = BearingGeometry.from_config(config["bearing"])
    cfreqs = characteristic_freqs(geo, sig["rpm"])
    diagnoser = build_diagnoser(config, model, cfreqs)
    fault = rcfg["target_fault"]
    fs, tol = sig["fs"], config["diagnosis"]["band_tol_hz"]
    wf_pts, interval = sig["waveform_points"], config["simulation"]["interval_sec"]

    estimator = WienerRUL(threshold=float(rcfg["threshold"]),
                          window=int(rcfg["window"]), ewma=float(rcfg["ewma"]))
    unit = 0
    while True:
        estimator.reset()
        unit += 1
        sev = float(rcfg["sev_start"])
        while True:
            s = max(0.0, sev + rng.normal(0, rcfg["sev_noise"]))
            x = synth_signal(fault, geo, sig["rpm"], fs=fs, duration=sig["window_sec"],
                             severity=s, resonance_hz=sig["resonance_hz"],
                             damping=sig["damping"], snr_db=sig["snr_db"], rng=rng)
            hi = envelope_features(x, fs, cfreqs, tol)[f"env_{fault}"]
            rul = estimator.update(hi)

            payload = build_payload(x, fs, sig["rpm"], fault, cfreqs, diagnoser, wf_pts)
            payload["source"] = "degradation"
            payload["unit"] = unit
            payload["unit_step"] = estimator.step
            payload["severity"] = round(s, 3)
            payload["rul"] = rul          # HI/RUL 필드 묶음
            yield payload

            if interval > 0:
                time.sleep(interval)
            if rul["failed"]:
                break          # 새 유닛으로
            sev += float(rcfg["sev_rate"])
        if not loop:
            return


if __name__ == "__main__":
    from common.config import load_config

    cfg = load_config(); cfg["simulation"]["interval_sec"] = 0
    print("=== 열화 시나리오 + RUL (1 유닛) ===")
    errs = []
    for p in stream_degradation(cfg, loop=False):
        r = p["rul"]
        print(f"  step={p['unit_step']:02d} sev={p['severity']:.2f} "
              f"HI={r['hi']:.4f}/{r['hi_threshold']} health={r['health']:.2f} "
              f"drift={r['drift']:.4f} RUL={r['rul']:5.1f} [{r['rul_lower']:.1f},{r['rul_upper']:.1f}] "
              f"{'<<FAIL' if r['failed'] else ''}")
        if not r["failed"] and r["rul"] < 900:
            errs.append((p["unit_step"], r["rul"], r["fail_step"]))
    if errs:
        actual = errs[-1][0] + 1
        print(f"\n  실제 고장 스텝 ≈ {actual}")
        mid = errs[len(errs)//2]
        print(f"  중반(step {mid[0]}) 예측 고장스텝={mid[2]:.0f} (실제 {actual}) → 오차 {abs(mid[2]-actual):.0f} 스텝")
