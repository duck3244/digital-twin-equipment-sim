"""실시간 대시보드 — FastAPI + WebSocket.

두 가지 모드:
  --standalone : 인프라 없이 시뮬레이터를 내부에서 돌려 바로 데모 (기본)
  (기본 MQTT) : MQTT 브로커를 구독해 텔레메트리를 브라우저로 push

실행:
  python -m dashboard.ws_server                 # MQTT 구독 모드
  python -m dashboard.ws_server --standalone    # 인프라 없이 데모
브라우저: http://localhost:8000
"""
from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from common.config import load_config

STATIC_DIR = Path(__file__).parent / "static"

app = FastAPI(title="Digital Twin — Bearing MVP")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

_clients: set[WebSocket] = set()
_config: dict = {}
_standalone: bool = False
_model: str = "envelope"
_source: str = "sim"  # sim | cwru | fmu
_scenario: str = "cycle"  # cycle | degradation


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket) -> None:
    await ws.accept()
    _clients.add(ws)
    try:
        while True:
            await ws.receive_text()  # keepalive (클라이언트는 보내지 않음)
    except WebSocketDisconnect:
        pass
    finally:
        _clients.discard(ws)


async def _broadcast(payload: dict) -> None:
    dead = []
    msg = json.dumps(payload)
    for ws in _clients:
        try:
            await ws.send_text(msg)
        except Exception:
            dead.append(ws)
    for ws in dead:
        _clients.discard(ws)


async def _standalone_producer() -> None:
    """시뮬레이터(sim) 또는 CWRU 실데이터(cwru)를 비동기로 흘려보낸다."""
    interval = _config["simulation"]["interval_sec"]
    fast_cfg = {**_config, "simulation": {**_config["simulation"], "interval_sec": 0}}

    if _scenario == "degradation":
        from simulation.degradation import stream_degradation
        gen = stream_degradation(fast_cfg, model=_model, loop=True)
    elif _source == "cwru":
        from simulation.cwru_replay import stream_cwru
        gen = stream_cwru(fast_cfg, model=_model, loop=True)
    elif _source == "fmu":
        from simulation.fmu_source import stream_fmu
        gen = stream_fmu(fast_cfg, model=_model, loop=True)
    else:
        from simulation.simulator import stream
        gen = stream(fast_cfg, loop=True, model=_model)

    while True:
        payload = await asyncio.to_thread(next, gen)
        await _broadcast(payload)
        await asyncio.sleep(interval)


async def _mqtt_consumer() -> None:
    """MQTT 구독 → 브로드캐스트."""
    import paho.mqtt.client as mqtt

    mq = _config["mqtt"]
    loop = asyncio.get_running_loop()

    def on_connect(client, userdata, flags, rc, properties):
        client.subscribe(mq["topic"])
        print(f"[ws] subscribed {mq['topic']}")

    def on_message(client, userdata, msg):
        payload = json.loads(msg.payload)
        asyncio.run_coroutine_threadsafe(_broadcast(payload), loop)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="dt-ws")
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(mq["host"], mq["port"], keepalive=60)
    client.loop_start()


@app.on_event("startup")
async def _startup() -> None:
    if _standalone:
        print(f"[ws] standalone mode — scenario={_scenario} source={_source} "
              f"model={_model} (인프라 불필요)")
        asyncio.create_task(_standalone_producer())
    else:
        print("[ws] MQTT mode — 브로커 구독")
        await _mqtt_consumer()


def main() -> None:
    global _config, _standalone, _model, _source, _scenario
    parser = argparse.ArgumentParser()
    parser.add_argument("--standalone", action="store_true",
                        help="MQTT 없이 내부 데이터소스로 데모")
    parser.add_argument("--scenario", default="cycle", choices=["cycle", "degradation"],
                        help="cycle=고장모드 순환 / degradation=run-to-failure + RUL 예측")
    parser.add_argument("--source", default="sim", choices=["sim", "cwru", "fmu"],
                        help="sim=파이썬 시뮬레이터 / cwru=CWRU 실데이터 / fmu=FMU 물리모델")
    parser.add_argument("--model", default="envelope", choices=["envelope", "rf", "cnn"],
                        help="진단 모델 (cwru 소스는 _cwru 재학습 모델 사용)")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    _config = load_config()
    _standalone = args.standalone
    _scenario = args.scenario
    _source = args.source
    _model = args.model
    if _source == "cwru" and _model == "envelope" and _scenario != "degradation":
        _model = "cnn"  # CWRU 기본은 재학습 CNN

    import uvicorn
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
