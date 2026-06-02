# Digital Twin 기반 설비 시뮬레이션 (회전체/베어링)

> 추천 가이드 #14 — *"예측만 하던 것 → 시뮬레이션 + 실시간 모니터링 대시보드"*
> 환경: Ubuntu 22.04 / RTX 4060 8GB · conda env: **py311_pt**
> 📁 코드는 모노레포의 `backend/` 아래로 이동됨 — **모든 명령은 `backend/`에서 실행**
> (예: `cd backend && ./scripts/run_mvp.sh demo`). 프런트엔드는 `../frontend/`(예정).

## 개요

기존 PHM 자산(베어링·배터리·풍력 RUL 예측, CWRU/NASA 베어링 진단)을 **데이터 기반 레이어**로
재활용하고, 그 위에 ① OpenModelica 기반 **물리 시뮬레이션 레이어**와 ② MQTT→InfluxDB→Grafana
**실시간 모니터링 대시보드**를 얹는 하이브리드 Digital Twin 프로젝트.

핵심 차별점: **OpenModelica 물리모델로 합성 고장 데이터 생성 → 진단모델 보강 → 실시간 DT 대시보드
→ (선택) LLM 이상 설명 레이어**.

## 아키텍처 (하이브리드: 물리 + 데이터)

```
[물리 시뮬레이션]                 [데이터 기반]
OpenModelica 5-DoF 베어링모델  →  기존 PHM 진단/RUL 모델 (PyTorch)
   │  FMU export (PythonFMU/fmpy)        │
   └──────────────┬─────────────────────┘
                  ▼
        센서/시뮬레이터 신호
                  │ MQTT (paho-mqtt)
                  ▼
        Telegraf → InfluxDB / TimescaleDB
                  │
                  ▼
        Grafana (실시간) + FastAPI WebSocket
                  │
                  ▼  (선택, 3단계)
        RAG/LLM 이상 설명 레이어
```

> ⚠️ DT 정의는 출처마다 다름 — 교과서적 "4요소 폐루프" 도식을 절대 명제로 인용하지 말 것
> (이번 기술검토 적대적 검증에서 해당 정의는 기각됨).

## 단계별 로드맵

### 1단계 — MVP (며칠 규모, GPU 학습 불필요)
- [ ] OpenModelica로 베어링 회전체 물리모델 1개 구축 (5-DoF + 고장 파라미터)
- [ ] 정상/고장 시뮬레이션 신호 생성 → `data/synthetic/`
- [ ] 기존 PHM 진단모델 연결 (`phm_models/`)
- [ ] MQTT → InfluxDB → Grafana 실시간 대시보드 표출
- (FMU/OpenTwins 없이 Python+MQTT+InfluxDB+Grafana만으로 성립)

### 2단계 — 진단모델 학습 + FMU 통합
- [x] 합성 데이터셋 생성 (`scripts/generate_dataset.py`, 300/class × 4)
- [x] **RandomForest 베이스라인** (특징 기반) — test acc **99.6%** → `artifacts/rf.joblib`
- [x] **1D-CNN** (원신호, GPU 학습) — test acc **98.9%** → `artifacts/cnn.pt`
- [x] 학습 모델을 진단기(`SklearnDiagnoser`/`TorchCNNDiagnoser`)로 대시보드 연결 (`--model rf|cnn`)
- [x] **CWRU 실데이터 연동·재학습** (48kHz SKF 6205, `cwru_bearing_classification`에서 복사)
      → RF **94.3%**, 1D-CNN **100%** (held-out test) → `artifacts/*_cwru.*`
- [x] **CWRU replay 대시보드 연동** — 실신호를 트윈에 흘려보내 실시간 진단 (`--source cwru`)
- [x] **물리모델 FMU export (FMI 2.0 Co-Sim)** — 로터-베어링 ODE 모델
      → PythonFMU로 `BearingRotor.fmu` 빌드, fmpy 구동, 엔벨로프 진단 **20/20**
      → 대시보드 연동 (`--source fmu`). OpenModelica 정식 경로(.mo + omc) 동봉(omc 설치 시)
- [x] **RUL 예측선 (Wiener-process)** — run-to-failure 열화 시나리오 + 건강지표(HI) +
      잔존수명 온라인 추정(평균/90% 구간) → 대시보드 예측선 (`--scenario degradation`)
- [x] **도메인 적응 (sim→real)** — 합성 학습 → CWRU 일반화. 갭 정량화 후 적응
      → 원신호 DANN은 음의 전이(17%), **특징공간 도메인별 표준화 55%→80%** (+25%p)

### 도메인 적응 (sim→real) 실행
```bash
./scripts/run_mvp.sh da-prep        # CWRU 48k→12k 다운샘플(타깃 도메인)
./scripts/run_mvp.sh da             # DANN(원신호) + 특징공간 DA(표준화/CORAL) 비교
```
> **갭 정량화**: 합성 학습 모델을 CWRU12k에 적용 시 CNN(원신호) 30%·RF(특징) 55% → 큰 도메인 시프트.
> **결과**: 원신호 DANN(gradient reversal)은 갭이 커 음의 전이(17%) — 정직한 음성 결과.
> 물리정보 기반 **특징공간 DA**가 우세: 도메인별 표준화 **79.9%**(베이스라인 55.2% 대비 +24.7%p),
> CORAL 72.6%. normal은 완벽 분류, 잔여 혼동은 고장유형 간(물리적으로 더 어려움).
> 한계: 같은 부하(1hp)만 보유 → 교차부하(0/2/3hp) DA는 데이터 추가 시 확장.

### RUL 열화 시나리오 실행
```bash
./scripts/run_mvp.sh rul            # run-to-failure + RUL 예측 대시보드 → localhost:8000
```
> HI = 활성 고장 특성주파수 대역의 엔벨로프 에너지(env_<fault>). 심각도를 점증시켜 열화를
> 모사하고, Wiener 드리프트-확산 모델의 최초도달시간으로 RUL을 추정(국소 선형 근사로
> 비선형 열화 적응). 임계 도달 시 새 유닛으로 리셋. ⚠️ HI가 초선형 증가라 중반엔 RUL을
> 다소 과대추정(선형 드리프트 한계), 말기로 갈수록 예측·신뢰구간이 수렴.

### FMU 물리모델 경로 실행
```bash
./scripts/run_mvp.sh fmu-build      # bearing_rotor_slave.py → BearingRotor.fmu (PythonFMU)
./scripts/run_mvp.sh fmu            # FMU 구동 대시보드 → localhost:8000
```
> 물리모델 레이어: `m·x'' + c·x' + k·x = F_불평형 + F_충격(특성주파수 속도킥)`,
> 공진 k=(2π·3kHz)². FMU 출력에 워밍업 폐기 + 센서잡음(std 0.02)을 더해 진단.
> PythonFMU 바이너리의 GLIBCXX_3.4.30 요구는 `fmu_source.py`가 시스템 libstdc++를
> ctypes로 전역 프리로드해 자동 해결(LD_PRELOAD 불필요). OpenModelica omc 미설치 환경이라
> `.mo`는 미검증(설치 시 동일 FMU 생성). fmpy 설치가 numpy를 2.x로 올리므로 **numpy==1.26.4 재고정 필수**.

> 합성 데이터(RF 99.6% / CNN 98.9%)는 분리도가 높아 정확도 과대 — 파이프라인 검증용.
> **CWRU 실데이터**가 진짜 지표: RF 94.3%(BPFO↔BSF 혼동), CNN 100%. CWRU는 fs=48kHz·
> win=12000(0.25s); 합성은 fs=12kHz·1s 라 도메인이 달라 모델/아티팩트를 분리(`_cwru`)함.

### CWRU 실데이터 파이프라인 실행
```bash
./scripts/run_mvp.sh cwru-prep      # data/raw/cwru/*.mat → data/cwru/
./scripts/run_mvp.sh cwru-train     # rf_cwru.joblib + cnn_cwru.pt
./scripts/run_mvp.sh cwru cnn       # 실데이터 replay 대시보드 → localhost:8000
```

### 3단계 — 통합 플랫폼 + LLM 설명 (차별화)
- [ ] OpenTwins (Eclipse Ditto + Hono) 통합 검토 — `ertis-research/OpenTwins`
- [ ] Grafana 알람 + PHM 결과를 LLM이 자연어로 진단 설명 (RAG/LLM 자산 활용)

## 기술 스택 (오픈소스)

| 역할 | 도구 | 비고 |
|------|------|------|
| 물리 시뮬레이션 | **OpenModelica + OMPython** | Ansys Twin Builder / Simulink 대안 |
| 모델 교환 표준 | **FMI/FMU + PythonFMU / fmpy** | 무료 표준, Python 로직 co-sim FMU 패키징 |
| 통합 DT 플랫폼 | **OpenTwins** (Ditto+Hono) | Kafka·Telegraf·InfluxDB·Grafana·FMI·ML 일괄 제공 |
| 스트리밍 | **paho-mqtt** (→ Kafka 확장) | |
| 시계열 DB | **InfluxDB / TimescaleDB** | |
| 대시보드 | **Grafana** + **FastAPI(WebSocket)** | Grafana Live + MQTT 실시간 지원 |
| ML | **PyTorch 2.8 (cu128)** | 기존 PHM 모델 재사용 |

## 환경

```bash
conda activate py311_pt
# 이미 설치됨: torch(cu128), fastapi, uvicorn, websockets, paho-mqtt, scipy, sklearn, plotly, streamlit
# 단계별 추가 설치는 requirements.txt 참조
```

## 참고 자료 (기술검토 출처)

- 하이브리드 DT 아키텍처: arXiv:2206.10462
- 물리모델 레이어 (lumped/FEM/phenomenological): MSSP 2025 (S0888327025004716)
- OpenModelica 5-DoF 베어링 + OMPython: MDPI Electronics 11(4):622
- FMI/PythonFMU: DNV technologyinsights
- 합성 데이터 증강 96.5%→99.8%: MDPI Sensors 2023 (PMC10256063)
- OpenTwins: github.com/ertis-research/OpenTwins, Wiley SPE 10.1002/spe.3322
- 예제 레포: ahmd-mohsin/DTIC-Digital-Twin-Induction-Motor, sonic160/digital_twin_robot,
  Javihaus/Digital-Twin-in-python, TouradBaba/sensors_data_streaming

## 디렉토리 구조

```
physics_model/   OpenModelica 모델, FMU export 코드
simulation/      시뮬레이션 실행 / 신호 생성
phm_models/      기존 PHM 진단·RUL 모델 (PyTorch)
streaming/       MQTT publisher/subscriber, InfluxDB 적재
dashboard/       Grafana 설정, FastAPI WebSocket 서버
data/raw|synthetic/   실데이터 / 합성데이터
notebooks/       탐색·실험
configs/         설정 파일
scripts/         유틸 스크립트
```
