"""Lỗi 17 (docs/findings/17-cold-turns-on-cooling.md): câu than phiền nhiệt độ phải đổi theo
chiều người dùng nói. Cảm biến không được đảo chiều, cảm biến ngoài trời không phải nhiệt độ
phòng, và "lạnh" không được bật điều hoà đang tắt."""
from __future__ import annotations

from datetime import UTC, datetime

from src.agent.perception.context_builder import build_perception
from src.agent.pipeline import PipelineDeps
from src.agent.understanding.environment_goal import repair_environment_goal
from src.core.interfaces import DeviceSelector
from src.nlu.schemas import DesiredOutcome, SemanticGoal
from src.services.pipeline_bridge import reason

NOW = datetime(2026, 8, 20, 14, 0, tzinfo=UTC)
ROOM = "Phòng ngủ bố mẹ"
AC = "dieu_hoa_phong_bo_me"


def _sensor(value: float, room: str) -> dict:
    return {"slug": "t", "name": "Nhiệt độ", "sensor_type": "temperature", "value": value, "unit": "°C", "room": room}


def _plan(message: str, ac_state: dict, sensors: list[dict]):
    result = reason(
        message=message, conversation_id="thermal", user_id="u", role="owner", now=NOW, deps=PipelineDeps(),
        live_device_states={AC: ac_state}, live_sensors=sensors,
        speaker_location=ROOM, speaker_location_source="capture_device", speaker_location_confidence=0.7,
    )
    plan = result.candidate_plan
    return [(a.device_id, a.action.value, dict(a.params or {})) for a in (plan.actions if plan else [])]


def _temperature(actions) -> float:
    (_, _, params), = [a for a in actions if a[0] == AC]
    return float(params["temperature"])


def test_cold_complaint_raises_temperature_even_if_outdoor_sensor_is_hot():
    actions = _plan("Lạnh quá.", {"power": "on", "temperature": 22}, [_sensor(28, "")])
    assert _temperature(actions) > 22


def test_cold_complaint_raises_temperature_even_if_room_sensor_is_hot():
    actions = _plan("Lạnh quá.", {"power": "on", "temperature": 22}, [_sensor(28, ROOM)])
    assert _temperature(actions) > 22


def test_hot_complaint_lowers_temperature_even_if_room_sensor_is_cold():
    actions = _plan("Nóng quá.", {"power": "on", "temperature": 24}, [_sensor(20, ROOM)])
    assert _temperature(actions) < 24


def test_cold_complaint_does_not_turn_on_an_air_conditioner_that_is_off():
    assert _plan("Lạnh quá.", {"power": "off", "temperature": 26}, []) == []
    assert _plan("Rét quá.", {"power": "off", "temperature": 26}, [_sensor(28, "")]) == []


def test_outdoor_temperature_is_not_used_as_room_temperature():
    text = "Nhiệt độ phòng ngủ bố mẹ đang không dễ chịu."
    nu, ctx, _ = build_perception(text, now=NOW, focus_room=ROOM, live_sensors=[_sensor(31, "")])
    goal = SemanticGoal(
        intent="request_control", raw_utterance=text, confidence=0.9,
        desired_outcomes=[DesiredOutcome(selector=DeviceSelector(domain="climate"))],
    )
    repaired = repair_environment_goal(goal, nu=nu, ctx=ctx)
    assert repaired.desired_outcomes[0].relative_change == {}
    assert repaired.desired_outcomes[0].perceived_state != "hot"


def test_regression_hot_complaint_still_cools():
    actions = _plan("Nóng quá.", {"power": "off", "temperature": 26}, [_sensor(28, "")])
    assert _temperature(actions) <= 26
