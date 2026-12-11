"""Năm agent theo 4 trục của thầy (ADR-0013): danh mục, gắn node pipeline → agent, và truy vết.

Mỗi node của pipeline thuộc đúng một agent. Sau khi node chạy, ``record_node`` ghi một bước
"agent nào làm gì" vào luồng thực thi (``src.iot.flow``) để màn hình luồng hiển thị (TC-16).
Phần quyết định vẫn là code tất định như trước (ADR-0001); lớp này không đổi hành vi.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from src.iot import flow


@dataclass(frozen=True, slots=True)
class AgentInfo:
    id: str
    name_vi: str
    axis_vi: str  # trục của thầy mà agent phụ trách; "" = hạ tầng
    role_vi: str


AGENTS: dict[str, AgentInfo] = {
    a.id: a
    for a in (
        AgentInfo("dieu_phoi", "Điều phối", "", "Hiểu câu, chia việc cho các agent, trả lời"),
        AgentInfo("ca_nhan", "Agent cá nhân", "Theo cá nhân", "Sở thích, bộ nhớ của từng người; hoà giải khi nhiều người muốn khác nhau"),
        AgentInfo("hang_ngay", "Agent hằng ngày", "Hằng ngày", "Thói quen theo giờ, tự động hoá, lệnh hẹn giờ"),
        AgentInfo("phong", "Agent phòng", "Theo phòng", "Chọn thiết bị trong phòng và đề xuất cách làm, tôn trọng giới hạn điện"),
        AgentInfo("cap_bac", "Agent cấp bậc", "Theo cấp bậc", "Quyền theo vai trò, duyệt, khoá trẻ em; phủ quyết đề xuất"),
    )
}

# Node pipeline → agent. Node không có ở đây (thu thập ngữ cảnh, ghi Ledger, audit) là hạ tầng
# chung, không ghi vào luồng để màn hình không bị rối.
NODE_AGENT: dict[str, str] = {
    "understand": "dieu_phoi",
    "clarify": "dieu_phoi",
    "answer": "dieu_phoi",
    "manager_plan": "dieu_phoi",
    "retrieve_memory": "ca_nhan",
    "infer_preferences": "ca_nhan",
    "rl_update": "ca_nhan",
    "memory_update": "ca_nhan",
    "specialists_aggregate": "phong",
    "energy_optimizer": "phong",
    "deterministic_validate": "cap_bac",
    "policy_gate": "cap_bac",
    "confirm": "cap_bac",
    "reject": "cap_bac",
}


def _goal_summary(view: dict[str, Any]) -> str:
    goal = view.get("semantic_goal")
    if goal is None:
        return "Chưa thành mục tiêu điều khiển"
    kind = getattr(getattr(goal, "utterance_type", None), "value", "") or str(getattr(goal, "utterance_type", ""))
    targets = list(getattr(goal, "target_device_ids", []) or [])
    hint = getattr(goal, "action_hint", None)
    parts = [f"loại câu: {kind}" if kind else "", f"hành động: {hint}" if hint else "",
             f"thiết bị: {', '.join(targets[:4])}" if targets else ""]
    return " · ".join(p for p in parts if p) or "Đã hiểu mục tiêu"


def _understand(view: dict[str, Any]) -> str:
    if view.get("requires_clarification"):
        return f"Cần hỏi lại: {view.get('clarification_question') or ''}".strip()
    return _goal_summary(view)


def _manager(view: dict[str, Any]) -> str:
    subs = list(view.get("subgoals") or [])
    if not subs:
        return "Không có việc nào cần chia"
    rooms = sorted({str(getattr(s, "room", "") or "") for s in subs if getattr(s, "room", None)})
    return f"Chia {len(subs)} việc" + (f" cho {', '.join(rooms)}" if rooms else "")


def _memory(view: dict[str, Any]) -> str:
    n_mem, n_prof = len(view.get("memory_evidence") or []), len(view.get("profile_evidence") or [])
    return f"Đọc {n_mem} ký ức, {n_prof} mục hồ sơ của người nói" if (n_mem or n_prof) else "Chưa có ký ức liên quan"


def _preferences(view: dict[str, Any]) -> str:
    dists = view.get("preference_distribution") or {}
    learned = []
    for dim, dist in dists.items():
        top = dist.top() if hasattr(dist, "top") else None
        conf = getattr(dist, "confidence", 0) or 0
        if top and conf > 0:
            learned.append(f"{dim} ưa {top[0]} (độ tin {conf:.2f})")
    return "; ".join(learned) if learned else "Chưa học được sở thích cho việc này, dùng mặc định"


def _proposals(view: dict[str, Any]) -> str:
    from src.iot.registry import spec_for

    by_room: dict[str, list[str]] = {}
    for prop in view.get("device_proposals") or []:
        for action in getattr(prop, "actions", []) or []:
            spec = spec_for(action.device_id)
            room = (spec.room if spec else "") or "chưa gán phòng"
            target = ", ".join(f"{k}={v}" for k, v in (action.target or {}).items())
            by_room.setdefault(room, []).append(f"{action.device_id} {action.action}" + (f"({target})" if target else ""))
    if not by_room:
        return "Không phòng nào có thiết bị phù hợp"
    return "; ".join(f"{room}: {', '.join(items)}" for room, items in sorted(by_room.items()))


def _energy(view: dict[str, Any]) -> str:
    plan = view.get("selected_plan")
    if plan is None:
        return "Không chọn được phương án"
    power = getattr(plan, "estimated_power_w", 0) or 0
    return f"Chọn phương án {getattr(plan, 'plan_id', '')} · ước tính {power:g} W"


def _validate(view: dict[str, Any]) -> str:
    ok = len(view.get("validated_plan") or [])
    errors = view.get("validation_errors") or []
    noops = len(view.get("dropped_noops") or [])
    parts = [f"{ok} hành động hợp lệ"]
    if noops:
        parts.append(f"{noops} không cần đổi")
    if errors:
        parts.append(f"loại {len(errors)}")
    return " · ".join(parts)


def _policy(view: dict[str, Any]) -> str:
    decision = view.get("policy_decision") or {}
    verdict = decision.get("decision") or "—"
    reasons = decision.get("reasons") or []
    return f"Quyết định: {verdict}" + (f" ({'; '.join(map(str, reasons[:2]))})" if reasons else "")


_SUMMARIES: dict[str, Callable[[dict[str, Any]], str]] = {
    "understand": _understand,
    "clarify": lambda v: f"Hỏi lại: {v.get('clarification_question') or v.get('reply') or ''}".strip(),
    "answer": lambda v: "Trả lời trực tiếp từ trạng thái nhà",
    "manager_plan": _manager,
    "retrieve_memory": _memory,
    "infer_preferences": _preferences,
    "specialists_aggregate": _proposals,
    "energy_optimizer": _energy,
    "deterministic_validate": _validate,
    "policy_gate": _policy,
    "confirm": lambda v: "Cần người có quyền duyệt trước khi chạy",
    "reject": lambda v: "Từ chối: không được phép",
}


def record_node(node: str, state: dict[str, Any], result: dict[str, Any], latency_ms: float) -> None:
    """Ghi bước của agent sở hữu ``node`` vào luồng thực thi. Không bao giờ làm hỏng pipeline."""
    agent = NODE_AGENT.get(node)
    summarize = _SUMMARIES.get(node)
    if agent is None or summarize is None:
        return
    view = {**state, **(result or {})}
    try:
        summary = summarize(view)
    except Exception:  # noqa: BLE001 - truy vết không được làm hỏng lượt xử lý
        summary = ""
    flow.record("agent_step", agent=agent, node=node, summary=summary, latency_ms=round(latency_ms, 1))
    # Câu nói về thói quen / lịch: agent hằng ngày nhận việc (trục "hằng ngày").
    if node == "understand":
        goal = view.get("semantic_goal")
        kind = str(getattr(getattr(goal, "utterance_type", None), "value", "")) if goal is not None else ""
        if kind.upper() == "ROUTINE_INTENT" or getattr(goal, "user_defined_routine", False):
            flow.record("agent_step", agent="hang_ngay", node="routine", summary="Câu nói về thói quen / lịch hằng ngày",
                        latency_ms=0.0)
