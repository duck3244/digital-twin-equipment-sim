"""원신호 기반 1D-CNN 진단모델 학습 (PyTorch, GPU).

입력: data/synthetic/signals.npz  (X: N×L, y: N)
출력: phm_models/artifacts/cnn.pt  (state_dict + classes)

실행:
  python -m phm_models.train_cnn --epochs 20                        # 합성
  python -m phm_models.train_cnn --data cwru --tag _cwru --epochs 30
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from sklearn.metrics import confusion_matrix
from sklearn.model_selection import train_test_split
from torch.utils.data import DataLoader, TensorDataset

from phm_models.cnn import BearingCNN, zscore
from phm_models.labels import CLASSES, LABEL2IDX

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "phm_models" / "artifacts"


def load_split(npz_path: Path, seed: int = 42):
    d = np.load(npz_path, allow_pickle=True)
    X = d["X"].astype(np.float32)             # (N, L)
    y = np.array([LABEL2IDX[s] for s in d["y"]], dtype=np.int64)
    Xtr, Xtmp, ytr, ytmp = train_test_split(X, y, test_size=0.3, stratify=y, random_state=seed)
    Xval, Xte, yval, yte = train_test_split(Xtmp, ytmp, test_size=0.5, stratify=ytmp, random_state=seed)
    return (Xtr, ytr), (Xval, yval), (Xte, yte)


def to_loader(X, y, bs, shuffle):
    t = zscore(torch.from_numpy(X).unsqueeze(1))  # (N,1,L)
    ds = TensorDataset(t, torch.from_numpy(y))
    return DataLoader(ds, batch_size=bs, shuffle=shuffle)


@torch.no_grad()
def evaluate(model, loader, device):
    model.eval()
    preds, gts = [], []
    for xb, yb in loader:
        out = model(xb.to(device))
        preds.append(out.argmax(1).cpu()); gts.append(yb)
    preds = torch.cat(preds).numpy(); gts = torch.cat(gts).numpy()
    return (preds == gts).mean(), confusion_matrix(gts, preds, labels=list(range(len(CLASSES))))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="synthetic", help="data/<DIR>/signals.npz")
    ap.add_argument("--tag", default="", help="artifact 접미사 (예: _cwru)")
    ap.add_argument("--epochs", type=int, default=20)
    ap.add_argument("--bs", type=int, default=64)
    ap.add_argument("--lr", type=float, default=1e-3)
    args = ap.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"[cnn] device={device} ({torch.cuda.get_device_name(0) if device=='cuda' else 'cpu'})")

    npz = ROOT / "data" / args.data / "signals.npz"
    (Xtr, ytr), (Xval, yval), (Xte, yte) = load_split(npz)
    tr = to_loader(Xtr, ytr, args.bs, True)
    val = to_loader(Xval, yval, args.bs, False)
    te = to_loader(Xte, yte, args.bs, False)
    print(f"[cnn] data={args.data} train={len(ytr)} val={len(yval)} test={len(yte)}")

    # 클래스 가중치 (불균형 대응)
    counts = np.bincount(ytr, minlength=len(CLASSES)).astype(np.float32)
    w = torch.tensor(counts.sum() / (len(CLASSES) * np.maximum(counts, 1)), device=device)

    model = BearingCNN(n_classes=len(CLASSES)).to(device)
    opt = torch.optim.Adam(model.parameters(), lr=args.lr)
    crit = nn.CrossEntropyLoss(weight=w)

    best_val, best_state = 0.0, None
    for ep in range(1, args.epochs + 1):
        model.train()
        tot = 0.0
        for xb, yb in tr:
            opt.zero_grad()
            loss = crit(model(xb.to(device)), yb.to(device))
            loss.backward(); opt.step()
            tot += loss.item() * len(xb)
        val_acc, _ = evaluate(model, val, device)
        print(f"  ep{ep:02d} loss={tot/len(ytr):.4f} val_acc={val_acc:.4f}")
        if val_acc >= best_val:
            best_val = val_acc
            best_state = {k: v.cpu().clone() for k, v in model.state_dict().items()}

    model.load_state_dict(best_state)
    test_acc, cm = evaluate(model, te, device)
    print(f"\n[cnn] best_val={best_val:.4f}  test_acc={test_acc:.4f}")
    print("confusion matrix (rows=true, cols=pred):", CLASSES)
    print(cm)

    ART.mkdir(parents=True, exist_ok=True)
    out = ART / f"cnn{args.tag}.pt"
    torch.save({"state_dict": best_state, "classes": CLASSES}, out)
    print(f"\n[cnn] saved → {out}")


if __name__ == "__main__":
    main()
