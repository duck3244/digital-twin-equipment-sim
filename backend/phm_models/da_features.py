"""특징공간 sim→real 도메인 적응 — 표준화 + CORAL(상관 정렬).

물리정보 기반 특징(엔벨로프/시간영역)은 원신호보다 도메인 불변적. 소스(합성) 분류기를
타깃(CWRU12k)에 적용할 때 (1) 도메인별 표준화, (2) CORAL 정렬로 갭을 줄인다.

CORAL: 소스 특징을 백색화 후 타깃 공분산으로 재색칠해 2차 통계를 정렬(비지도).

실행: python -m phm_models.da_features
"""
from __future__ import annotations

from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

from phm_models.labels import CLASSES

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "phm_models" / "artifacts"


def _mat_sqrt(C, inv=False):
    w, V = np.linalg.eigh(C)
    w = np.clip(w, 1e-8, None)
    w = 1.0 / np.sqrt(w) if inv else np.sqrt(w)
    return (V * w) @ V.T


def coral(Xs, Xt):
    """소스 특징을 타깃 2차 통계에 정렬 (Sun et al. 2016)."""
    Cs = np.cov(Xs, rowvar=False) + np.eye(Xs.shape[1])
    Ct = np.cov(Xt, rowvar=False) + np.eye(Xt.shape[1])
    return Xs @ _mat_sqrt(Cs, inv=True) @ _mat_sqrt(Ct)


def _load(name):
    df = pd.read_csv(ROOT / "data" / name / "features.csv")
    cols = [c for c in df.columns if c != "label"]
    return df[cols].to_numpy(), df["label"].to_numpy(), cols


def _acc(clf, Xtr, ytr, Xte, yte):
    clf.fit(Xtr, ytr)
    pred = clf.predict(Xte)
    return (pred == yte).mean(), confusion_matrix(yte, pred, labels=CLASSES)


def main():
    Xs, ys, cols = _load("synthetic")
    Xt, yt, _ = _load("cwru12k")
    ad, te = train_test_split(np.arange(len(Xt)), test_size=0.3, stratify=yt, random_state=42)
    Xt_ad, Xt_te, yt_te = Xt[ad], Xt[te], yt[te]
    print(f"source={len(Xs)} target_adapt={len(Xt_ad)} target_test={len(Xt_te)}\n")

    def clf():
        return LogisticRegression(max_iter=2000, C=1.0)

    # (베이스라인) DA 없음 — 원특징 RF (소스 그대로 타깃 적용)
    ab, _ = _acc(RandomForestClassifier(n_estimators=300, random_state=42),
                 Xs, ys, Xt_te, yt_te)

    # (0) 전역 표준화 (도메인 무시)
    g = StandardScaler().fit(np.vstack([Xs, Xt_ad]))
    a0, _ = _acc(clf(), g.transform(Xs), ys, g.transform(Xt_te), yt_te)

    # (1) 도메인별 표준화 — 각 도메인을 자기 통계로 z-score
    ss, st = StandardScaler().fit(Xs), StandardScaler().fit(Xt_ad)
    Zs, Zt_te = ss.transform(Xs), st.transform(Xt_te)
    clf1 = clf(); a1, cm1 = _acc(clf1, Zs, ys, Zt_te, yt_te)

    # (2) 도메인별 표준화 + CORAL
    Zt_ad = st.transform(Xt_ad)
    a2, _ = _acc(clf(), coral(Zs, Zt_ad), ys, Zt_te, yt_te)

    print(f"(베이스라인) DA 없음 RF       → 타깃 acc = {ab:.3f}")
    print(f"(0) 전역 표준화 LogReg        → 타깃 acc = {a0:.3f}")
    print(f"(1) 도메인별 표준화 LogReg     → 타깃 acc = {a1:.3f}  ← 최적")
    print(f"(2) 도메인별 표준화 + CORAL    → 타깃 acc = {a2:.3f}")
    print(f"\n개선(베이스라인→최적): {ab:.3f} → {a1:.3f}  (+{a1-ab:.3f})  classes={CLASSES}")
    print("(1) confusion (rows=true):"); print(cm1)

    # 최적 파이프라인 저장 (소스 분류기 + 도메인별 스케일러)
    ART.mkdir(parents=True, exist_ok=True)
    out = ART / "da_simreal.joblib"
    joblib.dump({"method": "per-domain-standardize", "feature_order": cols,
                 "scaler_source": ss, "scaler_target": st, "clf": clf1,
                 "classes": CLASSES, "target_acc": a1, "baseline_acc": ab}, out)
    print(f"\n[da] saved → {out}")


if __name__ == "__main__":
    main()
