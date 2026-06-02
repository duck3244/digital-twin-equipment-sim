"""웹앱 백엔드 — FastAPI REST 제어 + WebSocket 스트림 (단일 사용자 MVP).

기존 CLI 고정 실행(dashboard/ws_server.py)을 런타임 제어형으로 리팩터:
  - GET  /api/health            상태
  - GET  /api/options           선택 가능한 source/scenario/model + 현재값
  - POST /api/control           {source, scenario, model} 적용 → 스트림 교체
  - WS   /ws                    텔레메트리 payload 브로드캐스트
  - /                           (프로덕션) frontend/dist 정적 서빙

실행: uvicorn api.server:app --reload   (개발, 프런트는 Vite :5173에서 proxy)
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from common.config import load_config

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT.parent / "frontend" / "dist"

SOURCES = ["sim", "cwru", "fmu"]
SCENARIOS = ["cycle", "degradation"]
MODELS = ["envelope", "rf", "cnn"]


def _resolve_model(source: str, scenario: str, model: str) -> str:
    """소스/시나리오별 합리적 모델 기본값 보정."""
    if scenario == "degradation":
        return model if model in MODELS else "envelope"
    if source == "cwru":
        return "cnn" if model not in ("rf", "cnn") else model  # CWRU는 재학습 모델
    return model if model in MODELS else "envelope"


def build_generator(source: str, scenario: str, model: str):
    """제어값에 맞는 payload 제너레이터 생성 (interval=0, sleep은 producer가 담당)."""
    cfg = load_config()
    fast = {**cfg, "simulation": {**cfg["simulation"], "interval_sec": 0}}
    if scenario == "degradation":
        from simulation.degradation import stream_degradation
        return stream_degradation(fast, model=model, loop=True), cfg["simulation"]["interval_sec"]
    if source == "cwru":
        from simulation.cwru_replay import stream_cwru
        return stream_cwru(fast, model=model, loop=True), cfg["simulation"]["interval_sec"]
    if source == "fmu":
        # 웹은 FMU 캐시 replay 사용 (uvicorn 워커스레드에서 PythonFMU 직접 실행은 segfault)
        from simulation.fmu_replay import stream_fmu_replay
        return stream_fmu_replay(fast, model=model, loop=True), cfg["simulation"]["interval_sec"]
    from simulation.simulator import stream
    return stream(fast, loop=True, model=model), cfg["simulation"]["interval_sec"]


class ProducerManager:
    """현재 제어값으로 제너레이터를 돌려 모든 WS 클라이언트에 브로드캐스트."""

    def __init__(self):
        self.clients: set[WebSocket] = set()
        self.source = "sim"
        self.scenario = "cycle"
        self.model = "envelope"
        self.running = True
        self._task: asyncio.Task | None = None

    @property
    def control(self) -> dict:
        return {"source": self.source, "scenario": self.scenario,
                "model": self.model, "running": self.running}

    async def broadcast(self, payload: dict) -> None:
        msg = json.dumps(payload)
        for ws in list(self.clients):
            try:
                await ws.send_text(msg)
            except Exception:
                self.clients.discard(ws)

    async def _run(self, gen, interval: float) -> None:
        try:
            while True:
                payload = await asyncio.to_thread(next, gen)
                await self.broadcast(payload)
                if interval > 0:
                    await asyncio.sleep(interval)
        except asyncio.CancelledError:
            pass
        except Exception as e:  # 제너레이터 오류는 클라이언트에 통지
            await self.broadcast({"error": f"{type(e).__name__}: {e}"})

    async def start(self) -> None:
        await self.stop()
        if not self.running:
            return  # 정지 상태면 스트림을 띄우지 않음
        gen, interval = await asyncio.to_thread(
            build_generator, self.source, self.scenario, self.model)
        self._task = asyncio.create_task(self._run(gen, interval))

    async def stop(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._task = None

    async def set_control(self, source: str, scenario: str, model: str) -> dict:
        self.source = source if source in SOURCES else self.source
        self.scenario = scenario if scenario in SCENARIOS else self.scenario
        self.model = _resolve_model(self.source, self.scenario, model)
        self.running = True  # 적용 시 자동 시작
        await self.start()
        await self.broadcast({"meta": "control", "control": self.control})
        return self.control

    async def set_running(self, running: bool) -> dict:
        """스트림 시작/정지 토글."""
        self.running = bool(running)
        if self.running:
            await self.start()
        else:
            await self.stop()
        await self.broadcast({"meta": "control", "control": self.control})
        return self.control


manager = ProducerManager()
app = FastAPI(title="Digital Twin API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"], allow_headers=["*"],
)


class Control(BaseModel):
    source: str = "sim"
    scenario: str = "cycle"
    model: str = "envelope"


@app.get("/api/health")
async def health() -> dict:
    return {"status": "ok", "clients": len(manager.clients), "control": manager.control}


@app.get("/api/options")
async def options() -> dict:
    return {"sources": SOURCES, "scenarios": SCENARIOS, "models": MODELS,
            "current": manager.control}


@app.post("/api/control")
async def control(c: Control) -> dict:
    applied = await manager.set_control(c.source, c.scenario, c.model)
    return {"applied": applied}


class Toggle(BaseModel):
    running: bool


@app.post("/api/toggle")
async def toggle(t: Toggle) -> dict:
    applied = await manager.set_running(t.running)
    return {"applied": applied}


@app.on_event("startup")
async def _startup() -> None:
    await manager.start()


@app.on_event("shutdown")
async def _shutdown() -> None:
    await manager.stop()


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket) -> None:
    await ws.accept()
    manager.clients.add(ws)
    try:
        await ws.send_text(json.dumps({"meta": "connected", "control": manager.control}))
        while True:
            await ws.receive_text()  # keepalive
    except WebSocketDisconnect:
        pass
    finally:
        manager.clients.discard(ws)


# 프로덕션: 빌드된 프런트 서빙 (개발 시 dist 없으면 스킵)
if DIST.exists():
    app.mount("/", StaticFiles(directory=str(DIST), html=True), name="frontend")
