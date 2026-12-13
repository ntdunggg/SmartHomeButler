"""Lịch hẹn giờ của agent hằng ngày (ADR-0014): xem và huỷ."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, status

from src.api.deps import CurrentUser, DbSession
from src.domain.enums import Role
from src.domain.models import ScheduledCommand
from src.services import schedules

router = APIRouter(prefix="/schedules", tags=["schedules"])


@router.get("")
async def list_schedules(user: CurrentUser, session: DbSession) -> list[dict[str, Any]]:
    """Lịch đang chờ: chủ hộ thấy cả nhà, thành viên thấy lịch của mình."""
    rows = schedules.pending_for(
        session, household_id=user.household_id, user_id=None if user.role == Role.OWNER else user.id
    )
    return [schedules.to_dict(row) for row in rows]


@router.delete("/{schedule_id}")
async def cancel_schedule(schedule_id: int, user: CurrentUser, session: DbSession) -> dict[str, Any]:
    """Huỷ một lịch đang chờ. Chỉ người hẹn hoặc chủ hộ được huỷ."""
    row = session.get(ScheduledCommand, schedule_id)
    if row is None or row.household_id != user.household_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy lịch hẹn.")
    if not schedules.can_cancel(user, row):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Chỉ người hẹn hoặc chủ hộ được huỷ.")
    if not schedules.cancel(session, row):
        session.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Lịch hẹn đã chạy hoặc đã huỷ.")
    session.commit()
    session.refresh(row)
    return schedules.to_dict(row)
