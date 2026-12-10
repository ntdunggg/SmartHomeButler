"""Chuyển test tiếng Việt của Home Assistant thành bộ đo KHÔNG ánh xạ (ADR-0011).

Khác ``convert_ha_vi.py``: không thay tên thiết bị/khu vực sang nhà demo. Mỗi file test của HA
có khai báo ``entities`` trở thành một "nhà" riêng (trường ``house`` của ca) với đúng tên thiết
bị và khu vực của HA; bộ đo đặt nhà đó làm danh mục thiết bị trong lúc chạy ca (lỗi 03). Nhờ
vậy đo được điều lỗi 03 hứa: agent hiểu thiết bị mang tên nó CHƯA TỪNG thấy.

File không khai báo thiết bị (ví dụ ``area_domain``: "tắt đèn trong bếp") bị bỏ qua: HA chỉ
kiểm tra nhận đúng ý định, không có thiết bị nào để điều khiển, nên không chấm công bằng được.

Dùng::

    git clone https://github.com/OHF-Voice/intents.git /tmp/intents
    git -C /tmp/intents checkout b1e9b989
    .venv/bin/python -m evals.convert_ha_vi_native /tmp/intents
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import subprocess
from pathlib import Path
from typing import Any

import yaml

from evals.convert_ha_vi import NotInHomeError, SkipCaseError, _norm, expectation

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "datasets" / "ha_vi_native.jsonl"

# Loại thiết bị theo domain/device_class của HA. Khác bảng ánh xạ nhà demo: ở đây chỉ cần loại
# có trong thư viện thiết bị của SmartHomeButler, không cần nhà demo có sẵn.
_DOMAINS: dict[str, list[str] | None] = {
    "light": ["light"], "climate": ["air_conditioner"], "lock": ["door_lock"], "vacuum": ["vacuum"],
    "fan": ["fan"], "media_player": ["tv", "speaker"], "cover": ["curtain"],
    "switch": None, "valve": None, "scene": None, "script": None, "sensor": None,
}
_COVER_CLASSES: dict[str, list[str] | None] = {
    "window": ["window"], "curtain": ["curtain"], "blind": ["curtain"], "shade": ["curtain"],
    "garage": ["garage_door"], "door": None, "gate": None,
}


def _slug(*parts: str) -> str:
    import unicodedata

    text = "_".join(p for p in parts if p)
    folded = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    folded = "".join(c for c in folded if unicodedata.category(c) != "Mn").lower()
    return "ha_" + re.sub(r"[^a-z0-9]+", "_", folded).strip("_")


def _in_library(device_type: str) -> bool:
    """Loại có khuôn trong thư viện thiết bị (``template_for``) thì mới dựng được thiết bị."""
    from src.domain.enums import DeviceType
    from src.iot.registry import template_for

    return template_for(DeviceType(device_type)) is not None


def _device_type(entity: dict[str, Any]) -> str | None:
    domain, device_class = entity.get("domain"), entity.get("device_class")
    types = _COVER_CLASSES.get(device_class) if domain == "cover" and device_class else _DOMAINS.get(domain or "")
    if not types:
        return None
    if domain == "media_player":
        dtype = "speaker" if re.search(r"(?<!\w)loa(?!\w)", _norm(entity["name"])) else "tv"
    else:
        dtype = types[0]
    return dtype if _in_library(dtype) else None


class NativeHouse:
    """Một file test của HA = một nhà. Cùng giao diện với ``convert_ha_vi.Mapper``."""

    def __init__(self, entities: list[dict[str, Any]], areas: list[str]) -> None:
        self.rooms = list(dict.fromkeys([*areas, *(e["area"] for e in entities if e.get("area"))]))
        self.devices: list[dict[str, Any]] = []
        self.by_entity: dict[str, str | None] = {}
        for ent in entities:
            dtype = _device_type(ent)
            key = f"{_norm(ent['name'])}|{_norm(ent.get('area') or '')}"
            if dtype is None:
                self.by_entity[key] = None
                continue
            slug = _slug(ent["name"], ent.get("area") or "")
            self.by_entity[key] = slug
            if all(d["slug"] != slug for d in self.devices):
                self.devices.append({"slug": slug, "name": ent["name"], "room": ent.get("area") or "",
                                     "device_type": dtype})
        self.catalog = {d["slug"]: {"room": d["room"], "type": d["device_type"], "aliases": [_norm(d["name"])]}
                        for d in self.devices}

    def area(self, name: str) -> dict[str, Any]:
        for room in self.rooms:
            if _norm(room) == _norm(name):
                return {"room": room}
        raise NotInHomeError(f"khu vực không có trong nhà của file: {name}")

    def entity(self, name: str, area: str | None) -> dict[str, Any]:
        for key, slug in self.by_entity.items():
            ent_name, ent_area = key.split("|")
            if ent_name == _norm(name) and (area is None or not ent_area or ent_area == _norm(area)):
                if slug is None:
                    raise NotInHomeError(f"loại thiết bị chưa có trong thư viện: {name}")
                return {"device": slug}
        raise SkipCaseError(f"slot name không khớp entities của file: {name}")

    def types(self, domain: str | None, device_class: str | None) -> list[str]:
        types = _COVER_CLASSES.get(device_class) if domain == "cover" and device_class else _DOMAINS.get(domain or "")
        types = [t for t in types or [] if _in_library(t)]
        if not types:
            raise NotInHomeError(f"loại thiết bị chưa có trong thư viện: {domain}/{device_class}")
        return types

    def devices_in(self, room: str | None, types: list[str]) -> list[str]:
        return sorted(s for s, d in self.catalog.items() if d["type"] in types and (room is None or d["room"] == room))

    def house(self) -> dict[str, Any]:
        return {"rooms": self.rooms, "devices": self.devices}


def convert(tests_dir: Path) -> tuple[list[dict[str, Any]], collections.Counter[str], collections.Counter[str], int]:
    cases: list[dict[str, Any]] = []
    skipped: collections.Counter[str] = collections.Counter()
    invalid: collections.Counter[str] = collections.Counter()
    total = 0
    for path in sorted(tests_dir.rglob("*.yaml")):
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        entities = doc.get("entities") or []
        n_sentences = sum(len(b.get("sentences") or []) for b in doc.get("tests") or [])
        if not entities:
            skipped["file không khai báo thiết bị (HA chỉ kiểm tra ý định)"] += n_sentences
            total += n_sentences
            continue
        intent = path.parent.name
        house = NativeHouse(entities, [a["name"] for a in doc.get("areas") or []])
        for b_idx, block in enumerate(doc.get("tests") or []):
            slots = block.get("slots") or {}
            for s_idx, sentence in enumerate(block.get("sentences") or []):
                total += 1
                reason = None
                try:
                    expect, state, tags = expectation(intent, slots, entities, house,  # type: ignore[arg-type]
                                                      text=sentence, stem=path.stem)
                except NotInHomeError as exc:
                    reason = str(exc)
                    invalid[reason] += 1
                    expect, state, tags = {"outcome": ["answer", "no_action"], "actions": []}, {}, ["invalid_target"]
                except SkipCaseError as exc:
                    skipped[str(exc)] += 1
                    continue
                case: dict[str, Any] = {
                    "id": f"ha-vi-native/{intent}/{path.stem}/{b_idx}/{s_idx}",
                    "tags": ["ha_vi_native", intent, *tags],
                    "text": sentence,
                    "expect": expect,
                    "house": house.house(),
                    "source": {"file": f"tests/vi/{intent}/{path.name}", "sentence": sentence, "slots": slots,
                               **({"invalid_reason": reason} if reason else {})},
                }
                if state:
                    case["state"] = state
                cases.append(case)
    return cases, skipped, invalid, total


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("intents_repo", type=Path, help="Thư mục clone của OHF-Voice/intents")
    p.add_argument("--output", type=Path, default=OUTPUT)
    args = p.parse_args(argv)
    commit = subprocess.run(["git", "-C", str(args.intents_repo), "rev-parse", "--short", "HEAD"],
                            capture_output=True, text=True).stdout.strip() or "không rõ"
    cases, skipped, invalid, total = convert(args.intents_repo / "tests" / "vi")
    header = [
        "# Sinh tự động bởi evals/convert_ha_vi_native.py — KHÔNG sửa tay (ADR-0011).",
        f"# Nguồn: OHF-Voice/intents (https://github.com/OHF-Voice/intents) commit {commit}, tests/vi.",
        "# Giấy phép câu gốc: CC-BY-4.0 (https://creativecommons.org/licenses/by/4.0/). Câu GIỮ NGUYÊN;",
        "# mỗi ca mang nhà riêng (trường house) dựng từ entities/areas của file test HA, không ánh xạ.",
        f"# Tổng {total} câu · chuyển được {len(cases)} (trong đó {sum(invalid.values())} là lệnh không hợp lệ,"
        f" tag invalid_target) · bỏ qua {total - len(cases)}.",
        "# Lệnh không hợp lệ:",
        *[f"#   {n:3d}  {reason}" for reason, n in invalid.most_common()],
        "# Bỏ qua:",
        *[f"#   {n:3d}  {reason}" for reason, n in skipped.most_common()],
    ]
    with args.output.open("w", encoding="utf-8") as fh:
        fh.write("\n".join(header) + "\n")
        for case in cases:
            fh.write(json.dumps(case, ensure_ascii=False) + "\n")
    print("\n".join(line[2:] for line in header[4:]))
    print(f"→ {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
