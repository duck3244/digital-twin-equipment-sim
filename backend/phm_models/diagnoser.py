"""베어링 고장 진단기.

세 가지 구현:
  EnvelopeDiagnoser  — 학습 불필요, 엔벨로프-스펙트럼 규칙 기반 (MVP 기본)
  SklearnDiagnoser   — 학습된 sklearn 분류기 (artifacts/rf.joblib)
  TorchCNNDiagnoser  — 학습된 1D-CNN, 원신호 입력 (artifacts/cnn.pt)
build_diagnoser(cfg, kind, char_freqs) 로 종류를 선택해 생성한다.
"""
from __future__ import annotations

from pathlib import Path
from typing import Protocol

import numpy as np

from phm_models.features import envelope_features

ART = Path(__file__).resolve().parent / "artifacts"


class Diagnoser(Protocol):
    def predict(self, x: np.ndarray) -> dict: ...


class EnvelopeDiagnoser:
    """엔벨로프 스펙트럼의 특성주파수 피크/노이즈플로어 비율로 고장을 분류."""

    def __init__(self, fs: int, char_freqs: dict[str, float], tol: float, threshold: float):
        self.fs = fs
        self.char_freqs = char_freqs
        self.tol = tol
        self.threshold = threshold

    def predict(self, x: np.ndarray) -> dict:
        feats = envelope_features(x, self.fs, self.char_freqs, self.tol)
        scores = {f: feats[f"env_{f}_ratio"] for f in ("BPFO", "BPFI", "BSF")}
        best = max(scores, key=scores.get)
        label = best if scores[best] >= self.threshold else "normal"
        confidence = float(scores[best] / (sum(scores.values()) + 1e-12))
        return {"label": label, "scores": scores, "confidence": confidence}


class SklearnDiagnoser:
    """학습된 sklearn 분류기 래퍼 (2단계: 합성데이터로 학습한 모델 연결용).

    model: predict / predict_proba 를 가진 객체. feature_order: 특징 dict → 벡터 순서.
    """

    def __init__(self, model, feature_order: list[str], fs: int,
                 char_freqs: dict[str, float], tol: float):
        from phm_models.features import extract  # 지연 import

        self._extract = extract
        self.model = model
        self.feature_order = feature_order
        self.fs = fs
        self.char_freqs = char_freqs
        self.tol = tol

    def predict(self, x: np.ndarray) -> dict:
        feats = self._extract(x, self.fs, self.char_freqs, self.tol)
        vec = np.array([[feats[k] for k in self.feature_order]])
        label = str(self.model.predict(vec)[0])
        scores = {}
        if hasattr(self.model, "predict_proba"):
            proba = self.model.predict_proba(vec)[0]
            scores = {str(c): round(float(p), 3) for c, p in zip(self.model.classes_, proba)}
        return {"label": label, "scores": scores, "confidence": float(max(scores.values()) if scores else 1.0)}

    @classmethod
    def load(cls, fs: int, char_freqs: dict[str, float], tol: float,
             path: str | Path = ART / "rf.joblib") -> "SklearnDiagnoser":
        import joblib

        bundle = joblib.load(path)
        return cls(bundle["model"], bundle["feature_order"], fs, char_freqs, tol)


class TorchCNNDiagnoser:
    """학습된 1D-CNN으로 원신호를 직접 진단 (artifacts/cnn.pt)."""

    def __init__(self, model, classes: list[str], device: str = "cpu"):
        self.model = model
        self.classes = classes
        self.device = device

    def predict(self, x: np.ndarray) -> dict:
        import torch

        from phm_models.cnn import zscore

        t = zscore(torch.from_numpy(np.asarray(x, dtype=np.float32)).view(1, 1, -1)).to(self.device)
        with torch.no_grad():
            proba = torch.softmax(self.model(t), dim=1)[0].cpu().numpy()
        idx = int(proba.argmax())
        scores = {c: round(float(p), 3) for c, p in zip(self.classes, proba)}
        return {"label": self.classes[idx], "scores": scores, "confidence": float(proba[idx])}

    @classmethod
    def load(cls, path: str | Path = ART / "cnn.pt") -> "TorchCNNDiagnoser":
        import torch

        from phm_models.cnn import BearingCNN

        ckpt = torch.load(path, map_location="cpu")
        classes = ckpt["classes"]
        device = "cuda" if torch.cuda.is_available() else "cpu"
        model = BearingCNN(n_classes=len(classes))
        model.load_state_dict(ckpt["state_dict"])
        model.to(device).eval()
        return cls(model, classes, device)


def build_diagnoser(cfg: dict, kind: str, char_freqs: dict[str, float],
                    *, tag: str = "", fs: int | None = None):
    """kind ∈ {envelope, rf, cnn} 진단기 생성.

    tag: 아티팩트 접미사 (예: '_cwru' → rf_cwru.joblib / cnn_cwru.pt).
    fs:  특징 추출용 샘플링 주파수 override (CWRU replay는 48000).
    """
    fs = fs or cfg["signal"]["fs"]
    tol = cfg["diagnosis"]["band_tol_hz"]
    if kind == "envelope":
        return EnvelopeDiagnoser(fs, char_freqs, tol, cfg["diagnosis"]["fault_threshold"])
    if kind == "rf":
        return SklearnDiagnoser.load(fs, char_freqs, tol, path=ART / f"rf{tag}.joblib")
    if kind == "cnn":
        return TorchCNNDiagnoser.load(path=ART / f"cnn{tag}.pt")
    raise ValueError(f"unknown diagnoser kind {kind!r} (envelope|rf|cnn)")
