"""ADR-0010: giả lập thiết bị là tiến trình riêng, nói chuyện với backend qua MQTT.

Hai đầu chạy thật (``SimulatorNode`` và ``MqttDeviceBus``) qua broker giả trong tiến trình
(``InProcessBroker``: retained, wildcard, Last Will như Mosquitto). Test cuối dùng Mosquitto
thật và tự bỏ qua khi máy không có."""
from __future__ import annotations

import asyncio
import shutil
import socket
import subprocess
import time

import pytest
from sqlalchemy import select

from src.db.session import session_scope
from src.devicesim.node import SimulatorNode
from src.domain.enums import Capability, DeviceType, RiskLevel
from src.domain.models import Device, Room
from src.iot import factory
from src.iot import mqtt_protocol as proto
from src.iot.mqtt_device_bus import MqttDeviceBus
from src.iot.registry import DEMO_DEVICE_SPECS, DeviceSpec

LIGHT = "den_chum_phong_khach"


def _db_device(slug: str) -> Device | None:
    with session_scope() as s:
        d = s.scalar(select(Device).where(Device.household_id == 1, Device.slug == slug))
        if d is not None:
            s.expunge(d)
        return d


async def _settle() -> None:
    for _ in range(5):
        await asyncio.sleep(0)


@pytest.fixture
async def wired(seeded):
    broker = proto.InProcessBroker()
    node = SimulatorNode(1, DEMO_DEVICE_SPECS)
    sim_client = broker.client(will=(proto.availability_topic(1), "offline"))
    node.start(sim_client)
    bus = MqttDeviceBus(transport_factory=broker.client, timeout=0.5)
    traces: list[dict] = []
    bus.subscribe_trace(traces.append)
    await bus.start()
    await _settle()
    yield broker, node, sim_client, bus, traces
    await bus.stop()


def test_discovery_payload_round_trips_to_a_spec():
    spec = DEMO_DEVICE_SPECS[0]
    payload = proto.discovery_payload(1, spec, spec.initial_state)
    back = proto.spec_from_discovery(spec.slug, payload)
    assert (back.name, back.room, back.device_type, back.capabilities) == (spec.name, spec.room, spec.device_type, spec.capabilities)
    assert proto.parse_discovery_topic(proto.discovery_topic(1, spec)) == (1, spec.slug)
    assert proto.topic_matches("home/+/+/state", "home/1/den/state")
    assert not proto.topic_matches("home/+/+/state", "home/1/den/set")


async def test_command_round_trip_goes_through_the_simulator(wired):
    _broker, node, _sim, bus, traces = wired
    result = await bus.send_command(1, LIGHT, {"action": "set_brightness", "params": {"brightness": 40}})
    assert result.ok and result.state["brightness"] == 40
    assert node.state_of(LIGHT)["brightness"] == 40          # thiết bị (đầu kia) đổi thật
    assert _db_device(LIGHT).state["brightness"] == 40        # backend ghi lại trạng thái thiết bị báo
    stages = [t["stage"] for t in traces if t["slug"] == LIGHT and t.get("request_id")]
    assert stages == ["command_sent", "ack"]
    ack = next(t for t in traces if t["stage"] == "ack")
    assert ack["payload"]["request_id"] == next(t for t in traces if t["stage"] == "command_sent")["request_id"]
    assert "latency_ms" in ack


async def test_invalid_command_is_reported_by_the_device(wired):
    _broker, _node, _sim, bus, _traces = wired
    result = await bus.send_command(1, LIGHT, {"action": "lock", "params": {}})
    assert not result.ok


async def test_no_reply_times_out_and_is_not_treated_as_done(wired):
    _broker, _node, sim_client, bus, traces = wired
    sim_client.close()  # giả lập chết: broker phát Last Will "offline"
    await _settle()
    result = await bus.send_command(1, LIGHT, {"action": "turn_off", "params": {}})
    assert not result.ok and "offline" in result.detail
    assert _db_device(LIGHT).online is False
    assert any(t["stage"] == "offline" for t in traces)


async def test_silent_device_times_out(seeded):
    broker = proto.InProcessBroker()
    bus = MqttDeviceBus(transport_factory=broker.client, timeout=0.2)
    await bus.start()
    result = await bus.send_command(1, LIGHT, {"action": "turn_off", "params": {}})
    assert not result.ok and "không phản hồi" in result.detail
    await bus.stop()


async def test_self_announced_device_and_room_are_added_to_the_db(seeded):
    broker = proto.InProcessBroker()
    bus = MqttDeviceBus(transport_factory=broker.client, timeout=0.5)
    await bus.start()
    stairs = DeviceSpec(slug="den_ban_cong", name="Đèn ban công", room="Ban công", device_type=DeviceType.LIGHT,
                        risk_level=RiskLevel.NORMAL, capabilities=(Capability.ON_OFF, Capability.BRIGHTNESS),
                        initial_state={"power": "off", "brightness": 0})
    SimulatorNode(1, [stairs]).start(broker.client())
    await _settle()
    device = _db_device("den_ban_cong")
    assert device is not None and device.online and device.room == "Ban công"
    with session_scope() as s:
        assert s.scalar(select(Room).where(Room.household_id == 1, Room.name == "Ban công")) is not None
    result = await bus.send_command(1, "den_ban_cong", {"action": "turn_on", "params": {}})
    assert result.ok and result.state["power"] == "on"
    await bus.stop()


async def test_device_added_in_ui_is_provisioned_on_the_simulator(wired, client, login):
    _broker, node, _sim, bus, _traces = wired
    factory.set_bus(bus)
    bo = await login("bo")
    rooms = (await client.get("/api/v1/rooms", headers=bo)).json()
    living = next(r["id"] for r in rooms if r["name"] == "Phòng khách")
    created = await client.post("/api/v1/devices", headers=bo,
                                json={"device_type": "light", "name": "Đèn cầu thang", "room_id": living})
    assert created.status_code == 201, created.text
    slug = created.json()["slug"]
    await _settle()
    assert slug in node._specs                       # giả lập đã tạo thiết bị ảo
    assert _db_device(slug).online is True           # và nó đã tự khai báo về
    resp = await client.post("/api/v1/agent/command", headers=bo, json={"message": "Bật đèn cầu thang."})
    assert resp.status_code == 200, resp.text
    assert node.state_of(slug)["power"] == "on"      # lệnh bằng lời đi qua MQTT tới thiết bị ảo


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.mark.skipif(not (shutil.which("mosquitto") or shutil.which("/opt/homebrew/sbin/mosquitto")),
                    reason="máy không có Mosquitto")
async def test_round_trip_over_a_real_mosquitto_broker(seeded):
    binary = shutil.which("mosquitto") or "/opt/homebrew/sbin/mosquitto"
    port = _free_port()
    broker = subprocess.Popen([binary, "-p", str(port)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(50):
            with socket.socket() as s:
                if s.connect_ex(("127.0.0.1", port)) == 0:
                    break
            time.sleep(0.05)
        node = SimulatorNode(1, DEMO_DEVICE_SPECS)
        node.start(proto.PahoTransport("127.0.0.1", port, client_id="sim_test",
                                       will=(proto.availability_topic(1), "offline")))
        bus = MqttDeviceBus(transport_factory=lambda: proto.PahoTransport("127.0.0.1", port, client_id="be_test"),
                            timeout=2.0)
        await bus.start()
        for _ in range(40):
            if LIGHT in bus._announced.get(1, set()):
                break
            await asyncio.sleep(0.05)
        result = await bus.send_command(1, LIGHT, {"action": "set_brightness", "params": {"brightness": 55}})
        assert result.ok and result.state["brightness"] == 55
        assert node.state_of(LIGHT)["brightness"] == 55
        node.stop()
        await bus.stop()
    finally:
        broker.terminate()
        broker.wait(timeout=5)
