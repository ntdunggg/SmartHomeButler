"""Lỗi 05 (docs/findings/05-all-in-room.md): lệnh nhóm phải đúng phạm vi người dùng nói.
Không hiểu nơi chốn thì hỏi lại, không lan ra cả nhà."""
from __future__ import annotations

from datetime import UTC, datetime

import pytest

from src.agent.pipeline import PipelineDeps
from src.iot.registry import DEVICE_SPECS
from src.services.pipeline_bridge import reason

NOW = datetime(2026, 8, 20, 14, 0, tzinfo=UTC)
LIGHTS = {d.slug: d.room for d in DEVICE_SPECS if str(getattr(d.device_type, "value", d.device_type)) == "light"}
ALL_ON = {slug: {"power": "on", "brightness": 80} for slug in LIGHTS}
KITCHEN_LIGHTS = {s for s, r in LIGHTS.items() if r == "Phòng bếp"}
KIDS_LIGHTS = {s for s, r in LIGHTS.items() if r == "Phòng ngủ con"}


def _run(message: str, **kw):
    result = reason(message=message, conversation_id="group", user_id="u", role="owner", now=NOW,
                    deps=PipelineDeps(), live_device_states=ALL_ON, **kw)
    plan = result.candidate_plan
    return result, {a.device_id for a in (plan.actions if plan else [])}


@pytest.mark.parametrize("message", ["Tắt tất cả đèn trong bếp.", "Tắt các đèn trong bếp.", "Tắt hết đèn ở bếp."])
def test_all_lights_in_bare_kitchen_stay_in_the_kitchen(message):
    _result, devices = _run(message)
    assert devices == KITCHEN_LIGHTS


@pytest.mark.parametrize("message", ["Tắt tất cả đèn ở đây.", "Bật tất cả đèn ở đây."])
def test_unknown_or_unresolved_place_asks_instead_of_whole_house(message):
    result, devices = _run(message)
    assert devices == set()
    assert result.outcome == "clarification"


def test_place_the_house_does_not_have_is_refused_not_whole_house():
    result, devices = _run("Tắt tất cả đèn ở sân thượng.")
    assert devices == set()
    assert result.outcome in {"clarification", "answer"}


def test_here_uses_the_speaker_location():
    _result, devices = _run("Bật tất cả đèn ở đây.", speaker_location="Phòng ngủ con",
                            speaker_location_source="capture_device", speaker_location_confidence=0.7)
    assert devices == KIDS_LIGHTS


@pytest.mark.parametrize("message", ["Tắt tất cả đèn.", "Tắt tất cả đèn trong nhà.", "Tắt tất cả đèn ở mọi nơi."])
def test_regression_whole_house_phrases(message):
    _result, devices = _run(message)
    assert devices == set(LIGHTS)


def test_regression_named_device_and_full_room_name():
    assert _run("Tắt đèn bếp.")[1] == {"den_bep"}
    assert _run("Tắt hết đèn phòng bếp.")[1] == KITCHEN_LIGHTS
