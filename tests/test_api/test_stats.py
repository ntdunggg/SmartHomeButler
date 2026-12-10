"""Tab thống kê (yêu cầu 3, ADR-0012): offline từ kết quả bộ đo, online từ dữ liệu dùng thật."""
from __future__ import annotations

import json

from src.services.stats import offline_overview
from tests.test_usecases.test_usecases import _send


def _write_run(root, name, *, dataset, accuracy, finished):
    d = root / name
    d.mkdir()
    (d / "summary.json").write_text(json.dumps({
        "runs_completed": 3, "cases": 10, "accuracy_mean": accuracy, "accuracy_std": 0.0,
        "by_tag": {"timed": {"n": 3, "accuracy": 1.0}}, "latency_p50_s": 0.01, "latency_p95_s": 0.02,
        "turns_with_llm_pct": 0.0}))
    (d / "manifest.json").write_text(json.dumps({
        "dataset": {"path": f"evals/datasets/{dataset}.jsonl"}, "split": "dev", "config": {"mode": "rules"},
        "finished_at": finished, "git": {"commit": "abcdef1234", "dirty": False}}))


def test_offline_overview_keeps_latest_run_and_series(tmp_path):
    _write_run(tmp_path, "r1", dataset="timed", accuracy=0.19, finished="2026-11-17T10:00:00+00:00")
    _write_run(tmp_path, "r2", dataset="timed", accuracy=1.0, finished="2026-11-23T10:00:00+00:00")
    (tmp_path / "broken").mkdir()  # thư mục dở dang không làm hỏng tab
    data = offline_overview(tmp_path)
    assert data["total_runs"] == 2
    (latest,) = data["latest"]
    assert (latest["dataset"], latest["accuracy"], latest["commit"]) == ("timed", 1.0, "abcdef1")
    assert [p["accuracy"] for p in data["series"]["timed · dev · rules"]] == [0.19, 1.0]


async def test_online_stats_from_real_usage(client, login):
    bo = await login("bo")
    executed = await _send(client, bo, "Bật đèn chùm phòng khách.", cid="s1")
    assert executed["plan"][0]["status"] == "executed"
    await _send(client, bo, "Bật đèn ngủ bố mẹ.", cid="s2")
    await _send(client, bo, "Tắt đèn.", cid="s3")  # thiếu phòng → hỏi lại
    # Bố tự chỉnh tay đèn chùm ngay sau lệnh của agent → lệnh đó tính là bị sửa.
    resp = await client.post("/api/v1/devices/den_chum_phong_khach/control", headers=bo,
                             json={"action": "set_brightness", "params": {"brightness": 20}})
    assert resp.status_code == 200, resp.text

    data = (await client.get("/api/v1/stats/online?days=7", headers=bo)).json()
    assert data["turns"] == 3
    assert data["clarification_rate"] == round(1 / 3, 4)
    assert data["executed"] == 2 and data["success_rate"] == 1.0
    assert data["corrected_rate"] == 0.5
    assert data["accuracy_as_wished"] == 0.5


async def test_rejected_feedback_lowers_accuracy_as_wished(client, login):
    bo = await login("bo")
    body = await _send(client, bo, "Bật đèn chùm phòng khách.", cid="r1")
    assert body["execution_id"]
    fb = await client.post("/api/v1/agent/feedback", headers={**bo, "Idempotency-Key": "fb-r1"},
                           json={"execution_id": body["execution_id"], "outcome": "rejected"})
    assert fb.status_code == 200, fb.text
    data = (await client.get("/api/v1/stats/online", headers=bo)).json()
    assert data["feedback"]["rejected"] == 1
    assert data["accuracy_as_wished"] == 0.0


async def test_offline_endpoint_answers(client, login):
    bo = await login("bo")
    resp = await client.get("/api/v1/stats/offline", headers=bo)
    assert resp.status_code == 200 and "latest" in resp.json()


async def test_one_manual_change_corrects_only_the_latest_agent_action(client, login):
    bo = await login("bo")
    await _send(client, bo, "Bật đèn chùm phòng khách.", cid="c1")
    await _send(client, bo, "Đặt đèn chùm phòng khách 40%.", cid="c1")
    await client.post("/api/v1/devices/den_chum_phong_khach/control", headers=bo,
                      json={"action": "set_brightness", "params": {"brightness": 20}})
    data = (await client.get("/api/v1/stats/online", headers=bo)).json()
    assert data["executed"] == 2 and data["corrected_rate"] == 0.5
