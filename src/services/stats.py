"""Số liệu cho tab thống kê độ chính xác (yêu cầu 3, ADR-0012).

- Offline: kết quả bộ đo trong ``evals/results/*/`` (``summary.json`` + ``manifest.json``).
- Online: dữ liệu dùng thật của một hộ — lịch sử hành động, vết từng lượt, phản hồi.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.config import get_settings
from src.domain.enums import ActionStatus
from src.domain.models import ActionLog, AuditEnvelope, Device, LearningDecision, LearningFeedback
from src.services.audit import SOURCE_AGENT, SOURCE_USER

RESULTS_DIR = Path(__file__).resolve().parents[2] / "evals" / "results"
_MANUAL_SOURCES = (SOURCE_USER, "map")
# Giá trị ``outcome`` của /agent/feedback (FeedbackIn) được lưu nguyên vào LearningFeedback.kind.
_ACCEPT_KINDS = {"accepted", "helpful", "no_correction", "explicit_accept"}
_ADJUST_KINDS = {"corrected", "slight_adjustment"}
_REJECT_KINDS = {"rejected", "unhelpful", "explicit_reject"}


# ---------------------------------------------------------------------------
# Offline
# ---------------------------------------------------------------------------
def _read_run(path: Path) -> dict[str, Any] | None:
    try:
        summary = json.loads((path / "summary.json").read_text(encoding="utf-8"))
        manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not summary.get("runs_completed"):
        return None
    dataset = manifest.get("dataset") or {}
    git = manifest.get("git") or {}
    config = manifest.get("config") or {}
    return {
        "id": path.name,
        "dataset": Path(str(dataset.get("path") or "")).stem or "?",
        "split": manifest.get("split") or "?",
        "mode": config.get("mode") or "?",
        "finished_at": manifest.get("finished_at") or manifest.get("started_at"),
        "commit": str(git.get("commit") or "")[:7],
        "dirty": bool(git.get("dirty")),
        "cases": summary.get("cases", 0),
        "runs": summary.get("runs_completed", 0),
        "accuracy": summary.get("accuracy_mean"),
        "accuracy_std": summary.get("accuracy_std"),
        "latency_p50_s": summary.get("latency_p50_s"),
        "latency_p95_s": summary.get("latency_p95_s"),
        "turns_with_llm_pct": summary.get("turns_with_llm_pct"),
        "by_tag": summary.get("by_tag") or {},
    }


def offline_overview(results_dir: Path = RESULTS_DIR) -> dict[str, Any]:
    """Lần đo mới nhất của mỗi (bộ đo, tập, chế độ) và chuỗi độ chính xác theo thời gian."""
    runs = [r for p in sorted(results_dir.glob("*/")) if (r := _read_run(p)) is not None] if results_dir.exists() else []
    runs.sort(key=lambda r: str(r["finished_at"]))
    latest: dict[tuple[str, str, str], dict[str, Any]] = {}
    series: dict[str, list[dict[str, Any]]] = {}
    for run in runs:
        key = (run["dataset"], run["split"], run["mode"])
        latest[key] = run
        series.setdefault(" · ".join(key), []).append(
            {"finished_at": run["finished_at"], "accuracy": run["accuracy"], "commit": run["commit"], "dirty": run["dirty"]})
    return {
        "latest": sorted(latest.values(), key=lambda r: (r["dataset"], r["split"], r["mode"])),
        "series": series,
        "total_runs": len(runs),
    }


# ---------------------------------------------------------------------------
# Online
# ---------------------------------------------------------------------------
def _rate(num: int, den: int) -> float | None:
    return round(num / den, 4) if den else None


def _aware(ts: datetime) -> datetime:
    return ts if ts.tzinfo else ts.replace(tzinfo=UTC)


def online_overview(session: Session, *, household_id: int, days: int = 7, now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    since = now - timedelta(days=days)
    window = timedelta(minutes=get_settings().stats_correction_window_min)

    logs = list(session.scalars(
        select(ActionLog).where(ActionLog.household_id == household_id, ActionLog.created_at >= since - window)
    ))
    agent_sent = [log for log in logs if log.source == SOURCE_AGENT and _aware(log.created_at) >= since
                  and log.status in (ActionStatus.EXECUTED, ActionStatus.NO_OP, ActionStatus.FAILED)]
    agent_executed = [log for log in agent_sent if log.status == ActionStatus.EXECUTED]
    manual = [log for log in logs if log.source in _MANUAL_SOURCES]

    # Mỗi thao tác tay chỉ tính là sửa lệnh agent GẦN NHẤT trước nó trên cùng thiết bị (trong cửa sổ).
    corrected_ids: set[int] = set()
    for m in manual:
        tm = _aware(m.created_at)
        candidates = [log for log in agent_executed
                      if log.device_id == m.device_id and _aware(log.created_at) < tm <= _aware(log.created_at) + window]
        if candidates:
            corrected_ids.add(max(candidates, key=lambda log: _aware(log.created_at)).id)

    def corrected(log: ActionLog) -> bool:
        return log.id in corrected_ids

    # Phản hồi "từ chối" gắn với một lần thực thi → các thiết bị của lần đó trong cùng hội thoại.
    feedbacks = list(session.scalars(
        select(LearningFeedback).where(LearningFeedback.household_id == household_id,
                                       LearningFeedback.created_at >= since)
    ))
    rejected_ids = {f.execution_id for f in feedbacks if f.kind in _REJECT_KINDS}
    rejected_pairs: set[tuple[str, str]] = set()
    if rejected_ids:
        for decision in session.scalars(select(LearningDecision).where(LearningDecision.execution_id.in_(rejected_ids))):
            for action in decision.executed_actions or []:
                rejected_pairs.add((decision.conversation_id, str(action.get("device_slug") or "")))
    slugs = {d.id: d.slug for d in session.scalars(select(Device).where(Device.household_id == household_id))}

    def rejected(log: ActionLog) -> bool:
        return (log.conversation_id, slugs.get(log.device_id or -1, "")) in rejected_pairs

    n_corrected = sum(1 for log in agent_executed if corrected(log))
    n_as_wished = sum(1 for log in agent_executed if not corrected(log) and not rejected(log))

    envelopes = list(session.scalars(
        select(AuditEnvelope).where(AuditEnvelope.household_id == household_id, AuditEnvelope.created_at >= since)
    ))
    turns = len(envelopes)
    clarifications = sum(1 for e in envelopes if (e.envelope or {}).get("outcome") == "clarification")

    return {
        "days": days,
        "correction_window_min": int(window.total_seconds() // 60),
        "turns": turns,
        "clarification_rate": _rate(clarifications, turns),
        "agent_actions": len(agent_sent),
        "success_rate": _rate(sum(1 for log in agent_sent if log.status != ActionStatus.FAILED), len(agent_sent)),
        "executed": len(agent_executed),
        "corrected_rate": _rate(n_corrected, len(agent_executed)),
        "accuracy_as_wished": _rate(n_as_wished, len(agent_executed)),
        "feedback": {
            "accepted": sum(1 for f in feedbacks if f.kind in _ACCEPT_KINDS),
            "adjusted": sum(1 for f in feedbacks if f.kind in _ADJUST_KINDS),
            "rejected": sum(1 for f in feedbacks if f.kind in _REJECT_KINDS),
        },
    }
