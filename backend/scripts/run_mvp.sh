#!/usr/bin/env bash
# 1단계 MVP 실행 헬퍼. 프로젝트 루트에서 실행.
set -euo pipefail
cd "$(dirname "$0")/.."

ENV_PY="$HOME/miniconda3/envs/py311_pt/bin/python"

case "${1:-demo}" in
  demo)
    # 인프라 없이 즉시 데모. 모델 선택: demo [envelope|rf|cnn] (기본 envelope)
    echo ">> standalone 대시보드 (model=${2:-envelope}, 인프라 불필요)"
    "$ENV_PY" -m dashboard.ws_server --standalone --model "${2:-envelope}"
    ;;
  dataset)
    # 합성 데이터셋 생성 (2단계 학습용)
    "$ENV_PY" -m scripts.generate_dataset --per-class "${2:-200}"
    ;;
  train)
    # 합성데이터 진단모델 학습 (RandomForest + 1D-CNN). 사전: dataset 생성 필요
    "$ENV_PY" -m phm_models.train_sklearn
    "$ENV_PY" -m phm_models.train_cnn --epochs "${2:-20}"
    ;;
  cwru-prep)
    # CWRU 실데이터(.mat) → 윈도우/특징 데이터셋
    "$ENV_PY" -m scripts.prepare_cwru --win 12000 --per-class "${2:-240}"
    ;;
  cwru-train)
    # CWRU 실데이터로 재학습 (artifacts: rf_cwru.joblib, cnn_cwru.pt)
    "$ENV_PY" -m phm_models.train_sklearn --data cwru --tag _cwru
    "$ENV_PY" -m phm_models.train_cnn --data cwru --tag _cwru --epochs "${2:-30}"
    ;;
  cwru)
    # CWRU 실데이터 replay 대시보드 → http://localhost:8000  (model: cnn|rf)
    echo ">> CWRU 실데이터 replay (model=${2:-cnn})"
    "$ENV_PY" -m dashboard.ws_server --standalone --source cwru --model "${2:-cnn}"
    ;;
  fmu-build)
    # BearingRotor FMU 빌드 (omc 있으면 OpenModelica, 없으면 PythonFMU)
    bash physics_model/fmu/build_fmu.sh
    ;;
  fmu)
    # FMU 물리모델 구동 (레거시 vanilla 대시보드, 라이브 fmpy) → http://localhost:8000
    echo ">> FMU 물리모델 source (model=${2:-envelope})"
    "$ENV_PY" -m dashboard.ws_server --standalone --source fmu --model "${2:-envelope}"
    ;;
  fmu-cache)
    # 웹 백엔드용 FMU 출력 캐시 (uvicorn 워커스레드의 PythonFMU 직접실행은 segfault → replay)
    "$ENV_PY" -m scripts.cache_fmu --per-fault "${2:-8}"
    ;;
  api)
    # 웹앱 백엔드 (REST 제어 + WS). 프런트: frontend에서 npm run dev(:5173) proxy, 또는 빌드 후 dist 서빙
    echo ">> FastAPI 웹 백엔드 → http://localhost:8000 (옵션 /api/options, 스트림 /ws)"
    "$ENV_PY" -m uvicorn api.server:app --host 0.0.0.0 --port 8000 --reload
    ;;
  rul)
    # 열화(run-to-failure) + RUL 예측 대시보드 → http://localhost:8000
    echo ">> RUL 열화 시나리오 대시보드"
    "$ENV_PY" -m dashboard.ws_server --standalone --scenario degradation
    ;;
  da-prep)
    # sim→real 도메인 적응용 타깃: CWRU 48k→12k 다운샘플
    "$ENV_PY" -m scripts.prepare_cwru12k --per-class "${2:-240}"
    ;;
  da)
    # 도메인 적응 실험: 원신호 DANN(GPU) + 특징공간(표준화/CORAL). 사전: dataset + da-prep
    echo "## 원신호 DANN (gradient reversal)"; "$ENV_PY" -m phm_models.train_dann --epochs "${2:-40}"
    echo; echo "## 특징공간 DA (표준화 + CORAL)"; "$ENV_PY" -m phm_models.da_features
    ;;
  infra)
    # MQTT + InfluxDB + Grafana 기동
    docker compose up -d
    echo ">> InfluxDB http://localhost:8086  Grafana http://localhost:3000 (admin/admin)"
    ;;
  publisher)
    "$ENV_PY" -m streaming.mqtt_publisher ;;
  influx)
    "$ENV_PY" -m streaming.mqtt_to_influx ;;
  dashboard)
    # MQTT 구독 모드 대시보드
    "$ENV_PY" -m dashboard.ws_server ;;
  *)
    echo "usage: $0 {demo [m]|dataset [N]|train [E]|cwru-prep|cwru-train|cwru [m]|fmu-build|fmu [m]|fmu-cache|api|rul|da-prep|da [E]|infra|publisher|influx|dashboard}" ; exit 1 ;;
esac
