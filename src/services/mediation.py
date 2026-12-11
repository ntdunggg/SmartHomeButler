"""Agent hoà giải sở thích giữa những người dùng chung phòng (ADR-0006, lỗi 12; trục "cá nhân").

Quy trình MAP, phạm vi đợt này là sở thích dạng số (nhiệt độ điều hoà, độ sáng đèn):

1. Reflection: người dùng chung phòng của thiết bị (``home_room`` / ``private_room``) và sở
   thích của họ, đọc thẳng từ DB.
2. Analysis: từ 2 người trở lên, lệch quá ngưỡng → lệnh không nêu số thì đặt giá trị dung hoà
   (trung bình, làm tròn về phía tiết kiệm điện); lệnh nêu số thì giữ số và chỉ báo; đã có
   thoả thuận thì dùng lại.
3. Feedback: lưu thoả thuận; chỉnh tay hoặc 👎 ngay sau đó thì xoá.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from src.agent.harness.state_resolution import matches_expected_state
from src.config import get_settings
from src.domain.enums import ConflictType, Severity
from src.domain.models import Device, MediationAgreement, Preference, User


@dataclass(frozen=True, slots=True)
class _Rule:
    key: str
    set_action: str
    param: str
    threshold: float
    step: float
    round_up: bool  # hướng tiết kiệm điện
    unit: str


_RULES: dict[str, _Rule] = {
    "air_conditioner": _Rule("air_conditioner.temperature", "set_temperature", "temperature", 1.0, 1.0, True, "°C"),
    "light": _Rule("light.brightness", "set_brightness", "brightness", 15.0, 5.0, False, "%"),
}


def _short_name(user: User) -> str:
    parts = (user.full_name or user.username).split()
    return parts[-1] if parts else user.username


def _fmt(value: float, unit: str) -> str:
    return f"{value:g}{unit}"


def _fair_value(values: list[float], rule: _Rule) -> float:
    mean = sum(values) / len(values)
    steps = mean / rule.step
    rounded = math.ceil(steps - 1e-9) if rule.round_up else math.floor(steps + 1e-9)
    return float(rounded * rule.step)


def mediate(
    session: Session,
    *,
    household_id: int,
    actor: User,
    steps: list[dict[str, Any]],
    devices: dict[str, Device],
    explicit_value: bool,
    conversation_id: str,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Sửa các bước cần hoà giải tại chỗ; trả (xung đột, câu giải thích)."""
    conflicts: list[dict[str, Any]] = []
    notes: list[str] = []
    for step in steps:
        device = devices.get(str(step.get("device_slug") or ""))
        if device is None or not step.get("allowed", True) or device.room_id is None:
            continue
        rule = _RULES.get(str(device.device_type))
        if rule is None or step.get("action") not in ("turn_on", rule.set_action):
            continue
        residents = list(session.scalars(select(User).where(
            User.household_id == household_id,
            or_(User.home_room_id == device.room_id, User.private_room_id == device.room_id),
        )))
        prefs = {p.user_id: p.value for p in session.scalars(select(Preference).where(
            Preference.household_id == household_id, Preference.key == rule.key,
            Preference.user_id.in_([u.id for u in residents]),
        ))}
        holders = [u for u in residents if u.id in prefs]
        values = [prefs[u.id] for u in holders]
        if len(holders) < 2 or max(values) - min(values) <= rule.threshold:
            continue
        who = ", ".join(f"{_short_name(u)} thích {_fmt(prefs[u.id], rule.unit)}" for u in holders)
        members = ",".join(str(u.id) for u in sorted(holders, key=lambda u: u.id))
        conflict: dict[str, Any] = {
            "type": ConflictType.PREFERENCE.value, "severity": Severity.INFO.value, "blocking": False,
            "device_slug": device.slug, "origin": actor.full_name,
            "against": ", ".join(_short_name(u) for u in holders if u.id != actor.id),
        }
        current = dict(step.get("params") or {})
        if explicit_value and rule.param in current:
            value = float(current[rule.param])
            conflict.update(resolution="explicit_kept", message_vi=(
                f"{device.name} dùng chung: {who}. Mình làm đúng {_fmt(value, rule.unit)} như bạn yêu cầu."))
        else:
            agreement = session.scalar(select(MediationAgreement).where(
                MediationAgreement.household_id == household_id, MediationAgreement.room == device.room,
                MediationAgreement.key == rule.key, MediationAgreement.members == members))
            if agreement is not None:
                value, resolution = float(agreement.value), "agreement"
                text = f"{device.name} dùng chung: {who}. Dùng mức đã thống nhất {_fmt(value, rule.unit)}."
            else:
                value, resolution = _fair_value(values, rule), "compromise"
                text = f"{device.name} dùng chung: {who}, nên mình đặt {_fmt(value, rule.unit)} cho cả hai."
                session.add(MediationAgreement(household_id=household_id, room=device.room, key=rule.key,
                                               members=members, value=value, device_slug=device.slug,
                                               conversation_id=conversation_id))
            step["action"], step["params"] = rule.set_action, {rule.param: value}
            step["capability"] = rule.param
            step["skipped"] = matches_expected_state(rule.set_action, step["params"], dict(device.state or {}))
            step["reason_vi"] = (step.get("reason_vi") or "") + " · hoà giải sở thích"
            conflict.update(resolution=resolution, message_vi=text)
        conflicts.append(conflict)
        notes.append(conflict["message_vi"])
    return conflicts, notes


def forget_after_correction(session: Session, *, household_id: int, device_slug: str, now: datetime | None = None) -> int:
    """Người dùng chỉnh tay thiết bị ngay sau một thoả thuận → thoả thuận đó không còn đúng ý."""
    now = now or datetime.now(UTC)
    window = timedelta(minutes=get_settings().stats_correction_window_min)
    removed = 0
    for agreement in session.scalars(select(MediationAgreement).where(
            MediationAgreement.household_id == household_id, MediationAgreement.device_slug == device_slug)):
        created = agreement.created_at if agreement.created_at.tzinfo else agreement.created_at.replace(tzinfo=UTC)
        if created >= now - window:
            session.delete(agreement)
            removed += 1
    return removed


def forget_conversation(session: Session, *, household_id: int, conversation_id: str) -> int:
    """Phản hồi 👎 cho lần thực thi trong hội thoại này → xoá thoả thuận nó đã tạo."""
    result = session.execute(delete(MediationAgreement).where(
        MediationAgreement.household_id == household_id, MediationAgreement.conversation_id == conversation_id))
    return int(getattr(result, "rowcount", 0) or 0)
