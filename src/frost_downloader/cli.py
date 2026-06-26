from __future__ import annotations

import argparse
import calendar
import sys
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Sequence

from frost_downloader.client import FrostClient
from frost_downloader.config import load_config
from frost_downloader.errors import FrostError
from frost_downloader.export import (
    OBSERVATION_FIELDS,
    TIMESERIES_FIELDS,
    flatten_observations,
    flatten_timeseries,
    write_csv,
    write_json,
)


@dataclass(frozen=True)
class StationRequest:
    source_id: str
    elements: list[str]


def main(argv: Sequence[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        config = load_config()
        client = FrostClient(config)
        args.handler(args, client)
    except (FrostError, ValueError) as exc:
        parser.exit(2, f"frost: {exc}\n")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="frost",
        description="Retrieve meteorological data from the Frost API.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    measurements = subparsers.add_parser(
        "measurements",
        help="List measurements available from one or more stations.",
    )
    measurements.add_argument(
        "--station",
        action="append",
        required=True,
        help="Frost source ID, for example SN18700. Can be repeated.",
    )
    measurements.add_argument(
        "--query",
        help="Only show element IDs containing this text.",
    )
    measurements.add_argument(
        "--valid-on",
        help="Only show time series valid on this date, for example 2024-01-01.",
    )
    measurements.add_argument(
        "--referencetime",
        help="Frost reference time range, for example 2024-01-01/2024-01-31.",
    )
    measurements.add_argument(
        "--timeresolutions",
        help="Only show time series with these resolutions, for example PT1H.",
    )
    measurements.add_argument(
        "--format",
        choices=["text", "csv", "json"],
        default="text",
        help="Output format.",
    )
    measurements.add_argument("--out", help="Write output to a file.")
    measurements.set_defaults(handler=handle_measurements)

    observations = subparsers.add_parser(
        "observations",
        help="Download observations and combine them into one output.",
    )
    observations.add_argument(
        "--station",
        action="append",
        required=True,
        help="SOURCE:element,element. Can be repeated for mixed station downloads.",
    )
    observations.add_argument(
        "--referencetime",
        required=True,
        help="Time range such as 2024-01-01/2024-01-31.",
    )
    observations.add_argument(
        "--timeoffsets",
        default="default",
        help="Frost timeoffsets parameter. Defaults to default.",
    )
    observations.add_argument(
        "--levels",
        default="default",
        help="Frost levels parameter. Defaults to default.",
    )
    observations.add_argument(
        "--timeresolutions",
        help="Frost timeresolutions parameter, for example PT1H.",
    )
    observations.add_argument(
        "--timeseriesids",
        help="Frost timeseriesids parameter, for example 0.",
    )
    observations.add_argument(
        "--qualities",
        default="0,1,2,3,4",
        help="Frost qualities parameter. Defaults to 0,1,2,3,4.",
    )
    observations.add_argument(
        "--format",
        choices=["csv", "json"],
        default="csv",
        help="Output format.",
    )
    observations.add_argument(
        "--batch",
        choices=["none", "monthly"],
        default="none",
        help="Split the reference time range into smaller requests.",
    )
    observations.add_argument("--out", help="Write output to a file instead of stdout.")
    observations.add_argument(
        "--dry-run",
        action="store_true",
        help="Print Frost request URLs without downloading data.",
    )
    observations.set_defaults(handler=handle_observations)

    return parser


def handle_measurements(args: argparse.Namespace, client: FrostClient) -> None:
    params: dict[str, Any] = {"sources": args.station}
    if args.referencetime:
        params["referencetime"] = args.referencetime
    elif args.valid_on:
        params["referencetime"] = f"{args.valid_on}/{args.valid_on}"
    if args.timeresolutions:
        params["timeresolutions"] = args.timeresolutions

    payload = client.get_available_timeseries(**params)
    rows = flatten_timeseries(payload)
    if args.query:
        query = args.query.lower()
        rows = [
            row for row in rows if query in str(row.get("element_id") or "").lower()
        ]

    if args.format == "json":
        _write_payload(rows, args.out, write_json)
    elif args.format == "csv":
        _write_payload(rows, args.out, lambda data, dest: write_csv(data, TIMESERIES_FIELDS, dest))
    else:
        text = format_measurements_text(rows, args.station)
        if args.out:
            with open(args.out, "w", encoding="utf-8") as file:
                file.write(text)
        else:
            print(text, end="")


def handle_observations(args: argparse.Namespace, client: FrostClient) -> None:
    station_requests = parse_station_requests(args.station)
    reference_times = batched_reference_times(args.referencetime, args.batch)

    if args.dry_run:
        for reference_time in reference_times:
            for station_request in station_requests:
                print(
                    client.build_url(
                        "observations/v0",
                        observation_params(args, station_request, reference_time),
                    )
                )
        return

    rows: list[dict[str, Any]] = []
    raw_payloads: list[dict[str, Any]] = []
    warnings: list[str] = []
    for reference_time in reference_times:
        for station_request in station_requests:
            try:
                payload = client.get_observations(
                    **observation_params(args, station_request, reference_time)
                )
                raw_payloads.append(payload)
                payload_rows = flatten_observations(payload)
                rows.extend(payload_rows)
                warnings.extend(
                    missing_observation_warnings(
                        station_request,
                        reference_time,
                        payload_rows,
                    )
                )
            except FrostError as exc:
                if len(station_request.elements) == 1:
                    warnings.append(
                        f"{station_request.source_id}:{station_request.elements[0]} "
                        f"skipped for {reference_time} ({format_frost_error(exc)})."
                    )
                    continue
                warnings.append(
                    f"{station_request.source_id}: combined request failed for "
                    f"{reference_time} ({format_frost_error(exc)}); retrying one "
                    "element at a time."
                )
                for element in station_request.elements:
                    single_request = StationRequest(station_request.source_id, [element])
                    try:
                        payload = client.get_observations(
                            **observation_params(args, single_request, reference_time)
                        )
                        raw_payloads.append(payload)
                        payload_rows = flatten_observations(payload)
                        rows.extend(payload_rows)
                        warnings.extend(
                            missing_observation_warnings(
                                single_request,
                                reference_time,
                                payload_rows,
                            )
                        )
                    except FrostError as single_exc:
                        warnings.append(
                            f"{station_request.source_id}:{element} skipped for "
                            f"{reference_time} ({format_frost_error(single_exc)})."
                        )

    if args.format == "json":
        _write_payload(raw_payloads, args.out, write_json)
    else:
        destination = args.out or sys.stdout
        write_csv(dedupe_rows(rows), OBSERVATION_FIELDS, destination)

    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)


def parse_station_requests(values: Sequence[str]) -> list[StationRequest]:
    requests: list[StationRequest] = []
    for value in values:
        if ":" not in value:
            raise ValueError(
                f"Invalid --station {value!r}. Use SOURCE:element,element."
            )
        source_id, elements_text = value.split(":", 1)
        source_id = source_id.strip()
        elements = [element.strip() for element in elements_text.split(",") if element.strip()]
        if not source_id or not elements:
            raise ValueError(
                f"Invalid --station {value!r}. Use SOURCE:element,element."
            )
        requests.append(StationRequest(source_id=source_id, elements=elements))
    return requests


def observation_params(
    args: argparse.Namespace,
    station_request: StationRequest,
    referencetime: str | None = None,
) -> dict[str, Any]:
    return {
        "sources": station_request.source_id,
        "elements": station_request.elements,
        "referencetime": referencetime or args.referencetime,
        "timeoffsets": args.timeoffsets,
        "levels": args.levels,
        "timeresolutions": args.timeresolutions,
        "timeseriesids": args.timeseriesids,
        "qualities": args.qualities,
    }


def batched_reference_times(referencetime: str, batch: str) -> list[str]:
    if batch == "none":
        return [referencetime]
    if batch != "monthly":
        raise ValueError(f"Unsupported batch mode: {batch}")

    start_text, end_text = parse_referencetime_range(referencetime)
    start = parse_iso_boundary(start_text)
    end = parse_iso_boundary(end_text)
    if type(start) is not type(end):
        raise ValueError("Batched referencetime must use matching date formats.")
    if start >= end:
        raise ValueError("Batched referencetime start must be before end.")

    chunks: list[str] = []
    cursor = start
    while cursor < end:
        next_boundary = min(add_month(cursor), end)
        chunks.append(f"{format_iso_boundary(cursor)}/{format_iso_boundary(next_boundary)}")
        cursor = next_boundary
    return chunks


def parse_referencetime_range(referencetime: str) -> tuple[str, str]:
    parts = referencetime.split("/", 1)
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise ValueError("--batch requires an explicit start/end referencetime range.")
    if referencetime == "latest":
        raise ValueError("--batch cannot be used with referencetime=latest.")
    return parts[0], parts[1]


def parse_iso_boundary(value: str) -> date | datetime:
    if "T" not in value:
        return date.fromisoformat(value)
    normalized = value.removesuffix("Z") + ("+00:00" if value.endswith("Z") else "")
    return datetime.fromisoformat(normalized)


def format_iso_boundary(value: date | datetime) -> str:
    if isinstance(value, datetime):
        text = value.isoformat()
        return text.replace("+00:00", "Z")
    return value.isoformat()


def add_month(value: date | datetime) -> date | datetime:
    year = value.year + (1 if value.month == 12 else 0)
    month = 1 if value.month == 12 else value.month + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return value.replace(year=year, month=month, day=day)


def dedupe_rows(rows: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[tuple[Any, ...]] = set()
    unique_rows: list[dict[str, Any]] = []
    for row in rows:
        key = tuple(row.get(field) for field in OBSERVATION_FIELDS)
        if key in seen:
            continue
        seen.add(key)
        unique_rows.append(row)
    return unique_rows


def missing_observation_warnings(
    station_request: StationRequest,
    reference_time: str,
    rows: Sequence[dict[str, Any]],
) -> list[str]:
    if not rows:
        elements = ", ".join(station_request.elements)
        return [
            f"{station_request.source_id}: no rows returned for {reference_time} "
            f"({elements})."
        ]

    returned_elements = {
        str(row.get("element_id"))
        for row in rows
        if source_matches_request(str(row.get("source_id") or ""), station_request.source_id)
    }
    missing_elements = [
        element for element in station_request.elements if element not in returned_elements
    ]

    return [
        f"{station_request.source_id}:{element} returned no rows for {reference_time}."
        for element in missing_elements
    ]


def source_matches_request(returned_source: str, requested_source: str) -> bool:
    return returned_source == requested_source or returned_source.startswith(
        f"{requested_source}:"
    )


def format_measurements_text(
    rows: Sequence[dict[str, Any]],
    station_order: Sequence[str],
) -> str:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(str(row.get("source_id") or ""), []).append(row)

    ordered_sources: list[str] = []
    for station in station_order:
        matches = [
            source
            for source in grouped
            if source == station or source.startswith(f"{station}:")
        ]
        ordered_sources.extend(sorted(matches) or [station])
    ordered_sources.extend(source for source in grouped if source not in ordered_sources)

    lines: list[str] = []
    for source in ordered_sources:
        station_rows = grouped.get(source, [])
        lines.append(source)
        seen: set[tuple[str, str, str]] = set()
        for row in station_rows:
            key = (
                str(row.get("element_id") or ""),
                str(row.get("time_offset") or ""),
                str(row.get("time_resolution") or ""),
            )
            if key in seen:
                continue
            seen.add(key)
            details = " ".join(part for part in key[1:] if part)
            suffix = f" ({details})" if details else ""
            lines.append(f"  {key[0]}{suffix}")
        if not station_rows:
            lines.append("  no measurements found")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def format_frost_error(error: FrostError) -> str:
    prefix = f"HTTP {error.status_code}: " if error.status_code else ""
    return f"{prefix}{error}"


def _write_payload(payload: Any, out: str | None, writer: Any) -> None:
    writer(payload, out or sys.stdout)
