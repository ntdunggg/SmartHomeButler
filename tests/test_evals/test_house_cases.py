"""ADR-0011: ca của bộ đo mang nhà riêng; bộ đo đặt nhà đó làm danh mục thiết bị khi chạy ca."""
from __future__ import annotations

from evals import protocol
from evals.run import _house_catalog, _run_case

HOUSE = {"rooms": ["Hành lang"], "devices": [
    {"slug": "ha_den_hien_nha_hanh_lang", "name": "đèn hiên nhà", "room": "Hành lang", "device_type": "light"},
]}


def test_case_with_house_is_parsed_and_built_into_a_catalog():
    case = protocol.parse_case({"id": "x", "text": "bật đèn hiên nhà", "expect": {"outcome": "candidate_plan"},
                                "house": HOUSE})
    assert case.house == HOUSE
    catalog = _house_catalog(HOUSE)
    assert [d.slug for d in catalog.devices] == ["ha_den_hien_nha_hanh_lang"]
    assert "Hành lang" in catalog.rooms


def test_case_runs_against_its_own_house():
    case = protocol.parse_case({
        "id": "house-run", "text": "bật đèn hiên nhà", "house": HOUSE,
        "state": {"ha_den_hien_nha_hanh_lang": {"power": "off"}},
        "expect": {"outcome": "candidate_plan", "actions": [{"device_id": "ha_den_hien_nha_hanh_lang", "action": "turn_on"}]},
    })
    record = _run_case(case, run=1, tag="t", model_client=None, min_interval=0)
    assert record["passed"], record
