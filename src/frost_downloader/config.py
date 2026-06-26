from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class FrostConfig:
    client_id: str
    base_url: str = "https://frost.met.no"
    default_format: str = "jsonld"


def load_dotenv(path: str | Path = ".env") -> dict[str, str]:
    env_path = Path(path)
    if not env_path.exists():
        return {}

    values: dict[str, str] = {}
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def load_config(env_file: str | Path = ".env") -> FrostConfig:
    file_values = load_dotenv(env_file)

    def value(name: str, default: str = "") -> str:
        return os.environ.get(name) or file_values.get(name, default)

    client_id = value("FROST_CLIENT_ID") or value("APIKEY")
    if not client_id:
        raise ValueError(
            "Missing Frost client ID. Set FROST_CLIENT_ID in .env or the environment."
        )

    return FrostConfig(
        client_id=client_id,
        base_url=value("FROST_BASE_URL", value("BASE_URL", "https://frost.met.no")),
        default_format=value("FROST_DEFAULT_FORMAT", value("DEFAULT_FORMAT", "jsonld")),
    )
