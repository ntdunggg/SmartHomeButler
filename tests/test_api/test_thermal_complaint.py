"""Lỗi 17 qua API thật: “Lạnh quá” không được bật điều hoà làm mát."""
from __future__ import annotations

from tests.test_usecases.test_usecases import _send, _state


async def test_cold_complaint_leaves_air_conditioner_off(client, login):
    bo = await login("bo")
    assert (await _state(client, bo, "dieu_hoa_phong_bo_me"))["power"] == "off"
    await _send(client, bo, "Lạnh quá.", location="Phòng ngủ bố mẹ")
    assert (await _state(client, bo, "dieu_hoa_phong_bo_me"))["power"] == "off"
