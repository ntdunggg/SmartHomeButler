"""Một "nút" giả lập chứa nhiều thiết bị ảo của một hộ (ADR-0010).

Nút tự giữ trạng thái (không đọc DB của backend), tự khai báo từng thiết bị theo MQTT
Discovery, nhận lệnh trên ``home/<hộ>/<slug>/set`` và trả trạng thái mới kèm đúng
``request_id``. Máy trạng thái là ``src.iot.simulator.apply_command`` — cùng luật với bus
trong tiến trình, nên hai chế độ cho cùng kết quả.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Iterable
from typing import Any

from src.core.errors import SmartHomeError
from src.domain.enums import Capability, DeviceType, RiskLevel
from src.iot import mqtt_protocol as proto
from src.iot.bus import command_topic, state_topic
from src.iot.registry import DeviceSpec
from src.iot.simulator import apply_command

logger = logging.getLogger(__name__)


class SimulatorNode:
    def __init__(self, household_id: int, specs: Iterable[DeviceSpec]) -> None:
        self.household_id = household_id
        self._specs: dict[str, DeviceSpec] = {}
        self._state: dict[str, dict] = {}
        self._lock = threading.Lock()
        self._transport: proto.Transport | None = None
        for spec in specs:
            self._specs[spec.slug] = spec
            self._state[spec.slug] = dict(spec.initial_state)

    # --- vòng đời ---------------------------------------------------------------
    def start(self, transport: proto.Transport) -> None:
        self._transport = transport
        transport.publish(proto.availability_topic(self.household_id), "online", retain=True)
        for slug in list(self._specs):
            self._announce(slug)
        transport.subscribe(command_topic(self.household_id, "+"), self._on_command)
        transport.subscribe(proto.provision_topic(self.household_id), self._on_provision)
        logger.info("Giả lập hộ %s: đã khai báo %s thiết bị", self.household_id, len(self._specs))

    def stop(self) -> None:
        if self._transport is not None:
            self._transport.publish(proto.availability_topic(self.household_id), "offline", retain=True)
            self._transport.close()
            self._transport = None

    def state_of(self, slug: str) -> dict:
        return dict(self._state[slug])

    # --- xử lý bản tin --------------------------------------------------------------
    def _announce(self, slug: str) -> None:
        assert self._transport is not None
        spec, state = self._specs[slug], self._state[slug]
        self._transport.publish(proto.discovery_topic(self.household_id, spec),
                                proto.discovery_payload(self.household_id, spec, state), retain=True)
        self._transport.publish(state_topic(self.household_id, slug), {"state": state, "ok": True}, retain=True)

    def _on_command(self, topic: str, payload: Any) -> None:
        parsed = proto.parse_home_topic(topic)
        if parsed is None or not isinstance(payload, dict) or self._transport is None:
            return
        _household, slug, _kind = parsed
        request_id = payload.get("request_id")
        reply: dict[str, Any]
        with self._lock:
            spec = self._specs.get(slug)
            if spec is None:
                reply = {"state": {}, "ok": False, "detail": f"Không có thiết bị '{slug}'.", "request_id": request_id}
            else:
                try:
                    result = apply_command(spec, self._state[slug], str(payload.get("action", "")),
                                           dict(payload.get("params") or {}))
                    self._state[slug] = dict(result.state)
                    reply = {"state": dict(result.state), "ok": True, "detail": result.detail, "request_id": request_id}
                except SmartHomeError as exc:
                    reply = {"state": dict(self._state[slug]), "ok": False, "detail": str(exc), "request_id": request_id}
        self._transport.publish(state_topic(self.household_id, slug), reply, retain=True)

    def _on_provision(self, _topic: str, payload: Any) -> None:
        """Thiết bị thêm trên giao diện: tạo thiết bị ảo rồi tự khai báo như thiết bị thật."""
        if not isinstance(payload, dict) or self._transport is None:
            return
        try:
            known = {c.value for c in Capability}
            spec = DeviceSpec(
                slug=str(payload["slug"]),
                name=str(payload.get("name") or payload["slug"]),
                room=str(payload.get("room") or ""),
                device_type=DeviceType(str(payload["device_type"])),
                risk_level=RiskLevel(str(payload.get("risk_level") or RiskLevel.NORMAL.value)),
                capabilities=tuple(Capability(c) for c in payload.get("capabilities") or [] if c in known),
                initial_state=dict(payload.get("state") or {}),
            )
        except (KeyError, ValueError):
            logger.warning("Bỏ qua yêu cầu tạo thiết bị không hợp lệ: %s", payload)
            return
        with self._lock:
            self._specs.setdefault(spec.slug, spec)
            self._state.setdefault(spec.slug, dict(spec.initial_state))
        self._announce(spec.slug)
