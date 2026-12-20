"""Deterministic SHA-256 hashing helpers for reproducibility and state-isolation checks."""

import hashlib
import json
from typing import Any

from pydantic import BaseModel


def compute_deterministic_hash(payload: BaseModel | dict[str, Any]) -> str:
    """Compute a stable SHA-256 hex digest for a Pydantic model or dictionary.

    Keys are sorted and compact separators are used so identical inputs always
    produce the exact same digest across processes.
    """
    data = payload.model_dump(mode="json") if isinstance(payload, BaseModel) else payload
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
