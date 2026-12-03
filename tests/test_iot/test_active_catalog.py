"""Lỗi 03 (docs/findings/03-device-registry-db.md, ADR-0002): agent đọc kho thiết bị của hộ
theo từng lượt. Không đặt danh mục thì mặc định là nhà mẫu."""
from __future__ import annotations

from src.domain.enums import Capability, DeviceType, RiskLevel
from src.iot.registry import (
    DEMO_DEVICE_SPECS,
    DEVICE_BY_SLUG,
    ROOMS,
    DeviceCatalog,
    DeviceSpec,
    catalog_from_rows,
    spec_for,
    use_catalog,
)
from src.nlu.normalizer import analyze

STAIRS = DeviceSpec(
    slug="den_cau_thang", name="Đèn cầu thang", room="Phòng khách", device_type=DeviceType.LIGHT,
    risk_level=RiskLevel.NORMAL, capabilities=(Capability.ON_OFF, Capability.BRIGHTNESS),
    initial_state={"power": "off"}, aliases=("đèn cầu thang", "den cau thang"),
)


def test_default_catalog_is_the_demo_house():
    assert "den_cau_thang" not in DEVICE_BY_SLUG
    assert spec_for("den_chum_phong_khach") is not None
    assert "Phòng khách" in ROOMS


def test_active_catalog_is_visible_to_understanding_and_scoped():
    catalog = DeviceCatalog.of((*DEMO_DEVICE_SPECS, STAIRS))
    with use_catalog(catalog):
        assert spec_for("den_cau_thang") is STAIRS
        assert analyze("bật đèn cầu thang").matched_device_ids == ("den_cau_thang",)
    assert spec_for("den_cau_thang") is None
    assert "den_cau_thang" not in analyze("bật đèn cầu thang").matched_device_ids


class _Row:
    def __init__(self, slug, name, room, device_type="light", capabilities=("on_off", "brightness")):
        self.slug, self.name, self.room, self.device_type = slug, name, room, device_type
        self.risk_level, self.capabilities, self.state = "normal", list(capabilities), {"power": "off"}


def test_catalog_from_db_rows_keeps_demo_aliases_and_names_new_devices():
    catalog = catalog_from_rows(
        [_Row("den_chum_phong_khach", "Đèn chùm", "Phòng khách"), _Row("den_lam_viec_moi", "Đèn đọc sách", "Phòng làm việc")],
        rooms=["Phòng khách", "Phòng làm việc"],
    )
    with use_catalog(catalog):
        assert "Phòng làm việc" in ROOMS
        assert analyze("bật đèn trần phòng khách").matched_device_ids == ("den_chum_phong_khach",)
        assert analyze("tắt đèn đọc sách").matched_device_ids == ("den_lam_viec_moi",)
        assert "Phòng làm việc" in analyze("tắt đèn phòng làm việc").matched_rooms
