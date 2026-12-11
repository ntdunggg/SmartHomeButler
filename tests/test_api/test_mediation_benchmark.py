"""Bộ đo hoà giải theo cách của MAP (finding 12, ADR-0006): 3 hộ × 4 xung đột cài sẵn.

Mỗi xung đột chấm hai việc: PHÁT HIỆN (có xung đột loại sở thích) và GIẢI QUYẾT (thiết bị ở
đúng giá trị mong đợi). Chạy hai chế độ: cách cũ (không hoà giải — như ``conflict.py`` trước
lỗi 12) và agent hoà giải. Phạm vi: sở thích dạng số (nhiệt độ điều hoà, độ sáng đèn).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pytest
from sqlalchemy import select

from src.db.session import session_scope
from src.domain.models import Preference, Room, User
from tests.test_usecases.test_usecases import _send, _state

PARENTS, KIDS, LIVING = "Phòng ngủ bố mẹ", "Phòng ngủ con", "Phòng khách"
AC_TEMP, LIGHT = "air_conditioner.temperature", "light.brightness"


@dataclass
class Conflict:
    id: str
    speaker: str
    text: str
    location: str
    device: str
    param: str
    expected: float
    prefs: dict[tuple[str, str], float] = field(default_factory=dict)   # (user, key) → giá trị
    home_rooms: dict[str, str] = field(default_factory=dict)            # user → phòng sinh hoạt
    before: tuple[str, str] | None = None                               # lượt trước (người, câu)


# Hộ 1: nhà mẫu (bố 26°C, mẹ 24°C cùng phòng ngủ bố mẹ).
# Hộ 2: hai con cùng phòng có sở thích khác nhau; một lần ba người cùng phòng.
# Hộ 3: phòng khách dùng chung (mọi người sinh hoạt ở phòng khách).
CONFLICTS = [
    Conflict("H1-1", "me", "Bật điều hoà phòng bố mẹ.", PARENTS, "dieu_hoa_phong_bo_me", "temperature", 25),
    Conflict("H1-2", "me", "Đặt điều hoà phòng bố mẹ 22 độ.", PARENTS, "dieu_hoa_phong_bo_me", "temperature", 22),
    Conflict("H1-3", "me", "Bật đèn ngủ bố mẹ.", PARENTS, "den_ngu_bo_me", "brightness", 50,
             prefs={("me", LIGHT): 30}),
    Conflict("H1-4", "bo", "Bật điều hoà phòng bố mẹ.", PARENTS, "dieu_hoa_phong_bo_me", "temperature", 25,
             before=("me", "Bật điều hoà phòng bố mẹ.")),
    Conflict("H2-1", "con_lon", "Bật điều hoà phòng con.", KIDS, "dieu_hoa_phong_con", "temperature", 26,
             prefs={("con_nho", AC_TEMP): 27}),
    Conflict("H2-2", "con_nho", "Bật điều hoà phòng con.", KIDS, "dieu_hoa_phong_con", "temperature", 26,
             prefs={("con_nho", AC_TEMP): 28, ("con_lon", AC_TEMP): 23}),
    Conflict("H2-3", "con_lon", "Đặt điều hoà phòng con 27 độ.", KIDS, "dieu_hoa_phong_con", "temperature", 27,
             prefs={("con_nho", AC_TEMP): 23}),
    Conflict("H2-4", "con_lon", "Bật điều hoà phòng con.", KIDS, "dieu_hoa_phong_con", "temperature", 26,
             prefs={("con_nho", AC_TEMP): 28, ("me", AC_TEMP): 24}, home_rooms={"me": KIDS}),
    Conflict("H3-1", "bo", "Bật điều hoà phòng khách.", LIVING, "dieu_hoa_phong_khach", "temperature", 25,
             home_rooms={"bo": LIVING, "me": LIVING}),
    Conflict("H3-2", "bo", "Bật đèn chùm phòng khách.", LIVING, "den_chum_phong_khach", "brightness", 50,
             prefs={("con_lon", LIGHT): 30}, home_rooms={"bo": LIVING, "con_lon": LIVING}),
    Conflict("H3-3", "me", "Đặt đèn chùm phòng khách 90%.", LIVING, "den_chum_phong_khach", "brightness", 90,
             prefs={("me", LIGHT): 40}, home_rooms={"bo": LIVING, "me": LIVING}),
    Conflict("H3-4", "bo", "Bật điều hoà phòng khách.", LIVING, "dieu_hoa_phong_khach", "temperature", 27,
             prefs={("con_lon", AC_TEMP): 28}, home_rooms={"bo": LIVING, "con_lon": LIVING}),
]


def _setup(case: Conflict) -> None:
    with session_scope() as s:
        users = {u.username: u for u in s.scalars(select(User))}
        rooms = {r.name: r for r in s.scalars(select(Room))}
        for username, room in case.home_rooms.items():
            users[username].home_room_id = rooms[room].id
            users[username].private_room_id = rooms[room].id
        for (username, key), value in case.prefs.items():
            user = users[username]
            pref = s.scalar(select(Preference).where(Preference.user_id == user.id, Preference.key == key))
            if pref is None:
                s.add(Preference(household_id=user.household_id, user_id=user.id, key=key, value=value))
            else:
                pref.value = value


async def _run(client, login, case: Conflict) -> tuple[bool, bool]:
    _setup(case)
    if case.before:
        who, text = case.before
        await _send(client, await login(who), text, location=case.location, cid=f"{case.id}-before")
    headers = await login(case.speaker)
    body = await _send(client, headers, case.text, location=case.location, cid=case.id)
    detected = any(c.get("type") == "preference" for c in body["conflicts"])
    value = (await _state(client, headers, case.device)).get(case.param)
    return detected, value == case.expected


@pytest.mark.parametrize("case", CONFLICTS, ids=[c.id for c in CONFLICTS])
async def test_mediator_detects_and_resolves(client, login, case):
    detected, resolved = await _run(client, login, case)
    assert detected and resolved


@pytest.mark.parametrize("case", CONFLICTS, ids=[c.id for c in CONFLICTS])
async def test_baseline_without_mediation(client, login, case, monkeypatch):
    """Cách cũ: không có agent hoà giải. Ghi kết quả để so, không khẳng định đúng."""
    import src.services.mediation as mediation

    monkeypatch.setattr(mediation, "mediate", lambda *a, **k: ([], []))
    detected, resolved = await _run(client, login, case)
    print(f"\nBASELINE {case.id} detected={detected} resolved={resolved}")
