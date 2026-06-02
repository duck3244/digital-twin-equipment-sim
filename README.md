# Digital Twin 설비 시뮬레이션 (모노레포)

회전체/베어링 디지털 트윈 — 물리 시뮬레이션 + 진단 + 잔존수명(RUL) + 도메인 적응 +
실시간 웹 대시보드. (추천 가이드 #14)

![실시간 대시보드 데모](demo.png)

> 위 화면: **CWRU 실데이터 · 열화(degradation) 시나리오 · RandomForest 진단** 구성의
> 실시간 모니터링. 진동 파형·엔벨로프 고장 스코어·건강지표(HI) 열화곡선 + RUL 예측선을
> 좌측에, 진단 결과(BPFO, 신뢰도 99%)·시간영역 특징·누적 정확도·Wiener RUL(=127 스텝,
> 90% 구간)·특성주파수를 우측에 표출. 상단에서 데이터소스/시나리오/진단모델을 실시간 교체.

## 구조

```
backend/    FastAPI 웹 백엔드 + 디지털트윈 파이프라인 (Python, conda env: py311_pt)
            물리모델(합성/FMU)·진단(envelope/RF/CNN)·CWRU 실데이터·RUL·도메인적응
            → 상세: backend/README.md
frontend/   React 18 + Vite 6 + Tailwind v3 웹앱 (Node 18 고정)
            실시간 차트·진단·RUL·소스 제어 대시보드 (위 데모 화면)
docs/       아키텍처(architecture.md) · UML(uml.md) · 프런트 기술검토
```

## 빠른 시작

### 웹앱 (REST 제어 + 실시간 차트, 권장)

```bash
# 1) 백엔드: FastAPI(REST + WebSocket) → http://localhost:8000
conda activate py311_pt
cd backend
./scripts/run_mvp.sh api

# 2) 프런트엔드 (개발 서버, :8000으로 proxy)
cd frontend
npm install
npm run dev          # → http://localhost:5173
```

화면 상단 드롭다운에서 **데이터소스**(sim/cwru/fmu) · **시나리오**(cycle/degradation) ·
**진단모델**(envelope/rf/cnn)을 골라 **적용**하면 스트림이 실시간 교체된다.
프로덕션은 `npm run build` 후 `backend`가 `frontend/dist`를 정적 서빙한다.

### CLI standalone 대시보드 (인프라·프런트 빌드 불필요)

```bash
cd backend
./scripts/run_mvp.sh demo          # 합성 신호 실시간 대시보드 → localhost:8000
./scripts/run_mvp.sh rul           # 열화 + RUL 예측 (위 데모와 동일 구성)
./scripts/run_mvp.sh cwru cnn      # CWRU 실데이터 replay
./scripts/run_mvp.sh fmu           # FMU 물리모델 구동
./scripts/run_mvp.sh da            # sim→real 도메인 적응 실험
```

## 대시보드 구성 (데모 화면 설명)

| 영역 | 내용 |
|------|------|
| 상단 바 | 연결/스트리밍 상태, 현재 소스·시나리오·모델, 정지/적용 제어 |
| 진동 파형 | 수신 신호의 다운샘플 파형(400포인트) |
| 엔벨로프 고장 스코어 | BPFO/BPFI/BSF 고장 점수 막대 |
| 건강지표(HI) 열화 + RUL 예측선 | degradation 시나리오의 HI 궤적과 잔존수명 외삽선 |
| 진단 패널 | 예측 고장유형·정오·신뢰도·시간영역 특징(rms/peak/kurtosis/…)·누적 정확도 |
| 잔존수명(Wiener) | RUL 스텝·90% 신뢰구간·유닛/step/severity·잔존 건강 게이지 |
| 특성주파수 | fr / BPFO / BPFI / BSF / FTF |

## 아키텍처 / 문서

- [docs/architecture.md](docs/architecture.md) — 레이어별 책임, 텔레메트리 페이로드 계약, 데이터 흐름
- [docs/uml.md](docs/uml.md) — 컴포넌트/시퀀스/클래스/상태 다이어그램 (Mermaid)
- [backend/README.md](backend/README.md) — 백엔드 단계별 로드맵·실행 상세

> Node 18 고정 → **Vite 6 + Tailwind v3 + React 18** (Vite7/Tailwind4는 Node 20+ 요구로 제외).

## 상태

- **backend** — 로드맵 #14 전 항목 완성(물리/진단/실데이터/RUL/도메인적응/실시간 API).
- **frontend** — React 실시간 대시보드 구현 완료(위 데모 화면). REST 제어 + WebSocket 스트림 연동.
