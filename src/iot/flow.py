"""Sự kiện luồng thực thi theo từng lệnh (yêu cầu 2: thể hiện luồng tới thiết bị giả lập).

Đường lệnh mở ``collect()`` quanh một lượt xử lý; bus thiết bị gọi ``record()`` ở từng bước
(lệnh gửi đi, topic, payload, xác nhận, độ trễ). ``contextvars`` giữ danh sách theo lượt, nên
hai lệnh chạy song song không lẫn sự kiện, và phần chạy bằng ``asyncio.to_thread`` vẫn ghi vào
đúng danh sách. Không mở ``collect()`` thì ``record()`` không làm gì.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

_EVENTS: ContextVar[list[dict[str, Any]] | None] = ContextVar("flow_events", default=None)


@contextmanager
def collect() -> Iterator[list[dict[str, Any]]]:
    events: list[dict[str, Any]] = []
    token = _EVENTS.set(events)
    try:
        yield events
    finally:
        _EVENTS.reset(token)


def record(stage: str, **data: Any) -> None:
    events = _EVENTS.get()
    if events is not None:
        events.append({"stage": stage, "ts": time.time(), **data})
