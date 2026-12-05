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
    understood = state.get("intent") or ""
    flow.append(_step(
        "understanding", "Agent hiểu câu",
        f"{'Luật tiếng Việt, không gọi LLM' if source == 'rules' else 'Có gọi LLM'}"
        + (f" · ý định: {understood}" if understood else ""),
        nlu_source=source,
    ))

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
            "decision", f"Quyết định · {who}",
            f"{_describe_action(step)} — {verdict}" + (f". Lý do: {reason}" if reason else ""),
            ok=ok, device_slug=step.get("device_slug"),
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
    flow.append(_step("reply", "Trả lời người dùng", state.get("response_vi", "")))
    return flow
