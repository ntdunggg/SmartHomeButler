"""Màn hình luồng (yêu cầu 2): phản hồi lệnh mang đủ các bước câu nói → hiểu câu → quyết định
→ lệnh tới thiết bị → xác nhận → kết quả → trả lời, ở cả bus trong tiến trình và MQTT."""
from __future__ import annotations

import asyncio

from src.devicesim.node import SimulatorNode
from src.iot import factory
from src.iot import mqtt_protocol as proto
from src.iot.mqtt_device_bus import MqttDeviceBus
from src.iot.registry import DEMO_DEVICE_SPECS

ORDER = ["utterance", "understanding", "decision", "device_command", "device_ack", "result", "reply"]


async def _command(client, headers, message):
    resp = await client.post("/api/v1/agent/command", headers=headers, json={"message": message})
    assert resp.status_code == 200, resp.text
    return resp.json()


async def test_flow_in_process_has_every_stage_in_order(client, login):
    bo = await login("bo")
    body = await _command(client, bo, "Bật đèn chùm phòng khách.")
    stages = [s["stage"] for s in body["flow"]]
    assert [st for st in ORDER if st in stages] == ORDER
    assert stages.index("decision") < stages.index("device_command") < stages.index("device_ack") < stages.index("result")
    command = next(s for s in body["flow"] if s["stage"] == "device_command")
    assert command["transport"] == "in_process" and command["device_slug"] == "den_chum_phong_khach"


async def test_flow_over_mqtt_shows_topic_payload_and_request_id(client, login):
    broker = proto.InProcessBroker()
    SimulatorNode(1, DEMO_DEVICE_SPECS).start(broker.client())
    bus = MqttDeviceBus(transport_factory=broker.client, timeout=0.5)
    await bus.start()
    for _ in range(5):
        await asyncio.sleep(0)
    factory.set_bus(bus)
    bo = await login("bo")
    body = await _command(client, bo, "Đặt đèn chùm phòng khách 40%.")
    command = next(s for s in body["flow"] if s["stage"] == "device_command")
    ack = next(s for s in body["flow"] if s["stage"] == "device_ack")
    assert command["transport"] == "mqtt" and command["topic"] == "home/1/den_chum_phong_khach/set"
    assert command["payload"]["request_id"] == ack["payload"]["request_id"] == ack["request_id"]
    assert ack["ok"] is True and ack["payload"]["state"]["brightness"] == 40 and "latency_ms" in ack
    await bus.stop()


async def test_flow_without_device_action_still_explains(client, login):
    bo = await login("bo")
    body = await _command(client, bo, "Mười phút nữa tắt đèn chùm phòng khách.")
    stages = [s["stage"] for s in body["flow"]]
    assert stages[0] == "utterance" and stages[-1] == "reply" and "device_command" not in stages
