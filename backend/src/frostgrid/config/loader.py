"""Load and export validated FrostGrid festival configurations as JSON."""

import json
from pathlib import Path

from pydantic import ValidationError

from frostgrid.core.errors import ConfigurationError
from frostgrid.schemas.festival import FestivalConfig

DEFAULT_CONFIG_JSON_PATH: Path = Path(__file__).parent / "festival_config.json"


def export_festival_config_json(config: FestivalConfig, path: Path = DEFAULT_CONFIG_JSON_PATH) -> Path:
    """Serialize a validated FestivalConfig to formatted JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = config.model_dump(mode="json")
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


def load_festival_config_json(path: Path = DEFAULT_CONFIG_JSON_PATH) -> FestivalConfig:
    """Read, parse, and strictly validate a festival_config.json file."""
    if not path.exists():
        raise ConfigurationError(
            f"Festival configuration file not found: {path}",
            details={"path": str(path)},
        )
    try:
        raw_text = path.read_text(encoding="utf-8")
        raw_data = json.loads(raw_text)
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigurationError(
            f"Failed to read/parse JSON configuration from {path}: {exc}",
            details={"path": str(path)},
        ) from exc

    try:
        return FestivalConfig.model_validate(raw_data)
    except ValidationError as exc:
        raise ConfigurationError(
            f"Festival configuration at {path} failed schema validation.",
            details={"path": str(path), "errors": exc.errors()},
        ) from exc
