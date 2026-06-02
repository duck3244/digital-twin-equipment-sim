"""MQTT 텔레메트리를 구독해 InfluxDB에 적재한다 (Grafana 데이터소스용).

실행: python -m streaming.mqtt_to_influx
사전: docker-compose up -d (InfluxDB) + configs/config.yaml 의 influxdb 토큰/org/bucket 설정.
"""
from __future__ import annotations

import json

import paho.mqtt.client as mqtt
from influxdb_client import InfluxDBClient, Point
from influxdb_client.client.write_api import SYNCHRONOUS

from common.config import load_config


def main() -> None:
    cfg = load_config()
    mq, infl = cfg["mqtt"], cfg["influxdb"]

    influx = InfluxDBClient(url=infl["url"], token=infl["token"], org=infl["org"])
    write_api = influx.write_api(write_options=SYNCHRONOUS)
    print(f"[influx] writing to {infl['url']} bucket={infl['bucket']}")

    def on_connect(client, userdata, flags, reason_code, properties):
        client.subscribe(mq["topic"])
        print(f"[influx] subscribed {mq['topic']} (rc={reason_code})")

    def on_message(client, userdata, msg):
        p = json.loads(msg.payload)
        point = (
            Point("bearing")
            .tag("fault_true", p["fault_true"])
            .tag("diagnosis", p["diagnosis"])
            .field("correct", int(p["correct"]))
            .field("confidence", float(p["confidence"]))
        )
        for k, v in p["features"].items():
            point.field(k, float(v))
        for k, v in p["scores"].items():
            point.field(f"score_{k}", float(v))
        write_api.write(bucket=infl["bucket"], org=infl["org"], record=point)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=mq["client_id"] + "-influx")
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(mq["host"], mq["port"], keepalive=60)
    try:
        client.loop_forever()
    except KeyboardInterrupt:
        print("\n[influx] stopped")
    finally:
        influx.close()


if __name__ == "__main__":
    main()
