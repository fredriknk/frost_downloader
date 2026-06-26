from __future__ import annotations

import io
import unittest

from frost_downloader.export import (
    OBSERVATION_FIELDS,
    flatten_observations,
    flatten_timeseries,
    write_csv,
)


class ExportTests(unittest.TestCase):
    def test_flatten_observations(self) -> None:
        rows = flatten_observations(
            {
                "data": [
                    {
                        "sourceId": "SN12345",
                        "referenceTime": "2024-01-01T00:00:00.000Z",
                        "observations": [
                            {
                                "elementId": "wind_speed",
                                "value": 4.2,
                                "unit": "m/s",
                                "qualityCode": 0,
                                "timeOffset": "PT0H",
                                "timeResolution": "PT1H",
                                "level": {"levelType": "height", "value": 10, "unit": "m"},
                            }
                        ],
                    }
                ]
            }
        )

        self.assertEqual(rows[0]["source_id"], "SN12345")
        self.assertEqual(rows[0]["element_id"], "wind_speed")
        self.assertEqual(rows[0]["level"], "height 10 m")

    def test_flatten_timeseries(self) -> None:
        rows = flatten_timeseries(
            {
                "data": [
                    {
                        "sourceId": "SN67890",
                        "elementId": "relative_humidity",
                        "timeOffset": "PT0H",
                        "timeResolution": "PT1H",
                        "validFrom": "2020-01-01T00:00:00.000Z",
                        "validTo": None,
                        "unit": "%",
                    }
                ]
            }
        )

        self.assertEqual(rows[0]["source_id"], "SN67890")
        self.assertEqual(rows[0]["element_id"], "relative_humidity")

    def test_write_csv(self) -> None:
        stream = io.StringIO()
        write_csv(
            [
                {
                    "source_id": "SN12345",
                    "reference_time": "2024-01-01T00:00:00.000Z",
                    "element_id": "wind_speed",
                    "value": 4.2,
                }
            ],
            OBSERVATION_FIELDS,
            stream,
        )

        self.assertIn("source_id,reference_time,element_id", stream.getvalue())
        self.assertIn("SN12345,2024-01-01T00:00:00.000Z,wind_speed,4.2", stream.getvalue())


if __name__ == "__main__":
    unittest.main()
