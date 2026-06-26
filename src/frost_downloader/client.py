from __future__ import annotations

import base64
import json
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin
from urllib.request import Request, urlopen

from frost_downloader.config import FrostConfig
from frost_downloader.errors import FrostError


class FrostClient:
    def __init__(
        self,
        config: FrostConfig,
        *,
        timeout: float = 30.0,
        retries: int = 2,
        retry_delay: float = 0.5,
    ) -> None:
        self.config = config
        self.timeout = timeout
        self.retries = retries
        self.retry_delay = retry_delay

    def get_sources(self, **params: Any) -> dict[str, Any]:
        return self.get("sources/v0", params)

    def get_elements(self, **params: Any) -> dict[str, Any]:
        return self.get("elements/v0", params)

    def get_available_timeseries(self, **params: Any) -> dict[str, Any]:
        return self.get("observations/availableTimeSeries/v0", params)

    def get_observations(self, **params: Any) -> dict[str, Any]:
        return self.get("observations/v0", params)

    def get_all_pages(self, endpoint: str, params: dict[str, Any]) -> dict[str, Any]:
        offset = int(params.get("offset") or 0)
        combined: dict[str, Any] | None = None
        data: list[dict[str, Any]] = []

        while True:
            page_params = dict(params)
            page_params["offset"] = offset
            page = self.get(endpoint, page_params)

            if combined is None:
                combined = dict(page)
            data.extend(page.get("data") or [])

            total = page.get("totalItemCount")
            current = page.get("currentItemCount", len(page.get("data") or []))
            items_per_page = page.get("itemsPerPage") or current

            if not total or len(data) >= int(total) or not current:
                break

            offset += int(items_per_page)

        if combined is None:
            combined = {}
        combined["data"] = data
        combined["currentItemCount"] = len(data)
        return combined

    def get(self, endpoint: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        url = self.build_url(endpoint, params or {})
        last_error: Exception | None = None

        for attempt in range(self.retries + 1):
            try:
                request = Request(url, headers=self._headers())
                with urlopen(request, timeout=self.timeout) as response:
                    body = response.read().decode("utf-8")
                return json.loads(body)
            except HTTPError as exc:
                if exc.code < 500:
                    raise self._http_error(exc) from exc
                last_error = exc
            except (URLError, TimeoutError, json.JSONDecodeError) as exc:
                last_error = exc

            if attempt < self.retries:
                time.sleep(self.retry_delay * (attempt + 1))

        raise FrostError(f"Frost request failed: {last_error}") from last_error

    def build_url(self, endpoint: str, params: dict[str, Any]) -> str:
        endpoint = endpoint.strip("/")
        if not endpoint.endswith(f".{self.config.default_format}"):
            endpoint = f"{endpoint}.{self.config.default_format}"

        base = self.config.base_url.rstrip("/") + "/"
        query = _clean_params(params)
        if query:
            return urljoin(base, endpoint) + "?" + urlencode(query)
        return urljoin(base, endpoint)

    def _headers(self) -> dict[str, str]:
        token = base64.b64encode(f"{self.config.client_id}:".encode("utf-8")).decode(
            "ascii"
        )
        return {
            "Accept": "application/json",
            "Authorization": f"Basic {token}",
            "User-Agent": "frost-downloader/0.1.0",
        }

    def _http_error(self, exc: HTTPError) -> FrostError:
        raw: str | None = None
        try:
            raw = exc.read().decode("utf-8")
            payload = json.loads(raw)
            error = payload.get("error")
            if isinstance(error, dict):
                message = (
                    error.get("message")
                    or error.get("reason")
                    or error.get("description")
                    or error.get("code")
                )
            else:
                message = payload.get("message") or payload.get("reason")
        except Exception:
            message = None

        if exc.code == 401:
            message = message or "Unauthorized. Check FROST_CLIENT_ID."
        elif not message:
            message = f"HTTP {exc.code} from Frost"

        return FrostError(str(message), status_code=exc.code, details=raw)


def _clean_params(params: dict[str, Any]) -> dict[str, str]:
    clean: dict[str, str] = {}
    for key, value in params.items():
        if value is None or value == "":
            continue
        if isinstance(value, (list, tuple, set)):
            clean[key] = ",".join(str(item) for item in value if item != "")
        else:
            clean[key] = str(value)
    return clean
