"""DANN — Domain-Adversarial Neural Network (gradient reversal).

비지도 도메인 적응: 소스(합성, 레이블) + 타깃(CWRU, 비레이블)로 학습해 도메인 판별기를
'속이는' 방향으로 특징을 정렬 → 도메인 불변 특징 추출기. 백본은 BearingCNN.features 재사용.
"""
from __future__ import annotations

import torch
import torch.nn as nn

from phm_models.cnn import BearingCNN


class GradReverse(torch.autograd.Function):
    """순전파 항등, 역전파 시 그래디언트 부호 반전(×-λ)."""

    @staticmethod
    def forward(ctx, x, lambda_):
        ctx.lambda_ = lambda_
        return x.view_as(x)

    @staticmethod
    def backward(ctx, grad):
        return -ctx.lambda_ * grad, None


class DANN(nn.Module):
    def __init__(self, n_classes: int = 4):
        super().__init__()
        base = BearingCNN(n_classes)
        self.feature = base.features          # conv stack → (B,64,1)
        self.flatten = nn.Flatten()
        self.label_clf = nn.Sequential(nn.Dropout(0.3), nn.Linear(64, n_classes))
        self.domain_clf = nn.Sequential(
            nn.Linear(64, 32), nn.ReLU(), nn.Dropout(0.3), nn.Linear(32, 2)
        )

    def extract(self, x):
        return self.flatten(self.feature(x))

    def forward(self, x, lambda_: float = 0.0):
        f = self.extract(x)
        y = self.label_clf(f)
        d = self.domain_clf(GradReverse.apply(f, lambda_))
        return y, d
