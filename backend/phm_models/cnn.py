"""원신호 기반 1D-CNN 베어링 진단 모델 정의."""
from __future__ import annotations

import torch
import torch.nn as nn


class BearingCNN(nn.Module):
    """진동 윈도우(1×L) → 고장 클래스 분류용 경량 1D-CNN."""

    def __init__(self, n_classes: int = 4):
        super().__init__()
        self.features = nn.Sequential(
            nn.Conv1d(1, 16, kernel_size=64, stride=4, padding=0),
            nn.BatchNorm1d(16), nn.ReLU(), nn.MaxPool1d(4),
            nn.Conv1d(16, 32, kernel_size=16, stride=2, padding=0),
            nn.BatchNorm1d(32), nn.ReLU(), nn.MaxPool1d(4),
            nn.Conv1d(32, 64, kernel_size=8, padding=0),
            nn.BatchNorm1d(64), nn.ReLU(),
            nn.AdaptiveMaxPool1d(1),
        )
        self.head = nn.Sequential(nn.Flatten(), nn.Dropout(0.3), nn.Linear(64, n_classes))

    def forward(self, x: torch.Tensor) -> torch.Tensor:  # x: (B,1,L)
        return self.head(self.features(x))


def zscore(x: torch.Tensor) -> torch.Tensor:
    """샘플별 z-score 정규화 (마지막 축 기준)."""
    mean = x.mean(dim=-1, keepdim=True)
    std = x.std(dim=-1, keepdim=True) + 1e-8
    return (x - mean) / std
