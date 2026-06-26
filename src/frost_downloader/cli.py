from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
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

    if args.dry_run:
        for station_request in station_requests:
            print(
                client.build_url(
                    "observations/v0",
                    observation_params(args, station_request),
                )
            )
        return

    rows: list[dict[str, Any]] = []
    raw_payloads: list[dict[str, Any]] = []
    for station_request in station_requests:
        payload = client.get_observations(**observation_params(args, station_request))
        raw_payloads.append(payload)
        rows.extend(flatten_observations(payload))

    if args.format == "json":
        _write_payload(raw_payloads, args.out, write_json)
    else:
        destination = args.out or sys.stdout
        write_csv(rows, OBSERVATION_FIELDS, destination)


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
) -> dict[str, Any]:
    return {
        "sources": station_request.source_id,
        "elements": station_request.elements,
        "referencetime": args.referencetime,
        "timeoffsets": args.timeoffsets,
        "levels": args.levels,
        "timeresolutions": args.timeresolutions,
        "timeseriesids": args.timeseriesids,
        "qualities": args.qualities,
    }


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


def _write_payload(payload: Any, out: str | None, writer: Any) -> None:
    writer(payload, out or sys.stdout)
