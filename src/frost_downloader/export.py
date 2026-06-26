from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Iterable, TextIO


OBSERVATION_FIELDS = [
    "source_id",
    "reference_time",
    "element_id",
    "value",
    "unit",
    "quality_code",
    "time_offset",
    "time_resolution",
    "level",
]

TIMESERIES_FIELDS = [
    "source_id",
    "element_id",
    "time_offset",
    "time_resolution",
    "valid_from",
    "valid_to",
    "unit",
]


def flatten_observations(payload: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for item in payload.get("data") or []:
        source_id = item.get("sourceId")
        reference_time = item.get("referenceTime")
        for observation in item.get("observations") or []:
            rows.append(
                {
                    "source_id": source_id,
                    "reference_time": reference_time,
                    "element_id": observation.get("elementId"),
                    "value": observation.get("value"),
                    "unit": observation.get("unit"),
                    "quality_code": observation.get("qualityCode"),
                    "time_offset": observation.get("timeOffset"),
                    "time_resolution": observation.get("timeResolution"),
                    "level": _format_level(observation.get("level")),
                }
            )
    return rows


def flatten_timeseries(payload: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for item in payload.get("data") or []:
        rows.append(
            {
                "source_id": item.get("sourceId"),
                "element_id": item.get("elementId"),
                "time_offset": item.get("timeOffset"),
                "time_resolution": item.get("timeResolution"),
                "valid_from": item.get("validFrom"),
                "valid_to": item.get("validTo"),
                "unit": item.get("unit"),
            }
        )
    return rows


def write_csv(
    rows: Iterable[dict[str, Any]],
    fieldnames: list[str],
    destination: str | Path | TextIO,
) -> None:
    close_after = False
    if isinstance(destination, (str, Path)):
        stream = Path(destination).open("w", newline="", encoding="utf-8")
        close_after = True
    else:
        stream = destination

    try:
        writer = csv.DictWriter(stream, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    finally:
        if close_after:
            stream.close()


def write_json(payload: Any, destination: str | Path | TextIO) -> None:
    close_after = False
    if isinstance(destination, (str, Path)):
        stream = Path(destination).open("w", encoding="utf-8")
        close_after = True
    else:
        stream = destination

    try:
        json.dump(payload, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    finally:
        if close_after:
            stream.close()


def _format_level(level: Any) -> str:
    if not isinstance(level, dict):
        return ""
    level_type = level.get("levelType")
    unit = level.get("unit")
    value = level.get("value")
    if level_type is None and value is None:
        return ""
    parts = [str(part) for part in (level_type, value, unit) if part is not None]
    return " ".join(parts)
