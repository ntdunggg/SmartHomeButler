"""Lỗi 01 (docs/findings/01-relative-magnitude.md, ADR-0007): hướng và mức độ là hai trường
riêng; một hàm duy nhất `relative_delta()` đổi (capability, hướng, mức độ) ra con số, cho cả
nhánh tường minh lẫn nhánh specialist. Bảng nấc: độ sáng 15/30/50, nhiệt độ 1/2/3."""
from __future__ import annotations

import pytest

from src.agent.perception.context_builder import build_perception
from src.agent.planning.manager import Subgoal
from src.agent.specialists.ac import ACAgent
from src.agent.specialists.lighting import LightingAgent
from src.domain.action_registry import relative_delta, resolve_delta, translate_semantic_action
from src.nlu.direction import magnitude_of


# --- Bảng từ (finding 01 §4.3) ---------------------------------------------------
@pytest.mark.parametrize("text,expected", [
    ("giảm độ sáng một chút", "slight"),
    ("giảm thêm tí", "slight"),
    ("hơi chói", "slight"),
    ("giảm nhẹ thôi", "slight"),
    ("giam do sang mot chut", "slight"),
    ("giảm độ sáng", "normal"),
    ("chói quá", "normal"),
    ("giảm thêm", "normal"),
    ("giảm độ sáng nhiều vào", "large"),
    ("giảm hẳn đi", "large"),
    ("tăng nhiệt độ lên hết cỡ", "large"),
    ("giam nhieu vao", "large"),
    ("đừng giảm nhiều", "slight"),
    ("hơi nhiều", "slight"),
    ("tính toán giúp mình", "normal"),
])
def test_magnitude_vocabulary(text, expected):
    assert magnitude_of(text) == expected


# --- Một hàm duy nhất -------------------------------------------------------------
@pytest.mark.parametrize("cap,direction,magnitude,expected", [
    ("brightness", "decrease", "slight", -15), ("brightness", "decrease", "normal", -30),
    ("brightness", "decrease", "large", -50), ("brightness", "increase", "slight", 15),
    ("temperature", "decrease", "slight", -1), ("temperature", "increase", "normal", 2),
    ("temperature", "decrease", "large", -3),
])
def test_relative_delta_reads_declared_steps(cap, direction, magnitude, expected):
    assert relative_delta(cap, direction, magnitude) == expected


def test_explicit_branch_uses_magnitude():
    name, params = translate_semantic_action("brightness", "decrease", {"magnitude": "slight"})
    assert resolve_delta(name, params, {"brightness": 80, "power": "on"}) == {"brightness": 65}
    name, params = translate_semantic_action("brightness", "decrease", {})
    assert resolve_delta(name, params, {"brightness": 80, "power": "on"}) == {"brightness": 50}


def test_relative_decrease_never_turns_the_light_off():
    name, params = translate_semantic_action("brightness", "decrease", {"magnitude": "large"})
    assert resolve_delta(name, params, {"brightness": 20, "power": "on"})["brightness"] >= 1


# --- Nhánh specialist (LLM / câu tiếp nối) ----------------------------------------
def _ctx_with(states: dict):
    _nu, ctx, _p = build_perception("x", speaker_location="Phòng khách", live_device_states=states)
    return ctx


@pytest.mark.parametrize("magnitude,expected", [("slight", 65), ("normal", 50), ("large", 30)])
def test_lighting_specialist_uses_magnitude(magnitude, expected):
    ctx = _ctx_with({"den_chum_phong_khach": {"power": "on", "brightness": 80}})
    sub = Subgoal(dimension="illumination", direction="decrease", magnitude=magnitude, room="Phòng khách",
                  anchor_device_ids=("den_chum_phong_khach",))
    prop = LightingAgent().propose(sub, ctx)
    action = next(a for a in prop.actions if a.device_id == "den_chum_phong_khach")
    assert action.target["brightness"] == expected


@pytest.mark.parametrize("magnitude,expected", [("slight", 25), ("normal", 24), ("large", 23)])
def test_ac_specialist_uses_magnitude(magnitude, expected):
    ctx = _ctx_with({"dieu_hoa_phong_khach": {"power": "on", "temperature": 26}})
    sub = Subgoal(dimension="temperature", direction="decrease", magnitude=magnitude, room="Phòng khách",
                  anchor_device_ids=("dieu_hoa_phong_khach",))
    prop = ACAgent().propose(sub, ctx)
    action = next(a for a in prop.actions if a.device_id == "dieu_hoa_phong_khach")
    assert action.target["temperature"] == expected


def test_manager_keeps_magnitude_from_token():
    from src.agent.planning.manager import _split_relative_token
    assert _split_relative_token("decrease_slight") == ("decrease", "slight")
    assert _split_relative_token("increase_large") == ("increase", "large")
    assert _split_relative_token("decrease") == ("decrease", "normal")


def test_no_op_at_bound_reports_already_at_min_or_max():
    from src.services.agent_execution import _noop_code_and_detail
    assert _noop_code_and_detail("Đèn", "set_brightness", {"delta": -15})[0] == "ALREADY_AT_MIN"
    assert _noop_code_and_detail("Đèn", "set_brightness", {"delta": 30})[0] == "ALREADY_AT_MAX"
    assert _noop_code_and_detail("Đèn", "turn_on", {})[0] == "ALREADY_IN_DESIRED_STATE"
