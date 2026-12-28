"""Atomic JSON persistence for immutable quality snapshots and diff payloads."""
from dataclasses import asdict
from datetime import datetime
import json
import hashlib
import os
from pathlib import Path
import shutil
import tempfile
from typing import Any

from api_discovery.models import (ApiAsset, ApiEndpoint, ApiOperation, ApiParameter, ApiSource,
    DeprecationInfo, Evidence, ObjectSchema, SchemaAnnotation, SchemaDiagnostic, SecurityInfo,
    TypeReference, ValidationConstraint)
from api_discovery.models.relationships import EffectiveObjectSchema, SchemaRelationship
from .fingerprint import fingerprint, to_primitive
from .models import ProjectRevision, QualityAssetSnapshot, SNAPSHOT_FORMAT_VERSION


def _evidence(items):
    return tuple(Evidence(**item) for item in items or ())


def _diagnostic(item):
    return SchemaDiagnostic(**{**item, "evidence": _evidence(item.get("evidence"))})


def _annotation(item):
    return SchemaAnnotation(**{**item, "evidence": _evidence(item.get("evidence"))})


def _schema(data):
    return ObjectSchema.from_dict(data)


def _api(data):
    source = ApiSource(**data["source"])
    endpoint = ApiEndpoint(**{**data["endpoint"], "http_methods": tuple(data["endpoint"]["http_methods"])})
    operation = ApiOperation(**data["operation"])
    security_data = data.get("security", {})
    security = SecurityInfo(**{**security_data, "permissions": tuple(security_data.get("permissions", ())),
                               "evidence": _evidence(security_data.get("evidence"))})
    parameters = tuple(ApiParameter(**item) for item in data.get("parameters", ()))
    deprecation_data = data.get("deprecation")
    deprecation = DeprecationInfo(**{**deprecation_data, "evidence": _evidence(deprecation_data.get("evidence"))}) if deprecation_data else None
    return ApiAsset(api_id=data["api_id"], project_id=data["project_id"], endpoint=endpoint, operation=operation,
        source=source, security=security, parameters=parameters, evidence=_evidence(data.get("evidence")),
        confidence=data.get("confidence", "medium"), metadata=data.get("metadata", {}),
        lifecycle_status=data.get("lifecycle_status", "active"), deprecation=deprecation)


def _relationship(data):
    return SchemaRelationship(**{**data, "evidence": _evidence(data.get("evidence")),
        "diagnostics": tuple(_diagnostic(item) for item in data.get("diagnostics", ()))})


class JsonQualityAssetRepository:
    def __init__(self, root: Path | str = Path('.workspace/quality-assets')):
        self.root = Path(root)
        self.snapshots = self.root / "snapshots"
        self.diffs = self.root / "diffs"

    def save_snapshot(self, snapshot: QualityAssetSnapshot) -> Path:
        target = self.snapshots / snapshot.snapshot_id
        if target.exists():
            existing = self.load_snapshot(snapshot.snapshot_id)
            if existing.content_fingerprint != snapshot.content_fingerprint:
                raise ValueError("snapshot ID already exists with different content")
            return target
        self.snapshots.mkdir(parents=True, exist_ok=True)
        temp = Path(tempfile.mkdtemp(prefix=".snapshot-", dir=self.snapshots))
        try:
            payloads = {
                "apis.json": snapshot.apis,
                "schemas.json": snapshot.schemas,
                "effective-schemas.json": snapshot.effective_schemas,
                "relationships.json": snapshot.relationships,
                "diagnostics.json": snapshot.diagnostics,
                "fingerprints.json": snapshot.asset_fingerprints,
            }
            manifest = {"snapshot_id": snapshot.snapshot_id, "project_id": snapshot.project_id,
                "revision": to_primitive(snapshot.revision), "snapshot_schema_version": snapshot.snapshot_schema_version,
                "content_fingerprint": snapshot.content_fingerprint, "created_at": snapshot.created_at.isoformat()}
            for name, value in payloads.items():
                self._write_json(temp / name, to_primitive(value))
            self._write_json(temp / "manifest.json", manifest)
            os.replace(temp, target)
        except Exception:
            shutil.rmtree(temp, ignore_errors=True)
            raise
        return target

    def load_snapshot(self, snapshot_id: str) -> QualityAssetSnapshot:
        directory = self.snapshots / snapshot_id
        manifest = self._read_json(directory / "manifest.json")
        if manifest["snapshot_schema_version"] != SNAPSHOT_FORMAT_VERSION:
            raise ValueError(f"Unsupported snapshot format version: {manifest['snapshot_schema_version']}")
        revision_data = manifest["revision"]
        revision_data["captured_at"] = datetime.fromisoformat(revision_data["captured_at"])
        revision = ProjectRevision(**revision_data)
        schemas = tuple(_schema(item) for item in self._read_json(directory / "schemas.json"))
        effective = tuple(EffectiveObjectSchema(item["schema_ref"], tuple(
            ObjectSchema.from_dict({"name": item["schema_ref"], "fields": [field]}).fields[0]
            for field in item.get("fields", ())), tuple(_diagnostic(d) for d in item.get("diagnostics", ())))
            for item in self._read_json(directory / "effective-schemas.json"))
        asset_fingerprints = self._read_json(directory / "fingerprints.json")
        expected_content = fingerprint(sorted(asset_fingerprints.items()))
        if expected_content != manifest["content_fingerprint"]:
            raise ValueError("Snapshot content fingerprint validation failed")
        apis = tuple(_api(item) for item in self._read_json(directory / "apis.json"))
        relationships = tuple(_relationship(item) for item in self._read_json(directory / "relationships.json"))
        diagnostics = tuple(_diagnostic(item) for item in self._read_json(directory / "diagnostics.json"))
        from .snapshot_builder import QualityAssetSnapshotBuilder
        rebuilt = QualityAssetSnapshotBuilder().build(revision, apis=apis, schemas=schemas,
            effective_schemas=effective, relationships=relationships, diagnostics=diagnostics)
        if rebuilt.asset_fingerprints != asset_fingerprints or rebuilt.content_fingerprint != expected_content:
            raise ValueError("Snapshot payload integrity validation failed")
        expected_id = hashlib.sha256(
            f"{manifest['project_id']}:{revision.revision}:{expected_content}".encode("utf-8")
        ).hexdigest()
        if expected_id != snapshot_id or manifest["snapshot_id"] != snapshot_id:
            raise ValueError("Snapshot identity validation failed")
        return QualityAssetSnapshot(snapshot_id, manifest["project_id"], revision,
            apis, schemas, effective, relationships, diagnostics,
            asset_fingerprints, manifest["content_fingerprint"],
            manifest["snapshot_schema_version"], datetime.fromisoformat(manifest["created_at"]))

    def list_snapshots(self, project_id: str) -> tuple[str, ...]:
        if not self.snapshots.exists():
            return ()
        found = []
        for directory in sorted(self.snapshots.iterdir()):
            if directory.is_dir() and not directory.name.startswith("."):
                manifest = self._read_json(directory / "manifest.json")
                if manifest["project_id"] == project_id:
                    found.append(directory.name)
        return tuple(found)

    def save_diff(self, diff) -> Path:
        self.diffs.mkdir(parents=True, exist_ok=True)
        path = self.diffs / f"{diff.diff_id}.json"
        self._write_json(path, to_primitive(diff))
        return path

    def load_diff_payload(self, diff_id: str) -> dict[str, Any]:
        return self._read_json(self.diffs / f"{diff_id}.json")

    def load_diff(self, diff_id: str):
        """Load a persisted diff as its typed domain model."""
        from api_discovery.diff.models import AssetChange, FieldChange, ImpactPath, QualityDiff
        payload = self.load_diff_payload(diff_id)
        changes = tuple(AssetChange(
            change_id=item["change_id"], asset_type=item["asset_type"], asset_key=item["asset_key"],
            change_type=item["change_type"], before_fingerprint=item.get("before_fingerprint"),
            after_fingerprint=item.get("after_fingerprint"),
            before_evidence=_evidence(item.get("before_evidence")),
            after_evidence=_evidence(item.get("after_evidence")),
            details=tuple(FieldChange(**detail) for detail in item.get("details", ())),
        ) for item in payload.get("changes", ()))
        impacts = tuple(ImpactPath(**{**item, "path": tuple(item.get("path", ())),
            "relations": tuple(item.get("relations", ()))}) for item in payload.get("impacts", ()))
        return QualityDiff(payload["diff_id"], payload["project_id"], payload["base_snapshot_id"],
            payload["head_snapshot_id"], changes, impacts, datetime.fromisoformat(payload["created_at"]))

    @staticmethod
    def _write_json(path: Path, value: Any) -> None:
        path.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n", encoding="utf-8")

    @staticmethod
    def _read_json(path: Path) -> Any:
        return json.loads(path.read_text(encoding="utf-8"))
