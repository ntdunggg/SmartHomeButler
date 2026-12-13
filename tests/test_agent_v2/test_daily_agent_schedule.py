"""ADR-0014: agent hằng ngày hiểu lệnh hẹn giờ ở tầng pipeline (chưa lưu, chưa chạy).

Kết quả ``scheduled`` mang kế hoạch đã cụ thể và giờ chạy; không bao giờ là ``candidate_plan``
nên không nơi nào chạy nhầm ngay. Câu thiếu giờ hỏi lại; câu thiếu phòng nhờ nói lại đủ cả câu.
NOW = 14:00 UTC = 21:00 giờ Việt Nam.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from src.agent.pipeline import PipelineDeps
from src.iot import flow
from src.services.pipeline_bridge import reason

NOW = datetime(2026, 8, 20, 14, 0, tzinfo=UTC)
LIGHTS_ON = {"den_chum_phong_khach": {"power": "on", "brightness": 80}, "den_bep": {"power": "on"}}


def _turn(deps: PipelineDeps, cid: str, message: str, live: dict | None = None):
    return reason(
        message=message, conversation_id=cid, user_id="u", role="owner", now=NOW, deps=deps,
        live_device_states=live if live is not None else LIGHTS_ON,
    )


def _plan(result) -> list[tuple[str, str, dict]]:
    plan = result.candidate_plan
    return [(a.device_id, a.action.value, dict(a.params or {})) for a in (plan.actions if plan else [])]


def test_day_without_hour_asks_what_time_then_schedules():
    deps = PipelineDeps()
    first = _turn(deps, "d-time", "Tối nay tắt đèn bếp.")
    assert first.outcome == "clarification"
    assert "mấy giờ" in first.reply.lower()
    second = _turn(deps, "d-time", "10 giờ.")
    assert second.outcome == "scheduled"
    assert _plan(second) == [("den_bep", "turn_off", {})]
    assert datetime.fromisoformat(second.schedule["run_at"]) == datetime(2026, 8, 20, 15, 0, tzinfo=UTC)


def test_vague_amount_asks_how_long_then_schedules():
    deps = PipelineDeps()
    first = _turn(deps, "d-vague", "Vài phút nữa tắt đèn bếp.")
    assert first.outcome == "clarification" and "bao lâu" in first.reply.lower()
    second = _turn(deps, "d-vague", "5 phút")
    assert second.outcome == "scheduled"
    assert datetime.fromisoformat(second.schedule["run_at"]) == NOW + timedelta(minutes=5)


def test_missing_room_asks_to_restate_and_a_bare_room_answer_never_runs_now():
    # Không treo câu hỏi phòng: "phòng khách" ở lượt sau sẽ ghép vào lệnh đã mất phần thời gian.
    deps = PipelineDeps()
    first = _turn(deps, "d-room", "10 phút nữa tắt đèn.")
    assert first.outcome == "clarification"
    assert "nói lại" in first.reply.lower()
    second = _turn(deps, "d-room", "Phòng khách.")
    assert not (second.outcome == "candidate_plan" and _plan(second))


def test_schedule_carries_command_and_phrase():
    result = _turn(PipelineDeps(), "d-info", "Mười phút nữa tắt đèn trần phòng khách.")
    assert result.schedule["command"] == "tắt đèn trần phòng khách"
    assert result.schedule["phrase"] == "mười phút nữa"


def test_relative_change_is_fixed_to_a_target_at_schedule_time():
    # Không dùng "tăng … 2 độ": câu đó hỏng cả khi không hẹn giờ (lỗi 15).
    result = _turn(PipelineDeps(), "d-rel", "10 phút nữa tăng nhiệt độ điều hoà phòng khách.",
                   {"dieu_hoa_phong_khach": {"power": "on", "temperature": 26}})
    assert result.outcome == "scheduled"
    assert _plan(result) == [("dieu_hoa_phong_khach", "set", {"temperature": 28})]


def test_daily_agent_appears_in_the_flow():
    with flow.collect() as events:
        _turn(PipelineDeps(), "d-flow", "Mười phút nữa tắt đèn trần phòng khách.")
    steps = [e for e in events if e.get("stage") == "agent_step" and e.get("agent") == "hang_ngay"]
    assert steps and "21:10" in steps[0]["summary"]
