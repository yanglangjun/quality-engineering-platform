"""Canonical semantic serialization and SHA-256 asset fingerprints."""
from dataclasses import asdict, is_dataclass
from datetime import date, datetime
from enum import Enum
import hashlib
import json
from pathlib import PurePath
from typing import Any


def to_primitive(value: Any) -> Any:
    if is_dataclass(value):
        return {key: to_primitive(item) for key, item in asdict(value).items()}
    if isinstance(value, dict):
        return {str(key): to_primitive(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [to_primitive(item) for item in value]
    if isinstance(value, (set, frozenset)):
        return sorted((to_primitive(item) for item in value), key=lambda item: canonical_json(item))
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, PurePath):
        return value.as_posix()
    return value


def normalize_api_path(path: str) -> str:
    """Collapse duplicate separators while preserving an explicit trailing slash."""
    trailing = path.endswith("/") and path != "/"
    normalized = "/" + "/".join(part for part in path.split("/") if part)
    return normalized + "/" if trailing else normalized


def semantic_value(value: Any) -> Any:
    """Remove provenance-only evidence and normalize semantically unordered collections."""
    raw = to_primitive(value)
    def clean(item: Any, key: str = "") -> Any:
        if isinstance(item, dict):
            return {k: clean(v, k) for k, v in sorted(item.items()) if k not in {"evidence", "captured_at", "created_at", "started_at", "completed_at", "revision"}}
        if isinstance(item, list):
            values = [clean(v) for v in item]
            if key in {"fields", "constraints", "annotations", "parent_schema_refs", "permissions", "http_methods", "parameters"}:
                return sorted(values, key=canonical_json)
            return values
        return item
    return clean(raw)


def canonical_json(value: Any) -> str:
    return json.dumps(to_primitive(value), ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def fingerprint(value: Any, *, semantic: bool = True) -> str:
    payload = semantic_value(value) if semantic else to_primitive(value)
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()
