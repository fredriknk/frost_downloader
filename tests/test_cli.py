from __future__ import annotations

import argparse
import unittest

from frost_downloader.cli import (
    StationRequest,
    format_measurements_text,
    observation_params,
    parse_station_requests,
)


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


if __name__ == "__main__":
    unittest.main()
