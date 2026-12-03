"""Lỗi 03 qua API thật: phòng và thiết bị thêm qua giao diện điều khiển được bằng lời."""
from __future__ import annotations

from tests.test_usecases.test_usecases import _send, _state


async def test_device_in_a_new_room_is_controllable_by_voice(client, login):
    bo = await login("bo")
    room = await client.post("/api/v1/rooms", headers=bo, json={"name": "Phòng làm việc"})
    assert room.status_code == 201, room.text
    created = await client.post(
        "/api/v1/devices", headers=bo, json={"device_type": "light", "name": "Đèn đọc sách", "room_id": room.json()["id"]}
    )
    assert created.status_code == 201, created.text
    slug = created.json()["slug"]
    await _send(client, bo, "Bật đèn đọc sách.")
    assert (await _state(client, bo, slug))["power"] == "on"
