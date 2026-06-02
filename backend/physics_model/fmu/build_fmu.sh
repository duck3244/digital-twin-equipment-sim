#!/usr/bin/env bash
# BearingRotor FMU 빌드.
#   - omc 설치 시: OpenModelica 정식 경로 (BearingRotor.mo → FMU)
#   - 미설치 시:  PythonFMU 경로 (bearing_rotor_slave.py → FMU)  ← 현재 검증된 경로
# 두 경로 모두 동일 인터페이스의 BearingRotor.fmu 를 생성한다.
set -euo pipefail
cd "$(dirname "$0")"
ENV_PY="$HOME/miniconda3/envs/py311_pt/bin/python"

if command -v omc >/dev/null 2>&1; then
  echo ">> OpenModelica(omc) 발견 → 정식 경로로 빌드"
  omc build_fmu.mos
else
  echo ">> omc 미설치 → PythonFMU 경로로 빌드"
  echo "   (OpenModelica 정식 빌드를 원하면:  sudo apt install openmodelica  후 재실행)"
  "$ENV_PY" -m pythonfmu build -f bearing_rotor_slave.py
fi
echo ">> 산출물:"; ls -la BearingRotor.fmu
