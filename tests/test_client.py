from __future__ import annotations

import unittest

from frost_downloader.client import FrostClient
from frost_downloader.config import FrostConfig


class ClientTests(unittest.TestCase):
    def test_build_url_adds_format_and_query(self) -> None:
        client = FrostClient(FrostConfig(client_id="abc"))

        url = client.build_url(
            "observations/v0",
            {
                "sources": "SN12345",
                "elements": ["wind_speed", "relative_humidity"],
                "referencetime": "2024-01-01/2024-01-31",
            },
        )

        self.assertEqual(
            url,
            "https://frost.met.no/observations/v0.jsonld"
            "?sources=SN12345&elements=wind_speed%2Crelative_humidity"
            "&referencetime=2024-01-01%2F2024-01-31",
        )


if __name__ == "__main__":
    unittest.main()
