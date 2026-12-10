"""Tab thống kê độ chính xác (yêu cầu 3, ADR-0012)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

from src.api.deps import CurrentUser, DbSession
from src.services import stats

router = APIRouter(prefix="/stats", tags=["stats"])


@router.get("/offline")
async def offline(_user: CurrentUser) -> dict[str, Any]:
    """Kết quả bộ đo: lần đo mới nhất của mỗi bộ đo và chuỗi theo thời gian."""
    return stats.offline_overview()


@router.get("/online")
async def online(user: CurrentUser, session: DbSession, days: int = Query(default=7, ge=1, le=90)) -> dict[str, Any]:
    """Độ chính xác khi dùng thật của hộ người đang đăng nhập."""
    return stats.online_overview(session, household_id=user.household_id, days=days)
