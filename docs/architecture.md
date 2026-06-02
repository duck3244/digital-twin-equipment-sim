# 아키텍처 — Digital Twin 설비 시뮬레이션

회전체/베어링 디지털 트윈 모노레포의 시스템 아키텍처 문서. 물리 시뮬레이션 →
진단 → 잔존수명(RUL) → 도메인 적응 → 실시간 웹 대시보드까지의 전체 구성을 정리한다.

> UML 다이어그램(컴포넌트/시퀀스/클래스/상태)은 [uml.md](./uml.md) 참조.

---

## 1. 개요

본 프로젝트는 **물리 기반(physics-based)** 레이어와 **데이터 기반(data-driven)**
레이어를 결합한 하이브리드 Digital Twin이다.

- **물리 레이어** — 베어링 회전체의 진동 신호를 합성(phenomenological)하거나
  FMU(FMI 2.0 Co-Simulation) 물리모델로 생성.
- **데이터 레이어** — 기존 PHM 진단/RUL 자산(엔벨로프 규칙, RandomForest, 1D-CNN)을
  재사용해 고장 유형 진단 및 잔존수명 추정.
- **실시간 레이어** — 두 경로 중 하나로 텔레메트리를 흘려보냄:
  1. MQTT → InfluxDB → Grafana (역사적 시계열)
  2. FastAPI WebSocket → React 웹 대시보드 (실시간 단일 사용자 MVP)

핵심 설계 원칙은 **단일 텔레메트리 페이로드 계약**이다. 모든 데이터 소스(합성/CWRU
실데이터/FMU)가 동일한 JSON 페이로드 구조를 생산하므로, 다운스트림(진단/대시보드/
프런트엔드)은 소스를 구분하지 않고 동일하게 처리한다.

---

## 2. 모노레포 구조

```
digital-twin-equipment-sim/
├── backend/                FastAPI + 디지털트윈 파이프라인 (Python, conda env: py311_pt)
│   ├── common/             설정 로더, CWRU .mat I/O
│   ├── physics_model/      합성 신호 모델 + FMU(Modelica/PythonFMU) export
│   ├── simulation/         스트림 제너레이터(sim/cwru/fmu/degradation)
│   ├── phm_models/          특징추출·진단기·RUL·CNN·도메인적응 + 학습 스크립트
│   ├── streaming/          MQTT publisher / MQTT→InfluxDB 적재
│   ├── dashboard/          standalone FastAPI WebSocket 서버 (CLI)
│   ├── api/                런타임 제어형 REST + WS 서버 (웹앱 백엔드)
│   ├── scripts/            run_mvp.sh + 데이터셋/캐시 준비 스크립트
│   ├── configs/            config.yaml (전 파이프라인 설정 단일 출처)
│   └── data/               raw(cwru .mat) / synthetic / cwru / cwru12k / fmu
└── frontend/               React 18 + Vite 6 + Tailwind v3 (Node 18 고정)
    └── src/                App, useTwinSocket 훅, api client, 컴포넌트
```

---

## 3. 레이어별 책임

### 3.1 설정 & 데이터 로딩 (`common/`)

| 모듈 | 책임 |
|------|------|
| `config.py` | `load_config()` — `configs/config.yaml` 로드. 전 스택의 단일 설정 출처. |
| `cwru_io.py` | CWRU 48kHz SKF 6205 .mat 파싱. 파일명→고장클래스 매핑, DE 가속도 신호 추출, RPM 추출, 클래스 밸런싱 윈도우 생성(`load_windows`). |

`config.yaml` 주요 키: `bearing`(기하), `signal`(fs/window/resonance/SNR),
`simulation`(고장·심각도 스케줄), `diagnosis`(밴드 허용오차·임계값),
`rul`(Wiener 파라미터), `fmu`(경로·워밍업·센서잡음), `mqtt`(브로커·토픽).

### 3.2 물리 모델 (`physics_model/`)

| 모듈 | 책임 |
|------|------|
| `bearing_signal.py` | 현상학적 신호 합성. `characteristic_freqs(geo, rpm)` → {fr, BPFO, BPFI, BSF, FTF}, `synth_signal(...)` → 로터 하모닉 + 고장 특성주파수 충격열 + 잡음. |
| `fmu/BearingRotor.mo` | Modelica 모델 (FMI 2.0). `m·ẍ + c·ẋ + k·x = F_불평형 + F_충격`. omc 설치 시 빌드. |
| `fmu/bearing_rotor_slave.py` | PythonFMU 기반 자족형 FMI 2.0 슬레이브. `do_step()`에서 ODE 적분, 가속도 출력. |

> 합성 신호와 FMU 모델은 동일한 베어링 물리(공진 k=(2π·3kHz)², 특성주파수 충격)를
> 다른 구현으로 표현. 둘 다 `(L,)` 1D 신호를 생산해 동일 진단 파이프라인에 투입.

### 3.3 시뮬레이션 / 데이터 소스 (`simulation/`)

모두 **Python 제너레이터**로 텔레메트리 페이로드를 lazy하게 yield한다.

| 모듈 | 소스 | 설명 |
|------|------|------|
| `simulator.py` | `sim` | 합성 신호 스트림. `build_payload()`가 페이로드 계약의 정본. |
| `cwru_replay.py` | `cwru` | `data/cwru/signals.npz`(48kHz 실데이터) replay. `_cwru` 태그 모델 사용. |
| `fmu_source.py` | `fmu` | 라이브 FMU(fmpy) 실시간 구동. CLI(standalone)에서 사용. |
| `fmu_replay.py` | `fmu` | 사전 캐시된 FMU 출력(`data/fmu/signals.npz`) replay. **웹 백엔드 전용**(uvicorn 워커스레드에서 PythonFMU 직접실행은 segfault → 캐시 우회). |
| `degradation.py` | `degradation` | run-to-failure 열화 시나리오. 심각도 점증 + Wiener RUL 추정 → 페이로드에 `unit/severity/rul` 추가. |

### 3.4 PHM 모델 (`phm_models/`)

| 모듈 | 책임 |
|------|------|
| `features.py` | 시간영역 특징(rms/peak/kurtosis/crest 등 8종) + 엔벨로프 특징(Hilbert→FFT, `env_<fault>` 에너지·비율). |
| `diagnoser.py` | `predict(x)→{label, scores, confidence}` 인터페이스. **EnvelopeDiagnoser**(규칙기반, 무학습), **SklearnDiagnoser**(RF), **TorchCNNDiagnoser**(1D-CNN). `build_diagnoser()` 팩토리. |
| `cnn.py` | `BearingCNN` — 3×Conv1d+BN+Pool → Dropout → Linear. z-score 정규화. |
| `rul.py` | `WienerRUL` — EWMA 평활 HI, 국소 드리프트 추정, Wiener 최초도달시간으로 RUL + 90% 신뢰구간. |
| `labels.py` | `CLASSES = [normal, BPFO, BPFI, BSF]` + 인덱스 매핑. |
| `dann.py` | Domain-Adversarial NN (gradient reversal). 원신호 sim→real 적응. |
| `da_features.py` | 특징공간 도메인 적응 — 도메인별 표준화 + CORAL. |
| `train_sklearn.py` / `train_cnn.py` / `train_dann.py` | 각 모델 학습 → `artifacts/*`. `--data {synthetic\|cwru}`, `--tag _cwru`로 도메인 분리. |

### 3.5 스트리밍 인프라 (`streaming/`)

| 모듈 | 책임 |
|------|------|
| `mqtt_publisher.py` | 시뮬레이터 페이로드를 MQTT 브로커(`dt/bearing/telemetry`)로 발행. |
| `mqtt_to_influx.py` | MQTT 구독 → InfluxDB 적재. tags{fault_true, diagnosis}, fields{correct, confidence, features, scores}. |

### 3.6 대시보드 / 웹 서버

| 모듈 | 책임 |
|------|------|
| `dashboard/ws_server.py` | **CLI standalone 서버**. `--source/--scenario/--model` 고정 실행, 내부 제너레이터(또는 MQTT 구독) → WS 브로드캐스트 + 정적 HTML. `run_mvp.sh demo/cwru/fmu/rul`이 사용. |
| `api/server.py` | **런타임 제어형 웹앱 백엔드**. `ProducerManager`가 제너레이터 수명 관리, 다중 WS 클라이언트 브로드캐스트. REST로 소스/시나리오/모델 교체·정지. CORS(:5173), 프로덕션 시 `frontend/dist` 서빙. |

`api/server.py` 엔드포인트:

| 메서드 | 경로 | 설명 |
|--------|------|------|
| GET | `/api/health` | 상태·클라이언트 수·현재 제어값 |
| GET | `/api/options` | 선택 가능 sources/scenarios/models + 현재값 |
| POST | `/api/control` | `{source, scenario, model}` 적용 → 스트림 교체 |
| POST | `/api/toggle` | `{running}` 시작/정지 |
| WS | `/ws` | 텔레메트리 브로드캐스트 (첫 메시지 `{meta, control}`) |

### 3.7 프런트엔드 (`frontend/src/`)

| 모듈 | 책임 |
|------|------|
| `types.ts` | 백엔드 WS 페이로드 계약과 1:1 TypeScript 타입 (`TwinPayload`, `RulInfo`, `Control`, `Options`). |
| `hooks/useTwinSocket.ts` | `ws://host/ws` 연결·자동재접속. 페이로드 파싱, 누적정확도(`acc`), HI 이력(`hiHistory`, unit 변경 시 리셋) 추적. |
| `api/client.ts` | `getOptions()` / `postControl()` / `postToggle()` REST 호출. |
| `App.tsx` | 루트 레이아웃. 옵션 fetch → 헤더·제어판·3열 레이아웃(차트 / 진단·RUL·특성주파수). |
| `components/SourceControls.tsx` | 재생/정지, source·scenario·model 드롭다운, Apply. |
| `components/Charts.tsx` | 파형·점수막대·RUL 차트(Recharts). |
| `components/DiagnosisCard.tsx` | 진단 라벨·정오·신뢰도·특징표·누적정확도. |
| `components/RulPanel.tsx` | RUL 값·90% 구간·unit/step/severity·헬스바 (degradation 전용). |
| `components/StatusBar.tsx` | 연결/실행 상태·현재 제어값. |

---

## 4. 텔레메트리 페이로드 계약

모든 데이터 소스가 생산하고 프런트엔드가 소비하는 핵심 JSON. `simulator.build_payload()`가
정본이며 `frontend/src/types.ts`의 `TwinPayload`와 1:1 대응한다.

```jsonc
{
  "ts": 1717250123.456,        // Unix timestamp
  "source": "sim",             // sim | cwru | fmu | degradation
  "rpm": 1797.0,
  "fs": 12000,                 // sim/fmu=12000, cwru=48000
  "fault_true": "BPFO",        // 정답 라벨 (normal|BPFO|BPFI|BSF)
  "diagnosis": "BPFO",         // 예측 라벨
  "correct": true,
  "confidence": 0.95,
  "scores": { "BPFO": 0.91, "BPFI": 0.05, "BSF": 0.02 },
  "features": {                // 시간영역 8종 + 엔벨로프
    "rms": 0.52, "peak": 1.23, "kurtosis": 3.46, "crest_factor": 2.36,
    "impulse_factor": 2.34, "env_BPFO": 0.23, "env_BPFO_ratio": 4.5
  },
  "char_freqs": { "fr": 29.95, "BPFO": 118.6, "BPFI": 237.2, "BSF": 39.8, "FTF": 14.98 },
  "waveform": [0.001, -0.002],  // 시각화용 다운샘플 400포인트

  // ── degradation 시나리오에서만 존재 ──
  "unit": 1,
  "unit_step": 23,
  "severity": 0.456,
  "rul": {
    "hi": 0.0234, "hi_threshold": 0.045, "health": 0.48,
    "drift": 0.00134, "rul": 15.3, "rul_lower": 12.1, "rul_upper": 18.5,
    "failed": false, "fail_step": 38.3
  }
}
```

WS 제어 메시지: `{ "meta": "connected|control", "control": {...} }`,
오류: `{ "error": "..." }`.

---

## 5. 데이터 흐름

```
[설정] config.yaml
   │
   ▼
[물리/소스]  synth_signal()  │  CWRU .npz  │  FMU(fmpy/cache)
   │  (L,) 1D 신호 ──────────┴─────────────┘
   ▼
[페이로드 enrichment]  build_payload()
   ├─ features.extract()        → features
   ├─ characteristic_freqs()    → char_freqs
   ├─ diagnoser.predict()       → diagnosis / scores / confidence
   └─ downsample                → waveform(400)
   │  (degradation: + WienerRUL.update(hi) → rul, unit, severity)
   ▼  TwinPayload(JSON)
   │
   ├──[MQTT 경로]── mqtt_publisher → broker → mqtt_to_influx → InfluxDB → Grafana
   │
   └──[WS 경로]──── ws_server / api.server (broadcast)
                          │  WebSocket /ws
                          ▼
                   useTwinSocket (parse, acc, hiHistory)
                          ▼
                   App.tsx → Charts / DiagnosisCard / RulPanel / StatusBar
                          ▲
                   SourceControls ── POST /api/control, /api/toggle ──┘
```

---

## 6. 실행 모드 (`scripts/run_mvp.sh`)

| 명령 | 동작 |
|------|------|
| `demo [model]` | 인프라 없이 standalone 합성 대시보드 → :8000 |
| `cwru [model]` | CWRU 실데이터 replay 대시보드 |
| `fmu [model]` | 라이브 FMU 물리모델 대시보드 |
| `rul` | 열화(run-to-failure) + RUL 예측 대시보드 |
| `api` | 웹앱 백엔드 (REST 제어 + WS) → :8000, 프런트 :5173 proxy |
| `dataset / train` | 합성 데이터셋 생성 / RF·CNN 학습 |
| `cwru-prep / cwru-train` | CWRU .mat → 윈도우·특징 / 재학습(`_cwru`) |
| `fmu-build / fmu-cache` | FMU 빌드 / 웹용 출력 캐시 |
| `da-prep / da` | CWRU 48k→12k 다운샘플 / DANN + 특징공간 DA |
| `infra / publisher / influx / dashboard` | docker compose(MQTT·InfluxDB·Grafana) / MQTT 발행·적재·구독 |

---

## 7. 핵심 설계 패턴

1. **단일 페이로드 계약** — 모든 소스가 동일 JSON 생산 → 다운스트림 소스 불문 처리.
2. **제너레이터 기반 스트리밍** — lazy·메모리 효율, `interval`로 페이싱.
3. **플러그형 진단기** — envelope/rf/cnn 런타임 교체(`build_diagnoser`).
4. **도메인 분리 아티팩트** — 합성(fs=12k)과 CWRU(fs=48k)는 도메인 시프트가 커서 `_cwru` 태그로 모델·데이터 분리.
5. **3단 확장성** — ① MVP 단일 프로세스 → ② MQTT/InfluxDB/Grafana 분산 → ③ React+FastAPI 웹.
6. **온라인 RUL** — Wiener 드리프트-확산 국소 선형 근사로 비선형 열화 적응 + 신뢰구간.
7. **물리정보 도메인 적응** — 원신호 DANN(음의 전이 관측) vs 특징공간 표준화/CORAL(우세).
```
