"""Agent phòng (ADR-0013, trục "theo phòng").

Mỗi phòng có một agent: nhận các việc con (subgoal) của phòng mình, giao cho các specialist
theo loại thiết bị, rồi chỉ giữ đề xuất trên thiết bị THUỘC phòng đó. Việc con không gắn phòng
(cả nhà) do agent "toàn nhà" xử lý như trước.

Bất biến: agent phòng không bao giờ đề xuất thiết bị ở phòng khác — đúng loại lỗi của lỗi 05
("tắt đèn trong bếp" tắt cả nhà) và lỗi 11 (chỉnh nhầm điều hoà phòng khác).

Kết quả trả về giữ đúng thứ tự việc con như ``gather_proposals`` nên bước gộp phương án và tối
ưu năng lượng phía sau không đổi.
"""

from __future__ import annotations

from typing import Any

from src.agent.planning.manager import Subgoal
from src.agent.schemas import DeviceProposal, RuntimeContext
from src.agent.specialists.base import Specialist
from src.agent.specialists.registry import default_specialists, proposals_for_subgoal
from src.iot import flow
from src.iot.registry import spec_for

WHOLE_HOUSE = "Toàn nhà"


class RoomAgent:
    def __init__(self, room: str | None, specialists: list[Specialist]) -> None:
        self.room = room
        self.specialists = specialists

    @property
    def label(self) -> str:
        return self.room or WHOLE_HOUSE

    def propose(
        self,
        subgoal: Subgoal,
        ctx: RuntimeContext,
        *,
        excluded: frozenset[str],
        preference: dict[str, Any] | None,
        profile: list[dict] | None,
    ) -> tuple[list[DeviceProposal], list[str]]:
        """Đề xuất cho một việc con của phòng này; trả (đề xuất, thiết bị bị loại vì khác phòng)."""
        proposals = proposals_for_subgoal(subgoal, ctx, specialists=self.specialists, excluded=excluded,
                                          preference=preference, profile=profile)
        if self.room is None:
            return proposals, []
        kept: list[DeviceProposal] = []
        dropped: list[str] = []
        for proposal in proposals:
            actions = []
            for action in proposal.actions:
                spec = spec_for(action.device_id)
                if spec is not None and spec.room and spec.room != self.room:
                    dropped.append(action.device_id)
                else:
                    actions.append(action)
            if len(actions) == len(proposal.actions):
                kept.append(proposal)
            elif actions:
                kept.append(proposal.model_copy(update={"actions": actions}))
        return kept, dropped


def _describe(proposals: list[DeviceProposal]) -> str:
    items = []
    for proposal in proposals:
        for action in proposal.actions:
            target = ", ".join(f"{k}={v}" for k, v in (action.target or {}).items())
            items.append(f"{action.device_id} {action.action}" + (f"({target})" if target else ""))
    return ", ".join(items)


def gather_by_room(
    subgoals: list[Subgoal],
    ctx: RuntimeContext,
    *,
    specialists: list[Specialist] | None = None,
    excluded: frozenset[str] = frozenset(),
    preference: dict[str, Any] | None = None,
    profile: list[dict] | None = None,
) -> list[list[DeviceProposal]]:
    """Như ``gather_proposals`` nhưng mỗi việc con do agent của phòng nó xử lý."""
    agents_list = specialists if specialists is not None else default_specialists()
    rooms: dict[str | None, RoomAgent] = {}
    groups: list[list[DeviceProposal]] = []
    report: dict[str, dict[str, list[str]]] = {}
    for subgoal in subgoals:
        room = subgoal.room or None
        agent = rooms.setdefault(room, RoomAgent(room, agents_list))
        proposals, dropped = agent.propose(subgoal, ctx, excluded=excluded, preference=preference, profile=profile)
        groups.append(proposals)
        entry = report.setdefault(agent.label, {"proposals": [], "dropped": []})
        if proposals:
            entry["proposals"].append(_describe(proposals))
        entry["dropped"].extend(dropped)
    for label, entry in report.items():
        summary = "; ".join(p for p in entry["proposals"] if p) or "Không có thiết bị phù hợp"
        if entry["dropped"]:
            summary += f" · loại {', '.join(sorted(set(entry['dropped'])))} vì ở phòng khác"
        flow.record("agent_step", agent="phong", node="room", room=label, summary=summary, latency_ms=0.0)
    return groups
