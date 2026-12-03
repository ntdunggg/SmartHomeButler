"""Giao thức MQTT giữa backend và tiến trình giả lập thiết bị (ADR-0010).

Một nguồn sự thật cho topic, định dạng bản tin và lớp truyền, dùng chung cho hai đầu:

- ``src.devicesim`` (đầu thiết bị): giữ trạng thái, tự khai báo, nhận lệnh, trả xác nhận.
- ``src.iot.mqtt_device_bus`` (đầu backend): nghe khai báo, gửi lệnh, chờ xác nhận.

Topic:

- Khai báo (MQTT Discovery theo Home Assistant, retained):
  ``homeassistant/<component>/smarthomebutler_<hộ>/<slug>/config``
- Lệnh: ``home/<hộ>/<slug>/set`` — ``{"action", "params", "request_id"}``
- Trạng thái: ``home/<hộ>/<slug>/state`` — ``{"state", "request_id"?, "ok", "detail"}`` (retained)
- Sẵn sàng của tiến trình giả lập: ``smarthomebutler/<hộ>/availability`` — ``online`` / ``offline``
  (``offline`` là Last Will, broker tự phát khi giả lập mất kết nối)
- Yêu cầu tạo thiết bị ảo (thiết bị thêm trên giao diện): ``smarthomebutler/<hộ>/provision``
"""

from __future__ import annotations

import json
import logging
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from src.domain.enums import Capability, DeviceType, RiskLevel
from src.iot.bus import command_topic, state_topic
from src.iot.registry import DeviceSpec

logger = logging.getLogger(__name__)

DISCOVERY_PREFIX = "homeassistant"
NODE_PREFIX = "smarthomebutler"
COMMAND_TIMEOUT_S = 2.0

# Loại thiết bị → component MQTT Discovery của Home Assistant gần nhất.
_COMPONENT_BY_TYPE: dict[str, str] = {
    DeviceType.LIGHT.value: "light",
    DeviceType.AIR_CONDITIONER.value: "climate",
    DeviceType.HEATER.value: "climate",
    DeviceType.FAN.value: "fan",
    DeviceType.CURTAIN.value: "cover",
    DeviceType.WINDOW.value: "cover",
    DeviceType.GARAGE_DOOR.value: "cover",
    DeviceType.DOOR_LOCK.value: "lock",
    DeviceType.VACUUM.value: "vacuum",
    DeviceType.WATER_HEATER.value: "water_heater",
    DeviceType.CAMERA.value: "camera",
}


def node_id(household_id: int) -> str:
    return f"{NODE_PREFIX}_{household_id}"


def component_for(device_type: str) -> str:
    return _COMPONENT_BY_TYPE.get(str(device_type), "switch")


def discovery_topic(household_id: int, spec: DeviceSpec) -> str:
    return f"{DISCOVERY_PREFIX}/{component_for(spec.device_type)}/{node_id(household_id)}/{spec.slug}/config"


def availability_topic(household_id: int) -> str:
    return f"{NODE_PREFIX}/{household_id}/availability"


def provision_topic(household_id: int) -> str:
    return f"{NODE_PREFIX}/{household_id}/provision"


DISCOVERY_SUBSCRIPTION = f"{DISCOVERY_PREFIX}/+/+/+/config"
STATE_SUBSCRIPTION = "home/+/+/state"
AVAILABILITY_SUBSCRIPTION = f"{NODE_PREFIX}/+/availability"

_DISCOVERY_RE = re.compile(rf"^{DISCOVERY_PREFIX}/[^/]+/{NODE_PREFIX}_(\d+)/([^/]+)/config$")
_HOME_RE = re.compile(r"^home/(\d+)/([^/]+)/(set|state)$")
_NODE_RE = re.compile(rf"^{NODE_PREFIX}/(\d+)/(availability|provision)$")


def parse_home_topic(topic: str) -> tuple[int, str, str] | None:
    """``home/<hộ>/<slug>/<set|state>`` → (hộ, slug, kind)."""
    m = _HOME_RE.match(topic)
    return (int(m.group(1)), m.group(2), m.group(3)) if m else None


def parse_discovery_topic(topic: str) -> tuple[int, str] | None:
    m = _DISCOVERY_RE.match(topic)
    return (int(m.group(1)), m.group(2)) if m else None


def parse_node_topic(topic: str) -> tuple[int, str] | None:
    m = _NODE_RE.match(topic)
    return (int(m.group(1)), m.group(2)) if m else None


def discovery_payload(household_id: int, spec: DeviceSpec, state: dict) -> dict[str, Any]:
    """Bản khai báo theo MQTT Discovery của Home Assistant, kèm mục riêng ``smarthomebutler``
    mang đủ thông tin để backend dựng thiết bị (loại, chức năng, mức rủi ro, trạng thái đầu)."""
    return {
        "name": spec.name,
        "unique_id": f"{node_id(household_id)}_{spec.slug}",
        "object_id": spec.slug,
        "schema": "json",
        "command_topic": command_topic(household_id, spec.slug),
        "state_topic": state_topic(household_id, spec.slug),
        "availability_topic": availability_topic(household_id),
        "device": {
            "identifiers": [f"{node_id(household_id)}_{spec.slug}"],
            "name": spec.name,
            "suggested_area": spec.room,
            "manufacturer": "SmartHomeButler Simulator",
            "model": str(spec.device_type),
        },
        "smarthomebutler": {
            "device_type": str(spec.device_type),
            "capabilities": [str(c) for c in spec.capabilities],
            "risk_level": str(spec.risk_level),
            "initial_state": dict(state),
        },
    }


def spec_from_discovery(slug: str, payload: dict[str, Any]) -> DeviceSpec:
    """Dựng DeviceSpec từ bản khai báo. Capability lạ bị bỏ qua thay vì làm hỏng khai báo."""
    meta = payload.get("smarthomebutler") or {}
    known = {c.value for c in Capability}
    return DeviceSpec(
        slug=slug,
        name=str(payload.get("name") or slug),
        room=str((payload.get("device") or {}).get("suggested_area") or ""),
        device_type=DeviceType(str(meta.get("device_type"))),
        risk_level=RiskLevel(str(meta.get("risk_level") or RiskLevel.NORMAL.value)),
        capabilities=tuple(Capability(c) for c in meta.get("capabilities") or [] if c in known),
        initial_state=dict(meta.get("initial_state") or {}),
    )


def encode(payload: Any) -> str:
    return payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)


def decode(raw: str | bytes) -> Any:
    text = raw.decode() if isinstance(raw, bytes) else raw
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


# ---------------------------------------------------------------------------
# Lớp truyền: paho (broker thật) hoặc broker giả trong tiến trình (test)
# ---------------------------------------------------------------------------
MessageHandler = Callable[[str, Any], None]


class Transport(Protocol):
    def publish(self, topic: str, payload: Any, *, retain: bool = False) -> None: ...
    def subscribe(self, pattern: str, handler: MessageHandler) -> None: ...
    def close(self) -> None: ...


def topic_matches(pattern: str, topic: str) -> bool:
    """So khớp wildcard MQTT (``+`` một tầng, ``#`` phần còn lại)."""
    p_parts, t_parts = pattern.split("/"), topic.split("/")
    for i, part in enumerate(p_parts):
        if part == "#":
            return True
        if i >= len(t_parts) or (part != "+" and part != t_parts[i]):
            return False
    return len(p_parts) == len(t_parts)


@dataclass
class InProcessBroker:
    """Broker MQTT tối giản trong tiến trình: giữ bản tin retained, chuyển đồng bộ. Dùng cho
    test giao thức (không cần Mosquitto) — hành vi retained và wildcard như broker thật."""

    retained: dict[str, Any] = field(default_factory=dict)
    _subs: list[tuple[str, MessageHandler, object]] = field(default_factory=list)
    _lock: threading.RLock = field(default_factory=threading.RLock)

    def client(self, *, will: tuple[str, Any] | None = None) -> InProcessClient:
        return InProcessClient(self, will=will)

    def _publish(self, topic: str, payload: Any, retain: bool) -> None:
        with self._lock:
            if retain:
                self.retained[topic] = payload
            targets = [(p, h) for p, h, _owner in self._subs if topic_matches(p, topic)]
        for _pattern, handler in targets:
            handler(topic, decode(encode(payload)))

    def _subscribe(self, pattern: str, handler: MessageHandler, owner: object) -> None:
        with self._lock:
            self._subs.append((pattern, handler, owner))
            retained = [(t, v) for t, v in self.retained.items() if topic_matches(pattern, t)]
        for topic, payload in retained:
            handler(topic, decode(encode(payload)))

    def _drop(self, owner: object) -> None:
        with self._lock:
            self._subs = [s for s in self._subs if s[2] is not owner]


class InProcessClient:
    def __init__(self, broker: InProcessBroker, *, will: tuple[str, Any] | None = None) -> None:
        self._broker, self._will, self._closed = broker, will, False

    def publish(self, topic: str, payload: Any, *, retain: bool = False) -> None:
        self._broker._publish(topic, payload, retain)

    def subscribe(self, pattern: str, handler: MessageHandler) -> None:
        self._broker._subscribe(pattern, handler, self)

    def close(self) -> None:
        """Ngắt kết nối "bất thường": broker phát Last Will như Mosquitto."""
        if self._closed:
            return
        self._closed = True
        self._broker._drop(self)
        if self._will is not None:
            topic, payload = self._will
            self._broker._publish(topic, payload, True)


class PahoTransport:
    """Lớp truyền qua broker thật (Mosquitto) bằng paho-mqtt."""

    def __init__(
        self,
        host: str,
        port: int,
        *,
        client_id: str = "",
        username: str = "",
        password: str = "",
        will: tuple[str, Any] | None = None,
    ) -> None:
        import paho.mqtt.client as mqtt

        self._handlers: list[tuple[str, MessageHandler]] = []
        self._client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id)
        if username:
            self._client.username_pw_set(username, password)
        if will is not None:
            self._client.will_set(will[0], encode(will[1]), retain=True)
        self._client.on_message = self._on_message
        self._client.on_connect = self._on_connect
        self._client.connect(host, port, keepalive=30)
        self._client.loop_start()

    def _on_connect(self, client, _userdata, _flags, _reason, _properties=None) -> None:
        # Kết nối lại thì đăng ký lại mọi topic đã nghe.
        for pattern, _handler in self._handlers:
            client.subscribe(pattern)

    def _on_message(self, _client, _userdata, message) -> None:
        payload = decode(message.payload)
        for pattern, handler in list(self._handlers):
            if topic_matches(pattern, message.topic):
                try:
                    handler(message.topic, payload)
                except Exception:
                    logger.exception("Handler MQTT cho %s gặp lỗi", message.topic)

    def publish(self, topic: str, payload: Any, *, retain: bool = False) -> None:
        self._client.publish(topic, encode(payload), retain=retain)

    def subscribe(self, pattern: str, handler: MessageHandler) -> None:
        self._handlers.append((pattern, handler))
        self._client.subscribe(pattern)

    def close(self) -> None:
        self._client.loop_stop()
        self._client.disconnect()
