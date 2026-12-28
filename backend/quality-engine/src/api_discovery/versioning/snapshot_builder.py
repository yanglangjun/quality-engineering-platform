"""Build deterministic, revision-bound quality-asset snapshots."""
from dataclasses import asdict
import hashlib
from typing import Iterable

from api_discovery.models import ApiAsset, ObjectSchema, SchemaDiagnostic
from api_discovery.models.relationships import EffectiveObjectSchema, SchemaRelationship
from .fingerprint import fingerprint, normalize_api_path
from .models import ProjectRevision, QualityAssetSnapshot


class AssetIdentityCollisionError(ValueError):
    """Raised when multiple assets claim the same stable identity."""


class QualityAssetSnapshotBuilder:
    def build(self, revision: ProjectRevision, *, apis: Iterable[ApiAsset], schemas: Iterable[ObjectSchema],
              effective_schemas: Iterable[EffectiveObjectSchema], relationships: Iterable[SchemaRelationship],
              diagnostics: Iterable[SchemaDiagnostic] = ()) -> QualityAssetSnapshot:
        apis, schemas = tuple(apis), tuple(schemas)
        effective_schemas, relationships, diagnostics = tuple(effective_schemas), tuple(relationships), tuple(diagnostics)
        assets: dict[str, str] = {}
        def add(key: str, value: object) -> None:
            if key in assets:
                raise AssetIdentityCollisionError(f"Duplicate quality asset identity: {key}")
            assets[key] = fingerprint(value)
        for api in apis:
            if api.project_id != revision.project_id:
                raise ValueError("API project_id does not match snapshot revision")
            methods = ",".join(sorted(api.endpoint.http_methods))
            path = normalize_api_path(api.endpoint.path)
            add(f"api:{revision.project_id}:{methods}:{path}", api)
        for schema in schemas:
            add(f"schema:{revision.project_id}:{schema.name}", schema)
            for field in schema.fields:
                add(f"field:{revision.project_id}:{schema.name}:{field.name}", field)
        for view in effective_schemas:
            add(f"effective:{revision.project_id}:{view.schema_ref}", view)
            for field in view.fields:
                add(f"effective-field:{revision.project_id}:{view.schema_ref}:{field.name}", field)
        for relation in relationships:
            context = next((item.symbol for item in relation.evidence if item.symbol), "")
            add(f"relationship:{relation.source_ref}:{relation.relation}:{relation.target_ref}:{context}", relation)
        for index, diagnostic in enumerate(sorted(diagnostics, key=lambda item: (item.code, item.subject or "", item.message))):
            add(f"diagnostic:{index}:{diagnostic.code}:{diagnostic.subject or ''}", diagnostic)
        content_fingerprint = fingerprint(sorted(assets.items()))
        identity = f"{revision.project_id}:{revision.revision}:{content_fingerprint}"
        snapshot_id = hashlib.sha256(identity.encode("utf-8")).hexdigest()
        return QualityAssetSnapshot(snapshot_id, revision.project_id, revision, apis, schemas, effective_schemas,
                                    relationships, diagnostics, dict(sorted(assets.items())), content_fingerprint)
