from __future__ import annotations

import argparse
import unittest

from frost_downloader.cli import (
    StationRequest,
    batched_reference_times,
    dedupe_rows,
    format_frost_error,
    format_measurements_text,
    missing_observation_warnings,
    observation_params,
    parse_station_requests,
    source_matches_request,
)
from frost_downloader.errors import FrostError


class CliTests(unittest.TestCase):
    def test_parse_station_requests(self) -> None:
        result = parse_station_requests(
            ["SN12345:wind_speed, wind_from_direction", "SN67890:relative_humidity"]
        )

        self.assertEqual(
            result,
            [
                StationRequest("SN12345", ["wind_speed", "wind_from_direction"]),
                StationRequest("SN67890", ["relative_humidity"]),
            ],
        )

    def test_parse_station_requests_rejects_missing_elements(self) -> None:
        with self.assertRaises(ValueError):
            parse_station_requests(["SN12345"])

    def test_observation_params(self) -> None:
        args = argparse.Namespace(
            referencetime="2024-01-01/2024-01-31",
            timeoffsets="default",
            levels="default",
            timeresolutions=None,
            timeseriesids=None,
            qualities="0,1,2,3,4",
        )

        result = observation_params(args, StationRequest("SN12345", ["wind_speed"]))

        self.assertEqual(
            result,
            {
                "sources": "SN12345",
                "elements": ["wind_speed"],
                "referencetime": "2024-01-01/2024-01-31",
                "timeoffsets": "default",
                "levels": "default",
                "timeresolutions": None,
                "timeseriesids": None,
                "qualities": "0,1,2,3,4",
            },
        )

    def test_observation_params_accepts_reference_time_override(self) -> None:
        args = argparse.Namespace(
            referencetime="2024-01-01/2024-12-31",
            timeoffsets="default",
            levels="default",
            timeresolutions="PT1H",
            timeseriesids=None,
            qualities="0,1,2,3,4",
        )

        result = observation_params(
            args,
            StationRequest("SN12345", ["wind_speed"]),
            "2024-02-01/2024-03-01",
        )

        self.assertEqual(result["referencetime"], "2024-02-01/2024-03-01")

    def test_format_measurements_text_groups_by_station(self) -> None:
        text = format_measurements_text(
            [
                {
                    "source_id": "SN12345",
                    "element_id": "wind_speed",
                    "time_offset": "PT0H",
                    "time_resolution": "PT1H",
                },
                {
                    "source_id": "SN67890",
                    "element_id": "relative_humidity",
                    "time_offset": "PT0H",
                    "time_resolution": "PT1H",
                },
            ],
            ["SN12345", "SN67890"],
        )

        self.assertIn("SN12345\n  wind_speed (PT0H PT1H)", text)
        self.assertIn("SN67890\n  relative_humidity (PT0H PT1H)", text)

    def test_format_measurements_text_groups_sensor_under_requested_station(self) -> None:
        text = format_measurements_text(
            [
                {
                    "source_id": "SN12345:0",
                    "element_id": "wind_speed",
                    "time_offset": "PT0H",
                    "time_resolution": "PT1H",
                }
            ],
            ["SN12345"],
        )

        self.assertIn("SN12345:0\n  wind_speed (PT0H PT1H)", text)
        self.assertNotIn("SN12345\n  no measurements found", text)

    def test_format_frost_error_includes_status_code(self) -> None:
        error = FrostError("No data", status_code=412)

        self.assertEqual(format_frost_error(error), "HTTP 412: No data")

    def test_batched_reference_times_monthly(self) -> None:
        result = batched_reference_times("2026-01-01/2026-04-01", "monthly")

        self.assertEqual(
            result,
            [
                "2026-01-01/2026-02-01",
                "2026-02-01/2026-03-01",
                "2026-03-01/2026-04-01",
            ],
        )

    def test_batched_reference_times_monthly_keeps_partial_final_month(self) -> None:
        result = batched_reference_times("2026-01-15/2026-03-10", "monthly")

        self.assertEqual(
            result,
            [
                "2026-01-15/2026-02-15",
                "2026-02-15/2026-03-10",
            ],
        )

    def test_dedupe_rows_removes_duplicate_observations(self) -> None:
        row = {
            "source_id": "SN12345",
            "reference_time": "2026-01-01T00:00:00.000Z",
            "element_id": "wind_speed",
            "value": 2.1,
            "unit": "m/s",
            "quality_code": 0,
            "time_offset": "PT0H",
            "time_resolution": "PT1H",
            "level": "height_above_ground 10 m",
        }

        self.assertEqual(dedupe_rows([row, dict(row)]), [row])

    def test_missing_observation_warnings_reports_successful_subset_response(self) -> None:
        warnings = missing_observation_warnings(
            StationRequest("SN12345", ["wind_speed", "air_temperature"]),
            "2026-01-01/2026-02-01",
            [
                {
                    "source_id": "SN12345:0",
                    "element_id": "air_temperature",
                }
            ],
        )

        self.assertEqual(
            warnings,
            [
                "SN12345:wind_speed returned no rows for 2026-01-01/2026-02-01."
            ],
        )

    def test_missing_observation_warnings_reports_empty_response(self) -> None:
        warnings = missing_observation_warnings(
            StationRequest("SN12345", ["wind_speed"]),
            "2026-01-01/2026-02-01",
            [],
        )

        self.assertEqual(
            warnings,
            ["SN12345: no rows returned for 2026-01-01/2026-02-01 (wind_speed)."],
        )

    def test_source_matches_request_allows_main_sensor_suffix(self) -> None:
        self.assertTrue(source_matches_request("SN12345:0", "SN12345"))
        self.assertTrue(source_matches_request("SN12345", "SN12345"))
        self.assertFalse(source_matches_request("SN123456:0", "SN12345"))


if __name__ == "__main__":
    unittest.main()
