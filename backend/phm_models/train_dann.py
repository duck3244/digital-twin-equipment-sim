"""sim→real 도메인 적응 학습/평가.

소스: data/synthetic/signals.npz (레이블) · 타깃: data/cwru12k/signals.npz (적응 시 비레이블)
두 모델을 동일 백본/에폭으로 비교:
  (A) source-only 베이스라인 — 도메인 손실 없음
  (B) DANN — gradient-reversal 도메인 적응
타깃 test 분할에서 정확도 비교 후 DANN 저장(artifacts/dann.pt).

실행: python -m phm_models.train_dann --epochs 40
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

from phm_models.cnn import zscore
from phm_models.dann import DANN
from phm_models.labels import CLASSES, LABEL2IDX

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "phm_models" / "artifacts"


def load(npz):
    d = np.load(npz, allow_pickle=True)
    X = zscore(torch.from_numpy(d["X"].astype(np.float32)).unsqueeze(1))
    y = torch.tensor([LABEL2IDX[s] for s in d["y"]], dtype=torch.long)
    return X, y


@torch.no_grad()
def target_acc(model, X, y, device):
    model.eval()
    pred = model(X.to(device))[0].argmax(1).cpu()
    return (pred == y).float().mean().item(), confusion_matrix(y, pred, labels=list(range(len(CLASSES))))


def train(dann_mode: bool, Xs, ys, Xt_adapt, Xte, yte, device, epochs, bs, lr, seed=42):
    torch.manual_seed(seed)
    model = DANN(len(CLASSES)).to(device)
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    ce = nn.CrossEntropyLoss()
    src = DataLoader(TensorDataset(Xs, ys), batch_size=bs, shuffle=True, drop_last=True)
    tgt = DataLoader(TensorDataset(Xt_adapt), batch_size=bs, shuffle=True, drop_last=True)
    n_batches = min(len(src), len(tgt))

    for ep in range(1, epochs + 1):
        model.train()
        si, ti = iter(src), iter(tgt)
        p = ep / epochs
        lam = (2.0 / (1.0 + np.exp(-10 * p)) - 1.0) if dann_mode else 0.0
        for _ in range(n_batches):
            xs, lab = next(si); (xt,) = next(ti)
            xs, lab, xt = xs.to(device), lab.to(device), xt.to(device)
            opt.zero_grad()
            ys_pred, ds_pred = model(xs, lam)
            loss = ce(ys_pred, lab)
            if dann_mode:
                _, dt_pred = model(xt, lam)
                dom = torch.cat([ds_pred, dt_pred])
                dlab = torch.cat([torch.zeros(len(ds_pred), dtype=torch.long),
                                  torch.ones(len(dt_pred), dtype=torch.long)]).to(device)
                loss = loss + ce(dom, dlab)
            loss.backward(); opt.step()
    acc, cm = target_acc(model, Xte, yte, device)
    return model, acc, cm


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--bs", type=int, default=64)
    ap.add_argument("--lr", type=float, default=1e-3)
    args = ap.parse_args()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"[dann] device={device}")

    Xs, ys = load(ROOT / "data" / "synthetic" / "signals.npz")     # 소스(합성)
    Xt, yt = load(ROOT / "data" / "cwru12k" / "signals.npz")       # 타깃(CWRU12k)
    # 타깃: 적응용(비레이블) / 평가용 분할
    idx = np.arange(len(Xt))
    ad, te = train_test_split(idx, test_size=0.3, stratify=yt.numpy(), random_state=42)
    Xt_adapt, Xte, yte = Xt[ad], Xt[te], yt[te]
    print(f"[dann] source={len(Xs)} target_adapt={len(Xt_adapt)} target_test={len(Xte)}")

    base, acc_base, cm_base = train(False, Xs, ys, Xt_adapt, Xte, yte, device,
                                    args.epochs, args.bs, args.lr)
    print(f"\n[A] source-only  → 타깃 정확도 = {acc_base:.3f}")
    print(cm_base)

    model, acc_dann, cm_dann = train(True, Xs, ys, Xt_adapt, Xte, yte, device,
                                     args.epochs, args.bs, args.lr)
    print(f"\n[B] DANN         → 타깃 정확도 = {acc_dann:.3f}")
    print(cm_dann)
    print(f"\n[dann] 개선: {acc_base:.3f} → {acc_dann:.3f}  (+{acc_dann-acc_base:.3f}) "
          f"classes={CLASSES}")

    ART.mkdir(parents=True, exist_ok=True)
    out = ART / "dann.pt"
    torch.save({"state_dict": model.state_dict(), "classes": CLASSES,
                "target_acc": acc_dann, "baseline_acc": acc_base}, out)
    print(f"[dann] saved → {out}")


if __name__ == "__main__":
    main()
