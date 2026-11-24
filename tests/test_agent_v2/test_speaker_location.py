"""Lỗi 11 (docs/findings/11-speaker-location.md): pipeline không được đoán phòng bằng cảm biến
hiện diện khi Location Resolver đã kết luận vị trí người nói mâu thuẫn."""
from __future__ import annotations

from datetime import UTC, datetime

from src.agent.pipeline import PipelineDeps
from src.services.pipeline_bridge import reason

NOW = datetime(2026, 8, 20, 14, 0, tzinfo=UTC)
ACS = {
    "dieu_hoa_phong_khach": {"power": "off", "temperature": 26},
    "dieu_hoa_phong_bo_me": {"power": "off", "temperature": 26},
    "dieu_hoa_phong_con": {"power": "off", "temperature": 26},
}
LIVING_OCCUPIED = [
    {"slug": "hien_dien_phong_khach", "name": "Hiện diện", "sensor_type": "presence", "value": 1.0, "unit": "", "room": "Phòng khách"},
    {"slug": "hien_dien_phong_bo_me", "name": "Hiện diện", "sensor_type": "presence", "value": 0.0, "unit": "", "room": "Phòng ngủ bố mẹ"},
]


def _hot(cid: str, **kw):
    return reason(message="Nóng quá.", conversation_id=cid, user_id="u", role="owner", now=NOW,
                  deps=PipelineDeps(), live_device_states=ACS, live_sensors=LIVING_OCCUPIED, **kw)


def _devices(result) -> set[str]:
    plan = result.candidate_plan
    return {a.device_id for a in (plan.actions if plan else [])}


def test_conflicting_location_is_not_replaced_by_the_occupied_room():
    result = _hot("loc-conflict", speaker_location=None, speaker_location_source="conflict")
    assert "dieu_hoa_phong_khach" not in _devices(result)
    assert result.outcome == "clarification"


def test_regression_no_location_signal_still_uses_the_single_occupied_room():
    # Quyết định 4.4 của finding 11: giữ cách đoán này khi KHÔNG có tín hiệu vị trí nào.
    result = _hot("loc-none", speaker_location=None)
    assert _devices(result) == {"dieu_hoa_phong_khach"}


def test_regression_known_location_wins():
    result = _hot("loc-known", speaker_location="Phòng ngủ bố mẹ", speaker_location_source="capture_device",
                  speaker_location_confidence=0.7)
    assert _devices(result) == {"dieu_hoa_phong_bo_me"}
