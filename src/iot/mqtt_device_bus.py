"""IoT bus qua MQTT tới tiến trình giả lập thiết bị (ADR-0010) — dùng khi ``MQTT_ENABLED=true``.

Khác bus trong tiến trình: backend KHÔNG tự đổi trạng thái thiết bị. Lệnh được gửi lên
``home/<hộ>/<slug>/set`` kèm ``request_id``; chỉ khi thiết bị (tiến trình giả lập) trả trạng
thái mới với đúng ``request_id`` thì lệnh mới coi là đã làm. Quá ``COMMAND_TIMEOUT_S`` thì báo
thiết bị không phản hồi.

Backend nghe:
- MQTT Discovery → thêm thiết bị vào DB (agent nhận ngay nhờ danh mục theo lượt, lỗi 03);
- trạng thái → cập nhật DB và đẩy WebSocket;
- sẵn sàng của giả lập → ``online`` / ``offline`` cho các thiết bị đã khai báo.

Mỗi bước sinh một sự kiện luồng (``subscribe_trace``) cho màn hình luồng thực thi.
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections import deque
from collections.abc import Callable
from typing import Any

from sqlalchemy import func, select

from src.config import get_settings
from src.core.errors import NotFoundError
from src.db.session import session_scope
from src.domain.models import Device, Household, Room
from src.iot import flow
from src.iot import mqtt_protocol as proto
from src.iot.bus import CommandResult, DeviceBus, StateHandler, command_topic, state_topic
from src.iot.memory_bus import InMemoryBus

logger = logging.getLogger(__name__)

TraceHandler = Callable[[dict[str, Any]], None]


class MqttDeviceBus(DeviceBus):
    def __init__(
        self,
        *,
        transport_factory: Callable[[], proto.Transport] | None = None,
        timeout: float = proto.COMMAND_TIMEOUT_S,
    ) -> None:
        self._transport_factory = transport_factory
        self._transport: proto.Transport | None = None
        self._fallback: InMemoryBus | None = None
        self._timeout = timeout
        self._loop: asyncio.AbstractEventLoop | None = None
        self._handlers: list[StateHandler] = []
        self._trace_handlers: list[TraceHandler] = []
        self._pending: dict[str, asyncio.Future[dict]] = {}
        self._announced: dict[int, set[str]] = {}
        self._tasks: set[asyncio.Task] = set()
        self.recent_traces: deque[dict[str, Any]] = deque(maxlen=200)

    # --- vòng đời ---------------------------------------------------------------
    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        try:
            self._transport = (self._transport_factory or self._paho_transport)()
        except (OSError, ImportError) as exc:
            # Không có broker thì vẫn chạy được bằng bus trong tiến trình, nhưng báo rõ.
            settings = get_settings()
            logger.warning("Không nối được MQTT %s:%s (%s) — dùng bus trong tiến trình",
                           settings.mqtt_host, settings.mqtt_port, exc)
            self._fallback = InMemoryBus()
            for handler in self._handlers:
                self._fallback.subscribe(handler)
            await self._fallback.start()
            return
        self._transport.subscribe(proto.DISCOVERY_SUBSCRIPTION, self._from_transport(self._on_discovery))
        self._transport.subscribe(proto.STATE_SUBSCRIPTION, self._from_transport(self._on_state))
        self._transport.subscribe(proto.AVAILABILITY_SUBSCRIPTION, self._from_transport(self._on_availability))
        logger.info("IoT bus: MQTT, chờ thiết bị tự khai báo")

    async def stop(self) -> None:
        if self._fallback is not None:
            await self._fallback.stop()
        if self._transport is not None:
            self._transport.close()
            self._transport = None
        for fut in self._pending.values():
            fut.cancel()
        self._pending.clear()
        self._handlers.clear()

    @staticmethod
    def _paho_transport() -> proto.Transport:
        s = get_settings()
        return proto.PahoTransport(s.mqtt_host, s.mqtt_port, client_id=f"smarthomebutler_backend_{uuid.uuid4().hex[:6]}",
                                   username=s.mqtt_username, password=s.mqtt_password)

    # --- DeviceBus ----------------------------------------------------------------
    def subscribe(self, handler: StateHandler) -> None:
        self._handlers.append(handler)
        if self._fallback is not None:
            self._fallback.subscribe(handler)

    def subscribe_trace(self, handler: TraceHandler) -> None:
        self._trace_handlers.append(handler)

    async def get_state(self, household_id: int, slug: str) -> dict:
        with session_scope() as session:
            device = session.scalar(select(Device).where(Device.household_id == household_id, Device.slug == slug))
            if device is None:
                raise NotFoundError(f"Không tìm thấy thiết bị '{slug}'.")
            return dict(device.state or {})

    async def send_command(self, household_id: int, slug: str, payload: dict) -> CommandResult:
        if self._fallback is not None:
            return await self._fallback.send_command(household_id, slug, payload)
        assert self._loop is not None and self._transport is not None
        with session_scope() as session:
            device = session.scalar(select(Device).where(Device.household_id == household_id, Device.slug == slug))
            if device is None:
                raise NotFoundError(f"Không tìm thấy thiết bị '{slug}'.")
            name, online, state = device.name, bool(device.online), dict(device.state or {})
        if not online:
            return CommandResult(ok=False, state=state, detail=f"{name} đang offline.")

        request_id = uuid.uuid4().hex[:12]
        body = {"action": payload.get("action", ""), "params": dict(payload.get("params") or {}), "request_id": request_id}
        topic = command_topic(household_id, slug)
        future: asyncio.Future[dict] = self._loop.create_future()
        self._pending[request_id] = future
        started = time.perf_counter()
        self._trace(household_id, slug, request_id, "command_sent", topic, body)
        self._transport.publish(topic, body)
        try:
            reply = await asyncio.wait_for(future, self._timeout)
        except TimeoutError:
            self._trace(household_id, slug, request_id, "timeout", topic, {}, started)
            return CommandResult(ok=False, state=state, detail=f"{name} không phản hồi (quá {self._timeout:g} giây).")
        finally:
            self._pending.pop(request_id, None)
        self._trace(household_id, slug, request_id, "ack", state_topic(household_id, slug), reply, started)
        return CommandResult(ok=bool(reply.get("ok", True)), state=dict(reply.get("state") or {}),
                             detail=str(reply.get("detail") or ""))

    # --- thiết bị thêm trên giao diện -----------------------------------------------------
    def provision(self, household_id: int, device: Device) -> bool:
        """Yêu cầu giả lập tạo thiết bị ảo; thiết bị chỉ dùng được sau khi tự khai báo về."""
        if self._transport is None:
            return False
        body = {"slug": device.slug, "name": device.name, "room": device.room, "device_type": str(device.device_type),
                "risk_level": str(device.risk_level), "capabilities": list(device.capabilities or []),
                "state": dict(device.state or {})}
        self._trace(household_id, device.slug, None, "provision", proto.provision_topic(household_id), body)
        self._transport.publish(proto.provision_topic(household_id), body)
        return True

    @property
    def uses_mqtt(self) -> bool:
        return self._transport is not None

    # --- bản tin từ broker ------------------------------------------------------------------
    def _from_transport(self, handler: Callable[[str, Any], None]) -> proto.MessageHandler:
        """Bản tin đến trên thread của paho → đẩy về event loop của backend."""

        def deliver(topic: str, payload: Any) -> None:
            if self._loop is not None and not self._loop.is_closed():
                self._loop.call_soon_threadsafe(self._safe, handler, topic, payload)

        return deliver

    @staticmethod
    def _safe(handler: Callable[[str, Any], None], topic: str, payload: Any) -> None:
        try:
            handler(topic, payload)
        except Exception:
            logger.exception("Xử lý bản tin MQTT %s gặp lỗi", topic)

    def _on_discovery(self, topic: str, payload: Any) -> None:
        parsed = proto.parse_discovery_topic(topic)
        if parsed is None or not isinstance(payload, dict):
            return
        household_id, slug = parsed
        try:
            spec = proto.spec_from_discovery(slug, payload)
        except ValueError:
            logger.warning("Bỏ qua khai báo không hợp lệ trên %s", topic)
            return
        with session_scope() as session:
            if session.get(Household, household_id) is None:
                return
            room = None
            if spec.room:
                room = session.scalar(select(Room).where(Room.household_id == household_id, Room.name == spec.room))
                if room is None:
                    order = session.scalar(select(func.max(Room.sort_order)).where(Room.household_id == household_id))
                    room = Room(household_id=household_id, name=spec.room, sort_order=int(order or 0) + 1)
                    session.add(room)
                    session.flush()
            device = session.scalar(select(Device).where(Device.household_id == household_id, Device.slug == slug))
            created = device is None
            if device is None:
                # Thiết bị mới tự khai báo. Tên/phòng do backend quản lý về sau, nên chỉ
                # đặt lúc tạo; khai báo lại (giả lập khởi động lại) không đè tên người dùng đã sửa.
                device = Device(household_id=household_id, slug=slug, name=spec.name, room=spec.room,
                                room_id=room.id if room else None, device_type=spec.device_type,
                                risk_level=spec.risk_level, capabilities=[str(c) for c in spec.capabilities],
                                state=dict(spec.initial_state))
                session.add(device)
            device.online = True
        self._announced.setdefault(household_id, set()).add(slug)
        self._trace(household_id, slug, None, "discovered" if created else "rediscovered", topic, {"name": spec.name})

    def _on_state(self, topic: str, payload: Any) -> None:
        parsed = proto.parse_home_topic(topic)
        if parsed is None or not isinstance(payload, dict):
            return
        household_id, slug, _kind = parsed
        state = dict(payload.get("state") or {})
        if state and payload.get("ok", True):
            with session_scope() as session:
                device = session.scalar(select(Device).where(Device.household_id == household_id, Device.slug == slug))
                if device is not None:
                    device.state = state
                    device.online = True
        request_id = payload.get("request_id")
        future = self._pending.get(str(request_id)) if request_id else None
        if future is not None and not future.done():
            future.set_result(payload)
        if state:
            task = asyncio.ensure_future(self._notify(slug, state))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)

    def _on_availability(self, topic: str, payload: Any) -> None:
        parsed = proto.parse_node_topic(topic)
        if parsed is None:
            return
        household_id, _kind = parsed
        online = str(payload).strip().lower() == "online"
        slugs = self._announced.get(household_id, set())
        if not slugs:
            return
        with session_scope() as session:
            for device in session.scalars(select(Device).where(Device.household_id == household_id,
                                                               Device.slug.in_(slugs))):
                device.online = online
        self._trace(household_id, "*", None, "online" if online else "offline", topic, {"devices": len(slugs)})

    async def _notify(self, slug: str, state: dict) -> None:
        for handler in list(self._handlers):
            try:
                await handler(slug, state)
            except Exception:
                logger.exception("Handler trạng thái thiết bị '%s' gặp lỗi", slug)

    def _trace(self, household_id: int, slug: str, request_id: str | None, stage: str, topic: str,
               payload: Any, started: float | None = None) -> None:
        event = {"ts": time.time(), "household_id": household_id, "slug": slug, "request_id": request_id,
                 "stage": stage, "topic": topic, "payload": payload}
        if started is not None:
            event["latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
        self.recent_traces.append(event)
        stage_for_flow = {"command_sent": "device_command", "ack": "device_ack", "timeout": "device_timeout"}.get(stage)
        if stage_for_flow is not None:
            extra = {"latency_ms": event["latency_ms"]} if "latency_ms" in event else {}
            ok = bool(payload.get("ok", True)) if isinstance(payload, dict) and stage == "ack" else stage != "timeout"
            flow.record(stage_for_flow, transport="mqtt", slug=slug, topic=topic, payload=payload,
                        request_id=request_id, ok=ok, **extra)
        for handler in list(self._trace_handlers):
            try:
                handler(event)
            except Exception:
                logger.exception("Handler sự kiện luồng gặp lỗi")
