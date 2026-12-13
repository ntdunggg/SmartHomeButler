"""Finding 02: câu có yếu tố thời gian KHÔNG BAO GIỜ được thực thi ngay.

docs/findings/02-timed-commands.md §4.3. Đợt 2 (ADR-0014): A (độ trễ) và C (mốc giờ rõ) →
kết quả ``scheduled`` kèm kế hoạch và giờ chạy; D (mơ hồ) → hỏi “bao lâu nữa?”; ngày không giờ
→ hỏi “mấy giờ?”; B (khoảng thời gian) → vẫn hỏi “làm ngay không?”; E (câu trần) → chưa hẹn.
Số đi kèm phút / tiếng / giây không được bị hiểu thành tham số thiết bị.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from src.agent.pipeline import PipelineDeps
from src.services.pipeline_bridge import reason

NOW = datetime(2026, 8, 20, 14, 0, tzinfo=UTC)
LIGHT_ON = {"den_chum_phong_khach": {"power": "on", "brightness": 80}}
KITCHEN_ON = {"den_bep": {"power": "on"}}


def _turn(deps: PipelineDeps, cid: str, message: str, live: dict | None = None):
    return reason(
        message=message, conversation_id=cid, user_id="u", role="owner", now=NOW, deps=deps,
        live_device_states=live,
    )


def _plan(result) -> list[tuple[str, str, dict]]:
    plan = result.candidate_plan
    return [(a.device_id, a.action.value, dict(a.params or {})) for a in (plan.actions if plan else [])]


def _actions(result) -> list[tuple[str, str, dict]]:
    """Hành động sẽ chạy NGAY. Kế hoạch của lệnh hẹn giờ (``scheduled``) không chạy ngay."""
    return [] if result.outcome == "scheduled" else _plan(result)


def _run_at(result) -> datetime:
    assert result.outcome == "scheduled", (result.outcome, result.reply)
    return datetime.fromisoformat(result.schedule["run_at"])


@pytest.mark.parametrize(("message", "seconds"), [
    ("Mười phút nữa tắt đèn trần phòng khách.", 600),
    ("Tắt đèn trần phòng khách sau 10 phút.", 600),
    ("Tắt đèn trần phòng khách 10 phút nữa.", 600),
    ("30 giây nữa tắt đèn trần phòng khách.", 30),
    ("10 phut nua tat den tran phong khach", 600),
])
def test_delay_is_scheduled_not_executed_now(message, seconds):
    result = _turn(PipelineDeps(), "t-a", message, LIGHT_ON)
    assert _actions(result) == []
    assert _plan(result) == [("den_chum_phong_khach", "turn_off", {})]
    assert _run_at(result) == NOW + timedelta(seconds=seconds)


def test_duration_number_is_not_a_brightness_value():
    result = _turn(PipelineDeps(), "t-num", "Tắt đèn trần phòng khách sau 10 phút.", LIGHT_ON)
    assert ("den_chum_phong_khach", "set", {"percent": 10}) not in _plan(result)


def test_clock_time_is_scheduled_at_the_next_occurrence():
    # NOW = 21:00 giờ Việt Nam, nên 19:00 tối nay đã qua → 19:00 tối mai.
    result = _turn(PipelineDeps(), "t-c", "7 giờ tối tắt đèn trần phòng khách.", LIGHT_ON)
    assert _actions(result) == []
    assert _plan(result) == [("den_chum_phong_khach", "turn_off", {})]
    assert _run_at(result) == datetime(2026, 8, 21, 12, 0, tzinfo=UTC)


def test_hours_with_gio_and_nua_is_a_delay():
    # Quy ước 1 §4.2: "2 giờ nữa" là sau 2 tiếng, khác "7 giờ tối".
    result = _turn(PipelineDeps(), "t-gio", "2 giờ nữa tắt đèn bếp.", KITCHEN_ON)
    assert _actions(result) == []
    assert _run_at(result) == NOW + timedelta(hours=2)


def test_reminder_with_delay_is_not_a_device_command():
    # §3.2: mẫu wildcard của hassil nhận nhầm câu này thành lệnh hẹn giờ.
    result = _turn(PipelineDeps(), "t-remind", "5 phút nữa nhắc tôi uống thuốc.")
    assert _actions(result) == []
    assert result.outcome in {"answer", "clarification"}


# Lỗi 14: các cách nói mơ hồ / theo ngày lọt khỏi bản sửa đầu, thiết bị chạy ngay.
@pytest.mark.parametrize("message", [
    "Một lúc nữa tắt đèn bếp",
    "Lúc nữa tắt đèn bếp",
    "Tắt đèn bếp một lúc nữa",
    "Tí xíu nữa tắt đèn bếp",
    "Đợi một lát rồi tắt đèn bếp",
    "Chờ chút rồi tắt đèn bếp",
    "Vài phút nữa tắt đèn bếp",
    "Mấy phút nữa tắt đèn bếp",
    "Ít phút nữa tắt đèn bếp",
    "Dăm phút nữa tắt đèn bếp",
    "Tắt đèn bếp sau vài phút",
    "Tối nay tắt đèn bếp",
    "Sáng mai bật đèn bếp",
    "Mai bật đèn bếp",
    "Ngày mai bật đèn bếp",
])
def test_vague_and_day_phrases_are_never_executed_now(message):
    result = _turn(PipelineDeps(), "t-14", message, KITCHEN_ON)
    assert _actions(result) == []


@pytest.mark.parametrize("message", [
    "Tăng đèn trần phòng khách một chút nữa",
    "Giảm đèn trần phòng khách thêm tí nữa",
    "Tắt đèn trần phòng khách lúc này đi",
])
def test_magnitude_and_now_phrases_are_still_executed(message):
    result = _turn(PipelineDeps(), "t-14-ok", message, LIGHT_ON)
    assert _actions(result) != []


def test_vague_later_asks_how_long():
    result = _turn(PipelineDeps(), "t-d", "Lát nữa tắt đèn trần phòng khách.", LIGHT_ON)
    assert _actions(result) == []
    assert result.outcome == "clarification"
    assert "bao lâu" in result.reply.lower()


def test_duration_form_is_not_executed_in_first_pass():
    result = _turn(PipelineDeps(), "t-b", "Bật máy lọc phòng khách 30 phút.", {"may_loc_phong_khach": {"power": "off"}})
    assert _actions(result) == []


@pytest.mark.parametrize("message", ["10 phút", "Hẹn giờ 10 phút", "mười phút"])
def test_bare_duration_is_not_a_room_question(message):
    result = _turn(PipelineDeps(), "t-e", message)
    assert _actions(result) == []
    assert result.outcome == "answer"
    assert "phòng" not in result.reply.lower()


PURIFIER_OFF = {"may_loc_phong_khach": {"power": "off"}}
DURATION = "Bật máy lọc phòng khách 30 phút."


def test_yes_after_the_question_does_it_now():
    deps = PipelineDeps()
    _turn(deps, "t-yes", DURATION, PURIFIER_OFF)
    result = _turn(deps, "t-yes", "Ừ.", PURIFIER_OFF)
    assert _actions(result) == [("may_loc_phong_khach", "turn_on", {})]


def test_no_after_the_question_does_nothing():
    deps = PipelineDeps()
    _turn(deps, "t-no", DURATION, PURIFIER_OFF)
    result = _turn(deps, "t-no", "Không.", PURIFIER_OFF)
    assert _plan(result) == []


def test_answering_how_long_schedules_the_command():
    deps = PipelineDeps()
    _turn(deps, "t-dur", "Lát nữa tắt đèn trần phòng khách.", LIGHT_ON)
    result = _turn(deps, "t-dur", "10 phút.", LIGHT_ON)
    assert _actions(result) == []
    assert _plan(result) == [("den_chum_phong_khach", "turn_off", {})]
    assert _run_at(result) == NOW + timedelta(minutes=10)


def test_past_duration_does_not_become_a_parameter():
    result = _turn(PipelineDeps(), "t-past", "Đèn trần phòng khách bật 2 tiếng rồi, tắt đi.", LIGHT_ON)
    assert _actions(result) == [("den_chum_phong_khach", "turn_off", {})]


# --- Hồi quy: phải giữ nguyên hành vi cũ --------------------------------------------
def test_regression_deferral_without_verb_is_still_a_no_op():
    result = _turn(PipelineDeps(), "r-defer", "Để đèn trần phòng khách lát nữa.")
    assert _actions(result) == []
    assert result.outcome == "answer"


def test_regression_degrees_are_still_a_setpoint():
    result = _turn(PipelineDeps(), "r-deg", "Hạ điều hoà phòng khách xuống 24 độ.",
                   {"dieu_hoa_phong_khach": {"power": "on", "temperature": 26}})
    assert _actions(result) == [("dieu_hoa_phong_khach", "set", {"temperature": 24})]


def test_regression_now_is_still_executed():
    result = _turn(PipelineDeps(), "r-now", "Tắt đèn bếp ngay bây giờ.", KITCHEN_ON)
    assert _actions(result) == [("den_bep", "turn_off", {})]


@pytest.mark.parametrize("message", [
    "tăng sáng chút nữa",  # mức độ (finding 01), không phải mốc thời gian
    "giảm đèn thêm tí nữa",
    "giờ bật cái máy mình vừa nói để lát nữa ấy",  # gọi lại việc đã hoãn
    "đặt đèn trần phòng khách 50%",
])
def test_detector_does_not_fire_on_non_temporal_phrases(message):
    from src.nlu.normalizer import analyze
    from src.nlu.temporal import detect

    nu = analyze(message)
    assert detect(nu.normalized, has_action_verb=nu.has_action_verb) is None


def test_other_sentence_after_the_question_drops_it():
    deps = PipelineDeps()
    _turn(deps, "t-other", DURATION, PURIFIER_OFF)
    _turn(deps, "t-other", "Bật đèn bếp.", {"den_bep": {"power": "off"}})
    result = _turn(deps, "t-other", "Ừ.", PURIFIER_OFF)
    assert ("may_loc_phong_khach", "turn_on", {}) not in _plan(result)
