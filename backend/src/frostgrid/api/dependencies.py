"""Shared FastAPI dependency providers."""

from functools import lru_cache

from frostgrid.config import DEFAULT_CONFIG_JSON_PATH, load_festival_config_json
from frostgrid.schemas.festival import FestivalConfig


@lru_cache(maxsize=1)
def get_default_festival_config() -> FestivalConfig:
    """Return the validated, immutable baseline festival configuration."""
    return load_festival_config_json(DEFAULT_CONFIG_JSON_PATH)
