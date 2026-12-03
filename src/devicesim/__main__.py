"""Chạy tiến trình giả lập thiết bị: ``python -m src.devicesim`` (``make sim``).

Mặc định giả lập nhà mẫu cho hộ 1, nối Mosquitto theo ``MQTT_HOST`` / ``MQTT_PORT``.
"""

from __future__ import annotations

import argparse
import logging
import signal
import threading

from src.config import get_settings
from src.devicesim.node import SimulatorNode
from src.iot import mqtt_protocol as proto
from src.iot.registry import DEMO_DEVICE_SPECS


def main(argv: list[str] | None = None) -> None:
    settings = get_settings()
    parser = argparse.ArgumentParser(description="Giả lập thiết bị SmartHomeButler qua MQTT")
    parser.add_argument("--household", type=int, default=1, help="Mã hộ (mặc định 1, hộ mẫu)")
    parser.add_argument("--host", default=settings.mqtt_host)
    parser.add_argument("--port", type=int, default=settings.mqtt_port)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    node = SimulatorNode(args.household, DEMO_DEVICE_SPECS)
    transport = proto.PahoTransport(
        args.host, args.port, client_id=f"{proto.node_id(args.household)}_sim",
        username=settings.mqtt_username, password=settings.mqtt_password,
        will=(proto.availability_topic(args.household), "offline"),
    )
    node.start(transport)
    stop = threading.Event()
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    logging.getLogger(__name__).info("Giả lập đang chạy (Ctrl+C để dừng)")
    stop.wait()
    node.stop()


if __name__ == "__main__":
    main()
