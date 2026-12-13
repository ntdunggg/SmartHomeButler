"""Dựng "luồng thực thi" của một lệnh cho màn hình luồng (yêu cầu 2 của thầy).

câu nói → agent hiểu câu → quyết định và lý do (từng thiết bị) → lệnh tới thiết bị (topic,
payload) → thiết bị xác nhận (trạng thái, độ trễ) → kết quả → câu trả lời.
"""

from __future__ import annotations

from typing import Any

_STATUS_VI = {
    "executed": "Đã thực hiện",
    "failed": "Thất bại",
    "no_op": "Không cần đổi",
    "skipped": "Bỏ qua",
    "pending_approval": "Chờ chủ hộ duyệt",
    "denied": "Bị từ chối",
}


def _step(stage: str, title: str, detail: str = "", *, ok: bool | None = None, **data: Any) -> dict[str, Any]:
    return {"stage": stage, "title_vi": title, "detail_vi": detail, "ok": ok, **data}


def _agent_fields(agent_id: str) -> dict[str, Any]:
    """Agent phụ trách bước này (ADR-0013), để màn hình luồng hiển thị và nhóm theo agent."""
    from src.agent.agents import AGENTS

    info = AGENTS.get(agent_id)
    return {"agent": agent_id, "agent_vi": info.name_vi if info else agent_id,
            "axis_vi": info.axis_vi if info else ""}


def _describe_action(step: dict[str, Any]) -> str:
    params = step.get("params") or {}
    shown = ", ".join(f"{k}={v}" for k, v in params.items())
    return f"{step.get('action', '')}({shown})" if shown else str(step.get("action", ""))


def build_flow(
    *,
    message: str,
    speaker_location: str | None,
    result: dict[str, Any],
    events: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    state = result.get("state") or {}
    steps = state.get("executed") or state.get("plan") or []
    flow: list[dict[str, Any]] = [
        _step("utterance", "Câu nói", message, speaker_location=speaker_location or ""),
    ]

    source = state.get("nlu_source", "rules")
    agent_steps = [e for e in events if e.get("stage") == "agent_step"]
    understood = next((e.get("summary") for e in agent_steps if e.get("node") == "understand"), "") or (
        state.get("intent") or "")
    flow.append(_step(
        "understanding", "Hiểu câu",
        f"{'Luật tiếng Việt, không gọi LLM' if source == 'rules' else 'Có gọi LLM'}"
        + (f" · {understood}" if understood else ""),
        nlu_source=source, **_agent_fields("dieu_phoi"),
    ))
    node_title = {
        "clarify": "Hỏi lại", "answer": "Trả lời câu hỏi", "manager_plan": "Chia việc",
        "retrieve_memory": "Đọc bộ nhớ", "infer_preferences": "Sở thích đã học", "routine": "Thói quen",
        "specialists_aggregate": "Đề xuất theo phòng", "energy_optimizer": "Giới hạn điện",
        "deterministic_validate": "Kiểm tra hợp lệ", "policy_gate": "Chính sách",
        "confirm": "Cần duyệt", "reject": "Từ chối",
        "schedule": "Hẹn giờ", "schedule_saved": "Lưu lịch hẹn", "schedule_chat": "Lịch hẹn",
    }
    for event in agent_steps:
        if event.get("node") == "understand":
            continue
        extra = {"latency_ms": event["latency_ms"]} if event.get("latency_ms") else {}
        title = (f"Đề xuất · {event.get('room')}" if event.get("node") == "room"
                 else node_title.get(str(event.get("node")), str(event.get("node"))))
        flow.append(_step("agent", title,
                          str(event.get("summary") or ""), node=event.get("node"),
                          **_agent_fields(str(event.get("agent"))), **extra))
    for conflict in state.get("conflicts") or []:
        flow.append(_step("agent", "Hoà giải", str(conflict.get("message_vi") or conflict.get("detail_vi") or conflict),
                          ok=None, **_agent_fields("ca_nhan")))

    if not steps:
        flow.append(_step("decision", "Quyết định", "Không có hành động nào trên thiết bị.", ok=None))
    for step in steps:
        who = f"{step.get('device_name') or step.get('device_slug')} ({step.get('room') or 'chưa gán phòng'})"
        if step.get("requires_approval"):
            verdict, ok = "Cần chủ hộ duyệt trước khi chạy", None
        elif step.get("allowed", True):
            verdict, ok = "Được phép", True
        else:
            verdict, ok = f"Bị chặn: {step.get('deny_reason_vi') or 'không đủ quyền'}", False
        reason = step.get("reason_vi") or ""
        flow.append(_step(
            "decision", f"Quyền · {who}",
            f"{_describe_action(step)} — {verdict}" + (f". Lý do: {reason}" if reason else ""),
            ok=ok, device_slug=step.get("device_slug"), **_agent_fields("cap_bac"),
        ))

    for event in events:
        stage = event.get("stage")
        via_mqtt = event.get("transport") == "mqtt"
        common: dict[str, Any] = {"device_slug": event.get("slug"), "topic": event.get("topic") or "", "payload": event.get("payload"),
                  "transport": event.get("transport"), "request_id": event.get("request_id")}
        if "latency_ms" in event:
            common["latency_ms"] = event["latency_ms"]
        if stage == "device_command":
            detail = f"MQTT → {event.get('topic')}" if via_mqtt else "Bus trong tiến trình (chưa bật MQTT)"
            flow.append(_step("device_command", f"Gửi lệnh tới thiết bị · {event.get('slug')}", detail, **common))
        elif stage == "device_ack":
            ok = bool(event.get("ok", True))
            detail = (f"MQTT ← {event.get('topic')}" if via_mqtt else "Thiết bị ảo trong tiến trình") + (
                f" · {event['latency_ms']:g} ms" if "latency_ms" in event else "")
            flow.append(_step("device_ack", f"Thiết bị phản hồi · {event.get('slug')}", detail, ok=ok, **common))
        elif stage == "device_timeout":
            flow.append(_step("device_ack", f"Thiết bị không phản hồi · {event.get('slug')}",
                              "Quá thời gian chờ xác nhận, không coi là đã làm.", ok=False, **common))

    for step in steps:
        status = str(step.get("status") or "")
        if not status:
            continue
        flow.append(_step(
            "result", f"Kết quả · {step.get('device_name') or step.get('device_slug')}",
            f"{_STATUS_VI.get(status, status)}" + (f" — {step.get('detail_vi')}" if step.get("detail_vi") else ""),
            ok=status in ("executed", "no_op"), device_slug=step.get("device_slug"),
            state_before=step.get("state_before"), state_after=step.get("state_after"),
        ))

    if result.get("approval"):
        flow.append(_step("result", "Chờ duyệt", "Lệnh được lưu, chờ chủ hộ duyệt mới chạy.", ok=None))
    flow.append(_step("reply", "Trả lời người dùng", state.get("response_vi", ""), **_agent_fields("dieu_phoi")))
    return flow
