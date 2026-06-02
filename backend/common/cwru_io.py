"""CWRU 베어링 데이터(.mat) 로더 — 파일명→클래스 매핑, DE 신호 윈도잉.

CWRU 12k/48k 구동단(Drive-End) 데이터. 본 프로젝트 data/raw/cwru 는 48kHz SKF 6205.
파일명 접두로 클래스 결정: Normal→normal, IR→BPFI(내륜), OR→BPFO(외륜), B→BSF(볼).
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import scipy.io

CWRU_FS = 48000          # 본 데이터셋 샘플링 주파수 [Hz]
DEFAULT_RPM = 1772       # normal 파일에 RPM 필드가 없을 때 (1hp)


def file_to_class(name: str) -> str:
    base = Path(name).name
    if base.lower().startswith("time_normal") or "normal" in base.lower():
        return "normal"
    if base.startswith("IR"):
        return "BPFI"
    if base.startswith("OR"):
        return "BPFO"
    if base.startswith("B"):
        return "BSF"
    raise ValueError(f"클래스를 판별할 수 없는 파일: {base}")


def _de_signal(mat: dict, fname: str) -> np.ndarray:
    """파일명 끝 번호와 일치하는 X<num>_DE_time 을 우선 선택 (모호성 해소)."""
    de_keys = [k for k in mat if k.endswith("_DE_time")]
    if not de_keys:
        raise ValueError(f"{fname}: DE_time 신호 없음")
    nums = re.findall(r"_(\d+)", Path(fname).stem)
    if nums:
        want = f"X{nums[-1]}_DE_time"
        if want in de_keys:
            return mat[want].ravel().astype(np.float32)
    # fallback: 가장 긴 신호
    return max((mat[k].ravel() for k in de_keys), key=len).astype(np.float32)


def file_rpm(mat: dict) -> float:
    for k in mat:
        if k.endswith("RPM"):
            return float(np.ravel(mat[k])[0])
    return float(DEFAULT_RPM)


def load_windows(
    raw_dir: str | Path,
    win_len: int = 12000,
    target_per_class: int = 240,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """CWRU .mat 들을 윈도우로 분할. 클래스 균형을 맞춰 파일별 stride 자동 조정.

    반환: X (N, win_len) float32, y (N,) str, rpm (N,) float
    """
    raw_dir = Path(raw_dir)
    files = sorted(raw_dir.glob("*.mat"))
    by_class: dict[str, list[Path]] = {}
    for f in files:
        by_class.setdefault(file_to_class(f.name), []).append(f)

    X, y, rpm = [], [], []
    for cls, fs_list in by_class.items():
        per_file = max(1, -(-target_per_class // len(fs_list)))  # ceil
        for f in fs_list:
            mat = scipy.io.loadmat(f)
            sig = _de_signal(mat, f.name)
            r = file_rpm(mat)
            n_max = (len(sig) - win_len)
            if n_max <= 0:
                continue
            stride = max(1, n_max // max(1, per_file - 1)) if per_file > 1 else n_max
            count = 0
            for start in range(0, n_max + 1, stride):
                X.append(sig[start:start + win_len])
                y.append(cls)
                rpm.append(r)
                count += 1
                if count >= per_file:
                    break
    return np.array(X, dtype=np.float32), np.array(y), np.array(rpm, dtype=np.float32)
