"""시뮬레이터 텔레메트리를 MQTT로 발행한다.

실행: python -m streaming.mqtt_publisher
브로커가 없으면 dashboard.ws_server --standalone 로 인프라 없이 데모 가능.
"""
from __future__ import annotations

import json

import paho.mqtt.client as mqtt

from common.config import load_config
from simulation.simulator import stream


def main() -> None:
    cfg = load_config()
    mq = cfg["mqtt"]

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=mq["client_id"])
    client.connect(mq["host"], mq["port"], keepalive=60)
    client.loop_start()
    print(f"[publisher] connected to {mq['host']}:{mq['port']} topic={mq['topic']}")

    try:
        for payload in stream(cfg, loop=True):
            client.publish(mq["topic"], json.dumps(payload), qos=0)
            mark = "✓" if payload["correct"] else "✗"
            print(f"[publisher] {payload['fault_true']:6s} → {payload['diagnosis']:6s} {mark} "
                  f"conf={payload['confidence']:.2f}")
    except KeyboardInterrupt:
        print("\n[publisher] stopped")
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
