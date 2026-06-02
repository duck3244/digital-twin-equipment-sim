# UML 다이어그램 — Digital Twin 설비 시뮬레이션

시스템 구조와 동작을 Mermaid UML로 표현한다. (GitHub·대부분의 마크다운 뷰어에서
Mermaid가 자동 렌더링됨.) 서술형 아키텍처는 [architecture.md](./architecture.md) 참조.

---

## 1. 컴포넌트 다이어그램 (전체 시스템)

```mermaid
flowchart TB
    subgraph CONFIG["설정"]
        CFG["config.yaml<br/>(load_config)"]
    end

    subgraph PHYS["물리 모델 physics_model/"]
        SYN["bearing_signal<br/>synth_signal()"]
        FMU["BearingRotor.fmu<br/>(Modelica / PythonFMU)"]
    end

    subgraph SRC["데이터 소스 simulation/"]
        SIM["simulator.stream<br/>(sim)"]
        DEG["degradation<br/>(degradation)"]
        CW["cwru_replay<br/>(cwru)"]
        FR["fmu_replay / fmu_source<br/>(fmu)"]
    end

    subgraph PHM["PHM phm_models/"]
        FEAT["features<br/>extract()"]
        DIAG["diagnoser<br/>envelope / rf / cnn"]
        RUL["WienerRUL"]
        ART[("artifacts/<br/>rf·cnn·dann·da")]
    end

    subgraph DATA["데이터 data/"]
        NPZ[("synthetic / cwru<br/>/ cwru12k / fmu .npz")]
    end

    subgraph SERVE["서빙"]
        WSS["dashboard.ws_server<br/>(CLI standalone)"]
        API["api.server<br/>(REST + WS, ProducerManager)"]
        MQ["mqtt_publisher"]
        INF["mqtt_to_influx"]
    end

    subgraph INFRA["인프라 (docker)"]
        BROKER["MQTT broker"]
        IDB[("InfluxDB")]
        GRAF["Grafana"]
    end

    subgraph FE["프런트엔드 frontend/"]
        HOOK["useTwinSocket"]
        APP["App.tsx"]
        COMP["Charts / DiagnosisCard<br/>/ RulPanel / StatusBar / SourceControls"]
    end

    CFG --> SIM & DEG & CW & FR
    SYN --> SIM & DEG
    FMU --> FR
    NPZ --> CW & FR

    SIM & DEG & CW & FR --> FEAT --> DIAG
    ART --> DIAG
    DEG --> RUL

    SIM & DEG & CW & FR -->|TwinPayload| WSS
    SIM & DEG & CW & FR -->|TwinPayload| API
    SIM -->|TwinPayload| MQ

    MQ --> BROKER --> INF --> IDB --> GRAF

    API -->|WS /ws| HOOK
    WSS -->|WS /ws| HOOK
    HOOK --> APP --> COMP
    COMP -->|POST /api/control,/toggle| API
```

---

## 2. 시퀀스 다이어그램 — 실시간 텔레메트리 (웹앱 경로)

```mermaid
sequenceDiagram
    actor User
    participant FE as Frontend (App/useTwinSocket)
    participant API as api.server
    participant PM as ProducerManager
    participant GEN as Source Generator
    participant DG as Diagnoser

    User->>FE: 페이지 로드
    FE->>API: GET /api/options
    API-->>FE: {sources, scenarios, models, current}
    FE->>API: WS connect /ws
    API-->>FE: {meta:"connected", control}

    Note over API,PM: startup → manager.start()
    PM->>GEN: build_generator(source, scenario, model)

    loop interval 마다
        PM->>GEN: next(gen)
        GEN->>GEN: synth/replay 신호 → features 추출
        GEN->>DG: predict(x)
        DG-->>GEN: {label, scores, confidence}
        GEN-->>PM: TwinPayload
        PM-->>FE: broadcast(TwinPayload)
        FE->>FE: acc·hiHistory 갱신 → 차트/카드 렌더
    end

    User->>FE: source/model 변경 후 Apply
    FE->>API: POST /api/control {source, scenario, model}
    API->>PM: set_control(...)
    PM->>GEN: stop() → start() 재생성
    PM-->>FE: broadcast({meta:"control", control})
```

---

## 3. 시퀀스 다이어그램 — RUL 열화 시나리오

```mermaid
sequenceDiagram
    participant DEG as degradation.stream_degradation
    participant SYN as synth_signal
    participant FEAT as features
    participant RUL as WienerRUL
    participant OUT as WS broadcast

    Note over DEG: 새 unit 시작 → WienerRUL 리셋
    loop unit 내 step
        DEG->>DEG: severity = sev_start + rate·step + noise
        DEG->>SYN: synth_signal(fault, severity)
        SYN-->>DEG: 신호 x
        DEG->>FEAT: envelope_features(x)
        FEAT-->>DEG: HI = env_<fault>
        DEG->>RUL: update(HI)
        RUL->>RUL: EWMA 평활 → 드리프트 추정 → 최초도달시간
        RUL-->>DEG: {hi, health, rul, rul_lower/upper, failed, fail_step}
        DEG-->>OUT: TwinPayload + {unit, severity, rul}
        alt hi >= threshold (failed)
            DEG->>DEG: 다음 unit으로 리셋
        end
    end
```

---

## 4. 클래스 다이어그램 — 진단기 & RUL

```mermaid
classDiagram
    class Diagnoser {
        <<interface>>
        +predict(x) dict
    }
    class EnvelopeDiagnoser {
        -char_freqs
        -threshold
        +predict(x) dict
    }
    class SklearnDiagnoser {
        -model
        -feature_order
        -classes
        +predict(x) dict
    }
    class TorchCNNDiagnoser {
        -net : BearingCNN
        -classes
        +predict(x) dict
    }
    Diagnoser <|.. EnvelopeDiagnoser
    Diagnoser <|.. SklearnDiagnoser
    Diagnoser <|.. TorchCNNDiagnoser

    class BearingCNN {
        +conv1, conv2, conv3
        +fc
        +forward(x)
    }
    TorchCNNDiagnoser --> BearingCNN

    class WienerRUL {
        -threshold
        -ewma, window, z
        -hi_smooth
        +update(hi) dict
    }

    class build_diagnoser {
        <<factory>>
        +kind: envelope|rf|cnn
        +tag: ""|_cwru
    }
    build_diagnoser ..> Diagnoser : creates
```

---

## 5. 클래스 다이어그램 — 웹 백엔드 (ProducerManager)

```mermaid
classDiagram
    class ProducerManager {
        +clients: set~WebSocket~
        +source: str
        +scenario: str
        +model: str
        +running: bool
        -_task: Task
        +control dict
        +broadcast(payload)
        +start()
        +stop()
        +set_control(source, scenario, model)
        +set_running(running)
    }
    class FastAPI_app {
        +GET /api/health
        +GET /api/options
        +POST /api/control
        +POST /api/toggle
        +WS /ws
    }
    class build_generator {
        <<factory>>
        +returns (generator, interval)
    }
    class SourceGenerators {
        <<simulation>>
        stream
        stream_cwru
        stream_fmu_replay
        stream_degradation
    }
    FastAPI_app --> ProducerManager : manager
    ProducerManager ..> build_generator : start()
    build_generator ..> SourceGenerators : creates
```

---

## 6. 데이터 모델 — TwinPayload

```mermaid
classDiagram
    class TwinPayload {
        +ts: float
        +source: str
        +rpm: float
        +fs: int
        +fault_true: str
        +diagnosis: str
        +correct: bool
        +confidence: float
        +scores: Map~str,float~
        +features: Map~str,float~
        +char_freqs: Map~str,float~
        +waveform: float[400]
        +unit?: int
        +unit_step?: int
        +severity?: float
        +rul?: RulInfo
    }
    class RulInfo {
        +hi: float
        +hi_threshold: float
        +health: float
        +drift: float
        +rul: float
        +rul_lower: float
        +rul_upper: float
        +failed: bool
        +fail_step: float
    }
    TwinPayload --> "0..1" RulInfo : degradation 시나리오
```

---

## 7. 상태 다이어그램 — 스트림 제어 (ProducerManager)

```mermaid
stateDiagram-v2
    [*] --> Running : startup
    Running --> Stopped : POST /api/toggle running=false
    Stopped --> Running : POST /api/toggle running=true
    Running --> Running : POST /api/control (stop 후 재생성 start)
    Stopped --> Running : POST /api/control (running=true 자동)
    Running --> [*] : shutdown
    Stopped --> [*] : shutdown
```

---

## 8. 상태 다이어그램 — RUL 유닛 수명주기

```mermaid
stateDiagram-v2
    [*] --> Healthy : 새 unit (RUL 리셋)
    Healthy --> Degrading : severity 점증, HI 상승
    Degrading --> Degrading : update(HI) → RUL 추정
    Degrading --> Failed : HI >= threshold
    Failed --> Healthy : 다음 unit으로 리셋
```
