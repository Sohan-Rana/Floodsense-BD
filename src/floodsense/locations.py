"""Hierarchical loader for Bangladesh Divisions -> Districts -> Upazilas."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

DEFAULT_LOCATIONS_PATH = Path("data/bd_locations.json")
SAMPLE_LOCATIONS_PATH = Path("data/bd_locations_sample.json")


@dataclass(frozen=True)
class Upazila:
    division: str
    district: str
    name_en: str
    name_bn: str
    lat: float
    lon: float


def load_locations(path: str | Path | None = None) -> dict:
    """Load locations JSON, falling back to the bundled sample if full file is absent."""
    if path is not None:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    if DEFAULT_LOCATIONS_PATH.exists():
        return json.loads(DEFAULT_LOCATIONS_PATH.read_text(encoding="utf-8"))
    return json.loads(SAMPLE_LOCATIONS_PATH.read_text(encoding="utf-8"))


def get_divisions(data: dict) -> list[str]:
    return sorted(data.keys())


def get_districts(data: dict, division: str) -> list[str]:
    return sorted(data[division]["districts"].keys())


def get_upazilas(data: dict, division: str, district: str) -> list[Upazila]:
    items = data[division]["districts"][district]["upazilas"]
    return [
        Upazila(
            division=division,
            district=district,
            name_en=u["name_en"],
            name_bn=u.get("name_bn", u["name_en"]),
            lat=float(u["lat"]),
            lon=float(u["lon"]),
        )
        for u in items
    ]
