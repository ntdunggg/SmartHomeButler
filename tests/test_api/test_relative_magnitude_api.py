"""Lỗi 01 qua API thật: nhánh tường minh cho đúng nấc 15/30/50 (ADR-0007), cùng con số với
nhánh câu tiếp nối (TC-04: “giảm thêm chút” từ 80% ra 65%)."""
from __future__ import annotations

import pytest

from tests.test_usecases.test_usecases import _send, _state


@pytest.mark.parametrize("message,expected", [
    ("Giảm độ sáng đèn chùm phòng khách một chút.", 65),
    ("Giảm độ sáng đèn chùm phòng khách.", 50),
    ("Giảm độ sáng đèn chùm phòng khách nhiều vào.", 30),
])
async def test_explicit_relative_brightness_uses_declared_steps(client, login, message, expected):
    bo = await login("bo")
    await _send(client, bo, "Đặt đèn chùm phòng khách 80%.")
    await _send(client, bo, message, cid="rel")
    assert (await _state(client, bo, "den_chum_phong_khach"))["brightness"] == expected
