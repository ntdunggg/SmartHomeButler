"""ADR-0014: agent hằng ngày lưu lịch, tới giờ chạy qua đường an toàn, xem và huỷ được.

Finding 02 §4.5: không chạy ngay; huỷ được; tới giờ mà mất quyền thì không chạy.
Vòng nền không chạy trong test: gọi thẳng ``schedules.run_due(now=...)``.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete, select

from src.db.session import session_scope
from src.domain.models import AccessRule, ActionLog, Device, Notification, ScheduledCommand, User
from src.services import schedules
from tests.test_usecases.test_usecases import _send, _state

LIGHT = "den_chum_phong_khach"


async def _light_on(client, headers) -> None:
    await _send(client, headers, "Bật đèn trần phòng khách.")
    assert (await _state(client, headers, LIGHT))["power"] == "on"


def _rows() -> list[ScheduledCommand]:
    with session_scope() as s:
        rows = list(s.scalars(select(ScheduledCommand).order_by(ScheduledCommand.id)))
        s.expunge_all()
        return rows


async def test_delay_is_saved_not_executed(client, login):
    bo = await login("bo")
    await _light_on(client, bo)
    body = await _send(client, bo, "Mười phút nữa tắt đèn trần phòng khách.")
    assert (await _state(client, bo, LIGHT))["power"] == "on"
    assert "10 phút nữa" in body["response_vi"] and "lúc" in body["response_vi"]
    (row,) = _rows()
    assert row.status == "pending" and row.steps[0]["device_slug"] == LIGHT
    listed = (await client.get("/api/v1/schedules", headers=bo)).json()
    assert [item["id"] for item in listed] == [row.id]
    assert body["schedule"]["id"] == row.id
    titles = [step.get("title_vi") for step in body["flow"]]
    assert "Hẹn giờ" in titles and "Lưu lịch hẹn" in titles


async def test_due_schedule_runs_through_the_safe_path(client, login):
    bo = await login("bo")
    await _light_on(client, bo)
    await _send(client, bo, "Mười phút nữa tắt đèn trần phòng khách.")
    (row,) = _rows()
    assert await schedules.run_due(now=row.run_at - timedelta(seconds=1)) == 0
    assert await schedules.run_due(now=row.run_at + timedelta(seconds=1)) == 1
    assert (await _state(client, bo, LIGHT))["power"] == "off"
    (row,) = _rows()
    assert row.status == "done"
    with session_scope() as s:
        light_id = s.scalar(select(Device.id).where(Device.slug == LIGHT))
        log = s.scalars(select(ActionLog).where(ActionLog.device_id == light_id).order_by(ActionLog.id.desc())).first()
        assert log is not None and log.source == "agent" and log.action == "turn_off"
        assert s.scalar(select(Notification).where(Notification.notification_type == "schedule_done")) is not None
    # Không chạy lần hai.
    assert await schedules.run_due(now=row.run_at + timedelta(minutes=1)) == 0


async def test_cancel_by_voice(client, login):
    bo = await login("bo")
    await _light_on(client, bo)
    await _send(client, bo, "Mười phút nữa tắt đèn trần phòng khách.")
    body = await _send(client, bo, "Huỷ hẹn giờ.")
    assert "huỷ" in body["response_vi"].lower()
    (row,) = _rows()
    assert row.status == "cancelled"
    await schedules.run_due(now=row.run_at + timedelta(seconds=1))
    assert (await _state(client, bo, LIGHT))["power"] == "on"


async def test_cancel_by_naming_the_command(client, login):
    bo = await login("bo")
    await _light_on(client, bo)
    await _send(client, bo, "Mười phút nữa tắt đèn trần phòng khách.")
    await _send(client, bo, "Thôi khỏi tắt đèn trần phòng khách nữa.")
    (row,) = _rows()
    assert row.status == "cancelled"
    assert (await _state(client, bo, LIGHT))["power"] == "on"


async def test_list_by_voice(client, login):
    bo = await login("bo")
    await _send(client, bo, "Mười phút nữa tắt đèn trần phòng khách.")
    body = await _send(client, bo, "Đang hẹn giờ gì?")
    assert "đèn" in body["response_vi"].lower() and "lúc" in body["response_vi"]


async def test_only_creator_or_owner_can_cancel(client, login, grant_access):
    grant_access("con_lon", "dieu_hoa_phong_con")
    bo = await login("bo")
    await _send(client, bo, "Mười phút nữa tắt đèn trần phòng khách.")
    (row,) = _rows()
    con = await login("con_lon")
    assert (await client.delete(f"/api/v1/schedules/{row.id}", headers=con)).status_code == 403
    me = await login("me")
    assert (await client.delete(f"/api/v1/schedules/{row.id}", headers=me)).status_code == 200
    assert _rows()[0].status == "cancelled"


async def test_permission_lost_before_due_is_not_executed(client, login, grant_access):
    grant_access("con_lon", "dieu_hoa_phong_con")
    con = await login("con_lon")
    await _send(client, con, "Bật điều hoà phòng con.", location="Phòng ngủ con")
    await _send(client, con, "Mười phút nữa tắt điều hoà phòng con.", location="Phòng ngủ con")
    (row,) = _rows()
    assert row.status == "pending"
    with session_scope() as s:
        uid = s.scalar(select(User.id).where(User.username == "con_lon"))
        did = s.scalar(select(Device.id).where(Device.slug == "dieu_hoa_phong_con"))
        s.execute(delete(AccessRule).where(AccessRule.user_id == uid, AccessRule.device_id == did))
    await schedules.run_due(now=row.run_at + timedelta(seconds=1))
    bo = await login("bo")
    assert (await _state(client, bo, "dieu_hoa_phong_con"))["power"] == "on"
    assert _rows()[0].status == "failed"


async def test_action_needing_approval_is_not_scheduled(client, login, grant_access):
    from src.domain.enums import AccessEffect

    grant_access("con_lon", "khoa_cua_chinh", effect=AccessEffect.REQUEST)
    con = await login("con_lon")
    body = await _send(client, con, "Mười phút nữa mở khoá cửa chính.")
    assert "duyệt" in body["response_vi"].lower()
    assert _rows() == []


async def test_late_schedule_expires_instead_of_running(client, login):
    bo = await login("bo")
    await _light_on(client, bo)
    await _send(client, bo, "Mười phút nữa tắt đèn trần phòng khách.")
    (row,) = _rows()
    await schedules.run_due(now=row.run_at + timedelta(minutes=20))
    assert _rows()[0].status == "expired"
    assert (await _state(client, bo, LIGHT))["power"] == "on"


async def test_more_than_a_day_ahead_is_refused(client, login):
    bo = await login("bo")
    body = await _send(client, bo, "30 tiếng nữa tắt đèn trần phòng khách.")
    assert "24" in body["response_vi"]
    assert _rows() == []


def test_run_at_is_stored_in_utc():
    now = datetime(2026, 8, 20, 14, 0, tzinfo=UTC)
    assert schedules.as_utc(now.replace(tzinfo=None)) == now


# --- Lỗi 22: huỷ bằng lời huỷ thiếu, huỷ ngược ý, hoặc báo đã huỷ mà lịch vẫn chạy ---

TWO = ("Mười phút nữa tắt đèn trần phòng khách.", "Hai mươi phút nữa tắt đèn bếp.")


async def _two_schedules(client, headers) -> None:
    for text in TWO:
        await _send(client, headers, text)
    assert [r.status for r in _rows()] == ["pending", "pending"]


@pytest.mark.parametrize("text", [
    "Dừng mọi hẹn giờ.", "Huỷ toàn bộ hẹn giờ.", "Huỷ tất cả các hẹn giờ.", "Huỷ hết hẹn giờ đi.",
    "Huỷ các lịch hẹn.", "Huỷ hẹn giờ hết đi.", "Tắt mọi hẹn giờ.",
])
async def test_cancel_all_cancels_every_schedule(client, login, text):
    bo = await login("bo")
    await _two_schedules(client, bo)
    await _send(client, bo, text)
    assert [r.status for r in _rows()] == ["cancelled", "cancelled"]


@pytest.mark.parametrize("text", ["Dừng cái hẹn giờ.", "Huỷ hẹn giờ giúp mình nhé.", "Đừng hẹn giờ nữa.", "Thôi, khỏi hẹn nữa."])
async def test_cancel_one_cancels_the_latest(client, login, text):
    bo = await login("bo")
    await _two_schedules(client, bo)
    await _send(client, bo, text)
    assert [r.status for r in _rows()] == ["pending", "cancelled"]


@pytest.mark.parametrize("text", [
    "Đừng huỷ hẹn giờ.", "Không xoá lịch hẹn.", "Tạm dừng hẹn giờ.", "Cho mình xem toàn bộ hẹn giờ.",
])
async def test_sentences_that_must_not_cancel(client, login, text):
    bo = await login("bo")
    await _two_schedules(client, bo)
    body = await _send(client, bo, text)
    assert [r.status for r in _rows()] == ["pending", "pending"]
    assert "đã huỷ" not in body["response_vi"].lower()


async def test_cancel_named_schedule_cancels_that_one(client, login):
    bo = await login("bo")
    await _two_schedules(client, bo)
    await _send(client, bo, "Huỷ hẹn giờ tắt đèn trần phòng khách.")
    assert [r.status for r in _rows()] == ["cancelled", "pending"]


async def test_cancel_unknown_name_asks_instead_of_guessing(client, login):
    bo = await login("bo")
    await _two_schedules(client, bo)
    body = await _send(client, bo, "Huỷ hẹn giờ bật điều hoà.")
    assert [r.status for r in _rows()] == ["pending", "pending"]
    assert "đèn" in body["response_vi"].lower()


async def test_cancel_all_tells_owner_about_other_peoples_schedules(client, login):
    me = await login("me")
    await _send(client, me, TWO[1])
    bo = await login("bo")
    await _send(client, bo, TWO[0])
    body = await _send(client, bo, "Dừng mọi hẹn giờ.")
    assert [r.status for r in _rows()] == ["pending", "cancelled"]
    assert "vẫn còn" in body["response_vi"].lower()


async def test_pipeline_cancel_does_not_hide_a_pending_schedule(client, login, monkeypatch):
    """Câu bộ luật không bắt được mà pipeline (LLM) hiểu là huỷ: phải nói rõ lịch vẫn còn."""
    from src.services import pipeline_bridge

    bo = await login("bo")
    await _send(client, bo, TWO[0])
    monkeypatch.setattr(schedules, "handle_chat", lambda *a, **k: None)
    real = pipeline_bridge.reason

    def cancelled(*args, **kwargs):
        result = real(*args, **kwargs)
        return replace(result, outcome="cancelled", reply="Đã huỷ thao tác.", candidate_plan=None)

    monkeypatch.setattr(pipeline_bridge, "reason", cancelled)
    body = await _send(client, bo, "Dẹp vụ hẹn kia đi.")
    assert "vẫn còn" in body["response_vi"].lower()
    assert _rows()[0].status == "pending"
