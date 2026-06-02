"""고장 클래스 ↔ 인덱스 매핑 (sklearn/CNN 공통)."""
from physics_model.bearing_signal import FAULTS  # ("normal","BPFO","BPFI","BSF")

CLASSES = list(FAULTS)
LABEL2IDX = {c: i for i, c in enumerate(CLASSES)}
IDX2LABEL = {i: c for i, c in enumerate(CLASSES)}
