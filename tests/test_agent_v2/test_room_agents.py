"""Agent phòng (ADR-0013): mỗi việc con do agent của phòng nó xử lý; kết quả như trước;
không bao giờ đề xuất thiết bị ở phòng khác."""
from __future__ import annotations

from src.agent.perception.context_builder import build_perception
from src.agent.planning.manager import Subgoal
from src.agent.schemas import DeviceProposal, ProposalAction
from src.agent.specialists.base import Specialist
from src.agent.specialists.registry import gather_proposals
from src.agent.specialists.rooms import gather_by_room
from src.domain.enums import DeviceType
from src.iot import flow


def _ctx():
    _nu, ctx, _p = build_perception("x", speaker_location="Phòng khách")
    return ctx


SUBGOALS = [
    Subgoal(dimension="illumination", direction="decrease", room="Phòng khách"),
    Subgoal(dimension="temperature", direction="decrease", room="Phòng ngủ bố mẹ"),
    Subgoal(dimension="illumination", direction="increase", room=None),
]


def _flat(groups):
    return [[(a.device_id, a.action, dict(a.target)) for p in g for a in p.actions] for g in groups]


def test_same_result_as_before():
    ctx = _ctx()
    assert _flat(gather_by_room(SUBGOALS, ctx)) == _flat(gather_proposals(SUBGOALS, ctx))


class _Leaky(Specialist):
    """Specialist lỗi giả: đề xuất cả thiết bị ở phòng khác."""

    agent_name = "leaky"
    device_types = frozenset({DeviceType.LIGHT})
    served_dimensions = frozenset({"illumination"})

    def propose(self, subgoal, ctx, **_kwargs):
        return DeviceProposal(agent="leaky", actions=[
            ProposalAction(device_id="den_chum_phong_khach", capability="brightness", action="set", target={"brightness": 40}),
            ProposalAction(device_id="den_bep", capability="brightness", action="set", target={"brightness": 40}),
        ])


def test_room_agent_never_proposes_devices_in_another_room():
    with flow.collect() as events:
        groups = gather_by_room([SUBGOALS[0]], _ctx(), specialists=[_Leaky()])
    assert [a.device_id for p in groups[0] for a in p.actions] == ["den_chum_phong_khach"]
    step = next(e for e in events if e.get("node") == "room")
    assert step["room"] == "Phòng khách" and "den_bep" in step["summary"] and "phòng khác" in step["summary"]


def test_each_room_records_its_own_step():
    with flow.collect() as events:
        gather_by_room(SUBGOALS, _ctx())
    rooms = [e["room"] for e in events if e.get("node") == "room"]
    assert rooms == ["Phòng khách", "Phòng ngủ bố mẹ", "Toàn nhà"]
