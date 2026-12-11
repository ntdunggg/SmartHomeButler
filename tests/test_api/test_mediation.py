"""Lỗi 12 (docs/findings/12-preference-conflict.md, ADR-0006): agent hoà giải sở thích dạng số
giữa những người dùng chung phòng. Seed: bố 26°C, mẹ 24°C (cùng phòng ngủ bố mẹ)."""
from __future__ import annotations

from sqlalchemy import select

from src.db.session import session_scope
from src.domain.models import MediationAgreement
from tests.test_usecases.test_usecases import _send, _state

ROOM = "Phòng ngủ bố mẹ"
AC = "dieu_hoa_phong_bo_me"


def _preference_conflicts(body):
    return [c for c in body["conflicts"] if c.get("type") == "preference"]


async def test_compromise_when_no_number_is_given(client, login):
    me = await login("me")
    body = await _send(client, me, "Bật điều hoà phòng bố mẹ.", location=ROOM)
    assert (await _state(client, me, AC))["temperature"] == 25
    (conflict,) = _preference_conflicts(body)
    assert conflict["blocking"] is False and "26" in conflict["message_vi"] and "24" in conflict["message_vi"]
    assert "25" in body["response_vi"]


async def test_explicit_number_wins_but_conflict_is_reported(client, login):
    me = await login("me")
    body = await _send(client, me, "Đặt điều hoà phòng bố mẹ 22 độ.", location=ROOM)
    assert (await _state(client, me, AC))["temperature"] == 22
    assert _preference_conflicts(body)


async def test_room_with_one_preference_holder_is_not_mediated(client, login):
    bo = await login("bo")
    body = await _send(client, bo, "Bật điều hoà phòng con.", location="Phòng ngủ con")
    assert not _preference_conflicts(body)


async def test_agreement_is_saved_and_reused(client, login):
    me = await login("me")
    await _send(client, me, "Bật điều hoà phòng bố mẹ.", location=ROOM, cid="a1")
    with session_scope() as s:
        agreement = s.scalar(select(MediationAgreement).where(MediationAgreement.key == "air_conditioner.temperature"))
        assert agreement is not None and agreement.value == 25
    bo = await login("bo")
    await client.post(f"/api/v1/devices/{AC}/control", headers=bo, json={"action": "turn_off", "params": {}})
    # Chỉnh tay sau lệnh đã hoà giải → thoả thuận bị xoá (cửa sổ của ADR-0012).
    with session_scope() as s:
        assert s.scalar(select(MediationAgreement)) is None


async def test_reused_agreement_is_said_in_the_reply(client, login):
    me = await login("me")
    await _send(client, me, "Bật điều hoà phòng bố mẹ.", location=ROOM, cid="r1")
    await _send(client, me, "Tắt điều hoà phòng bố mẹ.", location=ROOM, cid="r1")
    bo = await login("bo")
    body = await _send(client, bo, "Bật điều hoà phòng bố mẹ.", location=ROOM, cid="r2")
    (conflict,) = _preference_conflicts(body)
    assert conflict["resolution"] == "agreement"
    assert (await _state(client, bo, AC))["temperature"] == 25
