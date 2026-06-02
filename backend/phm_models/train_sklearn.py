"""특징 기반 RandomForest 진단모델 학습 (베이스라인).

입력: data/<DATA>/features.csv  (generate_dataset.py / prepare_cwru.py 산출)
출력: phm_models/artifacts/rf<TAG>.joblib  (model + feature_order)

실행:
  python -m phm_models.train_sklearn                       # 합성
  python -m phm_models.train_sklearn --data cwru --tag _cwru
"""
from __future__ import annotations

import argparse
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.model_selection import train_test_split

from phm_models.labels import CLASSES

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "phm_models" / "artifacts"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="synthetic", help="data/<DIR>/features.csv")
    ap.add_argument("--tag", default="", help="artifact 접미사 (예: _cwru)")
    args = ap.parse_args()

    df = pd.read_csv(ROOT / "data" / args.data / "features.csv")
    feature_order = [c for c in df.columns if c != "label"]
    X = df[feature_order].to_numpy()
    y = df["label"].to_numpy()

    Xtr, Xte, ytr, yte = train_test_split(
        X, y, test_size=0.2, stratify=y, random_state=42
    )
    clf = RandomForestClassifier(n_estimators=300, random_state=42,
                                 n_jobs=-1, class_weight="balanced")
    clf.fit(Xtr, ytr)

    pred = clf.predict(Xte)
    acc = (pred == yte).mean()
    print(f"[rf] test accuracy: {acc:.4f}  (n_test={len(yte)})")
    print(classification_report(yte, pred, labels=CLASSES, digits=3))
    print("confusion matrix (rows=true, cols=pred):", CLASSES)
    print(confusion_matrix(yte, pred, labels=CLASSES))

    # 상위 특징 중요도
    imp = sorted(zip(feature_order, clf.feature_importances_), key=lambda t: -t[1])
    print("\ntop features:", [(k, round(v, 3)) for k, v in imp[:6]])

    ART.mkdir(parents=True, exist_ok=True)
    out = ART / f"rf{args.tag}.joblib"
    joblib.dump({"model": clf, "feature_order": feature_order, "classes": CLASSES}, out)
    print(f"\n[rf] saved → {out}")


if __name__ == "__main__":
    main()
