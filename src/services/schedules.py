"""Agent hằng ngày: lưu, xem, huỷ và chạy lệnh hẹn giờ (ADR-0014, đợt 2 của lỗi 02).

Lúc hẹn (``create``): kế hoạch đã được pipeline lập và đã chấm quyền ở ``agent_runner``; ở đây
chỉ kiểm tra giới hạn rồi lưu. Lúc tới giờ (``run_due``): giành lịch bằng một câu ``UPDATE``
có điều kiện (không chạy hai lần), rồi chạy qua ``agent_execution`` — đường an toàn kiểm tra
lại quyền theo vai trò hiện tại, khoá trẻ em, ràng buộc và trạng thái thiết bị. Lịch trễ quá
``schedule_grace_minutes`` (máy chủ tắt lúc tới giờ) không chạy bù.
"""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from zoneinfo import ZoneInfo

from sqlalchemy import CursorResult, select, update
from sqlalchemy.orm import Session

from src.agent.text import strip_diacritics
from src.config import get_settings
from src.db.session import session_scope
from src.domain.enums import Role
from src.domain.models import Notification, ScheduledCommand, User

logger = logging.getLogger(__name__)

LOCAL_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
PENDING = "pending"
_ACTIVE_FIELDS = ("device_slug", "device_name", "room", "action", "params", "capability", "reason_vi",
                  "risk_level", "notify_owner")


def as_utc(value: datetime) -> datetime:
    """SQLite trả mốc thời gian không kèm múi giờ; mọi mốc lưu đều là UTC."""
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def local_hhmm(value: datetime) -> str:
    return as_utc(value).astimezone(LOCAL_TZ).strftime("%H:%M")


def when_vi(run_at: datetime, now: datetime) -> str:
    """"10 phút nữa (lúc 21:40)", "lúc 07:00 ngày mai"."""
    run_at, now = as_utc(run_at), as_utc(now)
    seconds = int((run_at - now).total_seconds())
    local = run_at.astimezone(LOCAL_TZ)
    day = "" if local.date() == now.astimezone(LOCAL_TZ).date() else " ngày mai"
    if 0 < seconds < 3 * 3600:
        if seconds < 60:
            amount = f"{seconds} giây"
        elif seconds % 3600 == 0:
            amount = f"{seconds // 3600} tiếng"
        elif seconds >= 3600:
            amount = f"{seconds // 3600} tiếng {seconds % 3600 // 60} phút"
        else:
            amount = f"{round(seconds / 60)} phút"
        return f"{amount} nữa (lúc {local:%H:%M}{day})"
    return f"lúc {local:%H:%M}{day}"


def describe_steps(steps: list[dict[str, Any]]) -> str:
    """Việc sẽ làm, nói bằng lời: "tắt Đèn trần phòng khách", "đặt Điều hoà phòng khách 28°C"."""
    parts: list[str] = []
    for step in steps:
        name = str(step.get("device_name") or step.get("device_slug") or "")
        action = str(step.get("action") or "")
        params = dict(step.get("params") or {})
        if action == "turn_on":
            parts.append(f"bật {name}")
        elif action == "turn_off":
            parts.append(f"tắt {name}")
        elif params:
            values = ", ".join(_param_vi(k, v) for k, v in params.items())
            parts.append(f"đặt {name} {values}")
        else:
            parts.append(f"{action} {name}".strip())
    return ", ".join(parts)


def _param_vi(key: str, value: Any) -> str:
    number = f"{value:g}" if isinstance(value, int | float) else str(value)
    if key == "temperature":
        return f"{number}°C"
    if key in ("percent", "brightness", "position", "volume"):
        return f"{number}%"
    return f"{key} {number}"


def _clean_steps(steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{k: step[k] for k in _ACTIVE_FIELDS if k in step} for step in steps]


@dataclass(slots=True)
class CreateResult:
    row: ScheduledCommand | None
    error_vi: str = ""


def create(
    session: Session,
    *,
    user: User,
    conversation_id: str,
    command_text: str,
    source_text: str,
    steps: list[dict[str, Any]],
    run_at: datetime,
    now: datetime,
) -> CreateResult:
    """Lưu một lịch đang chờ. Kiểm tra giới hạn của ADR-0014 §5; không chạy gì."""
    settings = get_settings()
    run_at, now = as_utc(run_at), as_utc(now)
    if run_at - now > timedelta(hours=settings.schedule_max_ahead_hours):
        return CreateResult(None, f"Mình chỉ hẹn được trong vòng {settings.schedule_max_ahead_hours} giờ tới thôi.")
    if run_at <= now:
        return CreateResult(None, "Mốc giờ đó đã qua rồi, bạn nói lại giờ khác giúp mình nhé.")
    if len(pending_for(session, household_id=user.household_id)) >= settings.schedule_max_pending:
        return CreateResult(None, f"Nhà mình đang có {settings.schedule_max_pending} lịch hẹn chờ chạy, "
                                  "bạn huỷ bớt rồi hẹn thêm nhé.")
    row = ScheduledCommand(
        household_id=user.household_id,
        created_by_id=user.id,
        conversation_id=conversation_id,
        command_text=command_text,
        source_text=source_text,
        steps=_clean_steps(steps),
        run_at=run_at,
        status=PENDING,
    )
    session.add(row)
    session.flush()
    return CreateResult(row)


def pending_for(session: Session, *, household_id: int, user_id: int | None = None) -> list[ScheduledCommand]:
    query = select(ScheduledCommand).where(
        ScheduledCommand.household_id == household_id, ScheduledCommand.status == PENDING
    )
    if user_id is not None:
        query = query.where(ScheduledCommand.created_by_id == user_id)
    return list(session.scalars(query.order_by(ScheduledCommand.run_at)))


def can_cancel(user: User, row: ScheduledCommand) -> bool:
    return row.household_id == user.household_id and (row.created_by_id == user.id or user.role == Role.OWNER)


def cancel(session: Session, row: ScheduledCommand) -> bool:
    claimed = cast(CursorResult[Any], session.execute(
        update(ScheduledCommand)
        .where(ScheduledCommand.id == row.id, ScheduledCommand.status == PENDING)
        .values(status="cancelled", finished_at=datetime.now(UTC))
        .execution_options(synchronize_session=False)
    ))
    session.expire(row)
    return claimed.rowcount == 1


def to_dict(row: ScheduledCommand, *, now: datetime | None = None) -> dict[str, Any]:
    return {
        "id": row.id,
        "created_by_id": row.created_by_id,
        "command_text": row.command_text,
        "source_text": row.source_text,
        "summary_vi": describe_steps(list(row.steps or [])),
        "run_at": as_utc(row.run_at).isoformat(),
        "run_at_local": local_hhmm(row.run_at),
        "status": row.status,
        "result_detail": row.result_detail,
    }


# ---------------------------------------------------------------------------
# Xem / huỷ bằng lời
# ---------------------------------------------------------------------------
_NOUN = r"(?:hen gio|lich hen|lenh hen)"
_ALL = r"(?:het|tat ca|toan bo|moi|cac|nhung)"
_VERB = r"(?:huy|xoa|dung|ngung|tat|(?<!toan )bo)"  # "toàn bộ hẹn giờ" không phải "bỏ hẹn giờ"
_LIST = re.compile(
    r"\b(?:(?:dang|co)\s+hen(?:\s+gio)?\s+(?:gi|nhung gi|cai gi|nao)"
    rf"|(?:xem|liet ke|cho (?:minh|toi|em) (?:xem|biet))\s+(?:{_ALL}\s+)*{_NOUN}"
    r"|co\s+(?:lich hen|hen gio)\s+(?:nao|gi)"
    r"|(?:lich hen|hen gio)\s+(?:dang co|hien tai|con)\b)"
)
# "đừng" và "dừng" bỏ dấu giống nhau: "đừng/không huỷ hẹn giờ" phải nhận ra TRƯỚC khi tìm lệnh huỷ.
_KEEP_TIMER = re.compile(rf"\b(?:dung|khong|khoan|chua)\s+(?:co\s+)?{_VERB}\s+(?:(?:{_ALL}|cai)\s+)*{_NOUN}\b")
_PAUSE_TIMER = re.compile(rf"\b(?:tam\s+(?:dung|ngung)|hoan)\s+(?:(?:{_ALL}|cai)\s+)*{_NOUN}\b")
_CANCEL_TIMER = re.compile(
    rf"\b(?:{_VERB}\s+(?P<all>(?:{_ALL}\s+)+)?(?:cai\s+)?{_NOUN}|(?:huy|xoa|khoi|khong can|(?<!toan )bo)\s+hen(?:\s+gio)?)\b(?P<rest>.*)$"
)
_CANCEL_COMMAND = re.compile(
    r"^(?:thoi\s+)?(?:(?:khoi|khong can|dung)\s+(?P<a>.+?)\s+nua"
    r"|(?:huy|bo)\s+(?:cai\s+|viec\s+)?lenh\s+(?P<b>.+?))\s*(?:nhe|nha|di|a)?\s*[.!?]*$"
)
_WORDS = re.compile(r"[a-z0-9]+")
_FILLER = frozenset({"cai", "nhe", "nha", "di", "a", "nua", "lenh", "hen", "gio", "viec", "do"})
_REST_ALL = re.compile(r"^\s*(?:di\s+)?(?:het|tat ca|toan bo)\b")
# Từ đệm sau "huỷ hẹn giờ"; còn chữ nào khác thì người nói đang chỉ một lịch cụ thể.
_REST_FILLER = _FILLER | {
    "het", "tat", "ca", "toan", "bo", "giup", "ho", "cho", "minh", "toi", "em", "anh", "chi", "ban", "voi", "luon",
    "ngay", "thoi", "roi", "vua", "moi", "nay", "kia", "cua", "luc", "dat", "gan", "nhat", "cuoi", "cung", "duoc",
    "khong", "nhi", "dum", "lai", "truoc",
}


@dataclass(frozen=True, slots=True)
class ChatReply:
    reply_vi: str
    cancelled_ids: tuple[int, ...] = ()


def _row_words(row: ScheduledCommand) -> set[str]:
    words = set(_WORDS.findall(strip_diacritics(row.command_text.lower())))
    return words | set(_WORDS.findall(strip_diacritics(describe_steps(list(row.steps or [])).lower())))


def _matches(target: str, row: ScheduledCommand) -> bool:
    wanted = set(_WORDS.findall(target)) - _FILLER
    return bool(wanted) and wanted <= _row_words(row)


def _named_rows(rest: str, rows: list[ScheduledCommand]) -> list[ScheduledCommand] | None:
    """Lịch được nêu sau "huỷ hẹn giờ …" (thiết bị, việc, hoặc giờ chạy). ``None`` = không nêu lịch nào."""
    # "tắt" vừa là việc vừa nằm trong "tất cả": giữ lại khi còn chữ khác để không khớp nhầm lịch bật.
    words = set(_WORDS.findall(rest))
    if not words - _REST_FILLER:
        return None
    wanted = (words - _REST_FILLER) | ({"tat"} & words)
    out = []
    for row in rows:
        hour, minute = local_hhmm(row.run_at).split(":")
        clock = {hour, str(int(hour)), str(int(hour) % 12), minute, str(int(minute))}
        if wanted <= _row_words(row) | clock:
            out.append(row)
    return out


def _lines(rows: list[ScheduledCommand]) -> str:
    return "\n".join(f"- lúc {local_hhmm(r.run_at)}: {describe_steps(list(r.steps or []))}" for r in rows)


def handle_chat(session: Session, *, user: User, message: str, now: datetime) -> ChatReply | None:
    """Câu xem / huỷ lịch hẹn. ``None`` = không phải, để pipeline xử lý như thường.

    "huỷ hẹn giờ" huỷ lịch gần nhất của người nói; "huỷ mọi / các hẹn giờ" huỷ mọi lịch của người nói;
    "huỷ hẹn giờ tắt đèn bếp" chỉ huỷ lịch được nêu, không khớp thì hỏi lại chứ không đoán.
    "thôi khỏi tắt đèn bếp nữa" huỷ lịch có cùng thiết bị và hành động — chỉ khi khớp một lịch đang
    chờ, không thì là lệnh bình thường.
    """
    folded = strip_diacritics(message.lower()).strip()
    mine = pending_for(session, household_id=user.household_id, user_id=user.id)
    visible = pending_for(session, household_id=user.household_id) if user.role == Role.OWNER else mine
    if _LIST.search(folded):
        if not visible:
            return ChatReply("Hiện không có lịch hẹn nào đang chờ.")
        return ChatReply("Đang có các lịch hẹn:\n" + _lines(visible))
    if _KEEP_TIMER.search(folded):
        return ChatReply("Dạ, mình giữ nguyên lịch hẹn." if visible else "Hiện không có lịch hẹn nào đang chờ.")
    if _PAUSE_TIMER.search(folded):
        if not visible:
            return ChatReply("Hiện không có lịch hẹn nào đang chờ.")
        return ChatReply("Mình chưa tạm dừng được lịch hẹn nên lịch vẫn chạy đúng giờ. "
                         "Muốn bỏ hẳn thì nói \"huỷ hẹn giờ\" nhé.")
    timer = _CANCEL_TIMER.search(folded)
    if timer is not None:
        rest = timer.group("rest") or ""
        named = _named_rows(rest, visible)
        if named:
            return _cancel_rows(session, named)
        if named is not None and visible:
            return ChatReply("Mình không thấy lịch hẹn nào như vậy nên chưa huỷ gì. Đang có:\n" + _lines(visible))
        others = [r for r in visible if r.created_by_id != user.id]
        still = "Trong nhà vẫn còn lịch hẹn của người khác:\n" + _lines(others) if others else ""
        if not mine:
            return ChatReply("Hiện bạn không có lịch hẹn nào để huỷ." + (f" {still}" if still else ""))
        if timer.group("all") or _REST_ALL.search(rest):
            reply = _cancel_rows(session, mine)
            return ChatReply(f"{reply.reply_vi} {still}", reply.cancelled_ids) if still else reply
        return _cancel_rows(session, [max(mine, key=lambda r: (as_utc(r.created_at or r.run_at), r.id))])
    command = _CANCEL_COMMAND.match(folded)
    if command is not None:
        target = command.group("a") or command.group("b") or ""
        candidates = visible
        matched = [r for r in candidates if _matches(target, r)]
        if matched:
            return _cancel_rows(session, matched)
    return None


def still_pending_note(session: Session, *, user: User, message: str) -> str:
    """Câu nối thêm khi pipeline hiểu một câu có chữ "hẹn" là huỷ thao tác mà lịch vẫn đang chờ."""
    if not re.search(r"\bhen\b", strip_diacritics(message.lower())):
        return ""
    rows = pending_for(session, household_id=user.household_id,
                       user_id=None if user.role == Role.OWNER else user.id)
    if not rows:
        return ""
    return " Lịch hẹn vẫn còn, muốn bỏ thì nói \"huỷ hẹn giờ\":\n" + _lines(rows)


def _cancel_rows(session: Session, rows: list[ScheduledCommand]) -> ChatReply:
    done: list[ScheduledCommand] = []
    for row in rows:
        summary = describe_steps(list(row.steps or []))
        when = local_hhmm(row.run_at)
        if cancel(session, row):
            done.append(row)
            row_text = f"{summary} lúc {when}"
            setattr(row, "_summary", row_text)
    session.commit()
    if not done:
        return ChatReply("Lịch hẹn đó đã chạy hoặc đã huỷ rồi.")
    texts = [getattr(r, "_summary", "") for r in done]
    return ChatReply("Dạ, mình đã huỷ hẹn: " + "; ".join(texts) + ".", tuple(r.id for r in done))


# ---------------------------------------------------------------------------
# Chạy lịch tới hạn
# ---------------------------------------------------------------------------
def _claim(session: Session, schedule_id: int) -> bool:
    claimed = cast(CursorResult[Any], session.execute(
        update(ScheduledCommand)
        .where(ScheduledCommand.id == schedule_id, ScheduledCommand.status == PENDING)
        .values(status="running")
        .execution_options(synchronize_session=False)
    ))
    session.commit()
    return claimed.rowcount == 1


def _notify(session: Session, row: ScheduledCommand, kind: str, message_vi: str) -> dict[str, Any] | None:
    if row.created_by_id is None:
        return None
    session.add(Notification(
        household_id=row.household_id,
        recipient_id=row.created_by_id,
        actor_id=row.created_by_id,
        notification_type=kind,
        data={"schedule_id": row.id},
        message_vi=message_vi,
    ))
    return {"type": "schedule_result", "schedule_id": row.id, "status": row.status, "message_vi": message_vi}


async def _push(household_id: int, user_id: int | None, payload: dict[str, Any] | None) -> None:
    if payload is None or user_id is None:
        return
    try:
        from src.api import ws

        await ws.notify_agent_event(household_id, user_id, payload)
    except Exception:  # noqa: BLE001 - báo qua WebSocket không được làm hỏng việc đã chạy
        logger.exception("Không đẩy được kết quả lịch hẹn %s", payload.get("schedule_id"))


async def _run_one(schedule_id: int, now: datetime) -> bool:
    from src.iot.registry import use_catalog
    from src.services import context as context_service
    from src.services.agent_execution import ExecutionContext, agent_execution

    settings = get_settings()
    with session_scope() as session:
        if not _claim(session, schedule_id):
            return False
        row = session.get(ScheduledCommand, schedule_id)
        if row is None:
            return False
        summary = describe_steps(list(row.steps or []))
        late = now - as_utc(row.run_at)
        if late > timedelta(minutes=settings.schedule_grace_minutes):
            row.status, row.finished_at = "expired", now
            row.result_detail = f"Trễ {int(late.total_seconds() // 60)} phút nên không chạy bù."
            payload = _notify(session, row, "schedule_expired",
                              f"Lịch hẹn {local_hhmm(row.run_at)} ({summary}) đã quá giờ khi máy chủ chạy lại, "
                              "mình không chạy bù.")
            session.commit()
            await _push(row.household_id, row.created_by_id, payload)
            return True
        user = session.get(User, row.created_by_id) if row.created_by_id is not None else None
        if user is None:
            row.status, row.finished_at, row.result_detail = "failed", now, "Không còn người hẹn."
            session.commit()
            return True
        steps = list(row.steps or [])
        catalog = context_service.device_catalog(session, household_id=row.household_id)
        with use_catalog(catalog):
            actions = agent_execution.normalize_actions(steps)
            result = await agent_execution.execute(
                session,
                actions=actions,
                context=ExecutionContext(
                    household_id=row.household_id,
                    requester_id=user.id,
                    actor_id=user.id,
                    source="schedule",
                    origin_source="schedule",
                    command_text=row.source_text or row.command_text,
                    conversation_id=row.conversation_id,
                    original_plan=steps,
                    audit_context={"schedule_id": row.id, "run_at": as_utc(row.run_at).isoformat(),
                                   "policy_decision": {"decision": "SCHEDULED"}},
                ),
            )
        ok = result.status in ("SUCCESS", "PARTIAL_SUCCESS", "NO_OP")
        details = "; ".join(a.detail_vi.rstrip(". ") for a in result.actions if a.detail_vi)
        row.status, row.finished_at, row.result_detail = ("done" if ok else "failed"), now, details
        message = (f"Đã chạy lịch hẹn {local_hhmm(row.run_at)}: {details or summary}." if ok
                   else f"Lịch hẹn {local_hhmm(row.run_at)} ({summary}) không chạy được: {details}")
        payload = _notify(session, row, "schedule_done" if ok else "schedule_failed", message)
        session.commit()
        await _push(row.household_id, row.created_by_id, payload)
        return True


async def run_due(*, now: datetime | None = None) -> int:
    """Chạy mọi lịch đã tới hạn; trả số lịch đã xử lý (chạy, lỗi hoặc bỏ vì trễ)."""
    now = as_utc(now or datetime.now(UTC))
    with session_scope() as session:
        due = list(session.scalars(
            select(ScheduledCommand.id)
            .where(ScheduledCommand.status == PENDING, ScheduledCommand.run_at <= now)
            .order_by(ScheduledCommand.run_at)
        ))
    handled = 0
    for schedule_id in due:
        try:
            handled += int(await _run_one(schedule_id, now))
        except Exception:  # noqa: BLE001 - một lịch lỗi không được chặn các lịch khác
            logger.exception("Lịch hẹn %s lỗi khi chạy", schedule_id)
            with session_scope() as session:
                session.execute(update(ScheduledCommand).where(ScheduledCommand.id == schedule_id)
                                .values(status="failed", finished_at=now, result_detail="Lỗi khi chạy."))
    return handled


class ScheduleRunner:
    """Vòng nền của agent hằng ngày: mỗi ``schedule_tick_seconds`` giây chạy các lịch tới hạn."""

    def __init__(self) -> None:
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        settings = get_settings()
        if not settings.schedule_enabled or self._task is not None:
            return
        self._task = asyncio.create_task(self._loop(settings.schedule_tick_seconds))
        logger.info("Agent hằng ngày: quét lịch hẹn mỗi %ss", settings.schedule_tick_seconds)

    async def stop(self) -> None:
        if self._task is None:
            return
        self._task.cancel()
        try:
            await self._task
        except asyncio.CancelledError:
            pass
        self._task = None

    async def _loop(self, interval: float) -> None:
        while True:
            try:
                await run_due()
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - một vòng lỗi không được giết vòng nền
                logger.exception("Vòng quét lịch hẹn gặp lỗi")
            await asyncio.sleep(interval)


runner = ScheduleRunner()
