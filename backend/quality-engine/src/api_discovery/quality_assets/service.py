"""Project-scoped quality asset discovery, browsing, and revision comparison."""
from pathlib import Path

from api_discovery.adapters.java.controller_scanner import JavaSpringMvcControllerScanner
from api_discovery.adapters.java.dto_scanner import JavaDtoScanner
from api_discovery.adapters.python import (
    PythonFastApiScanner,
    PythonPydanticSchemaScanner,
    PythonSchemaRelationshipDiscovery,
)
from api_discovery.diff.engine import QualityDiffEngine
from api_discovery.discovery.d2_discovery import JavaSchemaRelationshipDiscovery
from api_discovery.models import ProjectDescriptor
from api_discovery.versioning.fingerprint import to_primitive
from api_discovery.versioning.json_repository import JsonQualityAssetRepository
from api_discovery.versioning.models import ProjectRevision
from api_discovery.versioning.snapshot_builder import QualityAssetSnapshotBuilder


class QualityAssetError(ValueError):
    """A safe, user-correctable quality asset request error."""


class QualityAssetNotFoundError(QualityAssetError):
    """A requested quality asset does not exist in the selected snapshot."""


class QualityAssetService:
    """Read-only source discovery with immutable, project-scoped snapshot storage."""

    def __init__(self, project_registry, storage_root: Path | str):
        self.projects = project_registry
        self.storage_root = Path(storage_root).expanduser().resolve()

    def _repository(self, project_id: str) -> JsonQualityAssetRepository:
        # Project IDs are generated UUIDs by ProjectRegistry; never accept a path here.
        self.projects.get(project_id)
        return JsonQualityAssetRepository(self.storage_root / project_id)

    def _project(self, project_id: str):
        project = self.projects.get(project_id)
        connection = self.projects.connection(project_id)
        if not connection.get("available"):
            raise QualityAssetError("The registered Git repository is currently unavailable")
        if project.get("test_branch") and connection.get("branch") != project.get("test_branch"):
            raise QualityAssetError(
                "The checked-out branch does not match this project's configured test branch. "
                "Switch the project test branch in project settings before discovery."
            )
        if connection.get("dirty"):
            raise QualityAssetError(
                "The Git working tree has uncommitted or untracked changes. "
                "Commit or discard them before creating a revision-bound discovery snapshot."
            )
        language = (project.get("language") or "").strip().casefold()
        framework = (project.get("framework") or "").strip().casefold().replace("_", "-")
        language_aliases = {"java": "java", "jave": "java", "jvm": "java"}
        framework_aliases = {
            "springboot": "spring-boot", "spring-boot": "spring-boot",
            "spring boot": "spring-boot", "spring": "spring-boot",
            "spring-mvc": "spring-boot", "spring mvc": "spring-boot",
            "fastapi": "fastapi",
        }
        language = language_aliases.get(language, language)
        framework = framework_aliases.get(framework, framework)
        if language == "java" and framework != "spring-boot":
            raise QualityAssetError("V2 Java discovery currently supports Spring Boot / Spring MVC projects")
        if language == "python" and framework != "fastapi":
            raise QualityAssetError("Python quality-asset discovery currently supports FastAPI projects")
        if language not in {"java", "python"}:
            raise QualityAssetError("Quality-asset discovery currently supports Java and Python projects")
        descriptor = ProjectDescriptor(
            project_id=project_id,
            name=project["name"],
            source_path=Path(connection["path"]),
            language=language,
            framework=framework,
            source_revision=connection["head"],
        )
        return project, connection, descriptor

    @staticmethod
    def _snapshot_summary(snapshot):
        return {
            "snapshot_id": snapshot.snapshot_id,
            "project_id": snapshot.project_id,
            "revision": to_primitive(snapshot.revision),
            "created_at": snapshot.created_at.isoformat(),
            "content_fingerprint": snapshot.content_fingerprint,
            "counts": {
                "apis": len(snapshot.apis),
                "schemas": len(snapshot.schemas),
                "relationships": len(snapshot.relationships),
                "diagnostics": len(snapshot.diagnostics),
            },
        }

    def discover(self, project_id: str) -> dict:
        _, connection, descriptor = self._project(project_id)
        root = descriptor.source_path
        if descriptor.language == "java":
            apis = tuple(JavaSpringMvcControllerScanner().discover(descriptor))
            schemas = tuple(JavaDtoScanner().discover(descriptor))
            effective_map, relationships = JavaSchemaRelationshipDiscovery().discover(root, schemas, apis)
        else:
            apis = tuple(PythonFastApiScanner().discover(descriptor))
            schemas = tuple(PythonPydanticSchemaScanner().discover(descriptor))
            effective_map, relationships = PythonSchemaRelationshipDiscovery().discover(root, schemas, apis)
        effective = tuple(effective_map[key] for key in sorted(effective_map))
        diagnostics = []
        for schema in schemas:
            diagnostics.extend(schema.diagnostics)
        for view in effective:
            diagnostics.extend(view.diagnostics)
        for relation in relationships:
            diagnostics.extend(relation.diagnostics)

        # Close the scan race: never persist source parsed across a HEAD/worktree change.
        current = self.projects.connection(project_id)
        if (not current.get("available") or current.get("head") != connection.get("head")
                or current.get("dirty") or current.get("branch") != connection.get("branch")):
            raise QualityAssetError(
                "The repository changed during discovery. No snapshot was saved; retry after the worktree is stable and clean."
            )

        revision = ProjectRevision(
            project_id=project_id,
            revision=connection["head"],
            branch=connection.get("branch"),
        )
        snapshot = QualityAssetSnapshotBuilder().build(
            revision,
            apis=apis,
            schemas=schemas,
            effective_schemas=effective,
            relationships=relationships,
            diagnostics=diagnostics,
        )
        repository = self._repository(project_id)
        repository.save_snapshot(snapshot)
        return self._snapshot_summary(snapshot)

    def snapshots(self, project_id: str) -> dict:
        repository = self._repository(project_id)
        values = [repository.load_snapshot(item) for item in repository.list_snapshots(project_id)]
        values.sort(key=lambda item: (item.created_at, item.revision.revision), reverse=True)
        return {"snapshots": [self._snapshot_summary(item) for item in values]}

    def summary(self, project_id: str) -> dict:
        repository = self._repository(project_id)
        snapshots = [repository.load_snapshot(item) for item in repository.list_snapshots(project_id)]
        if not snapshots:
            return {"available": False, "snapshot": None, "counts": {"apis": 0, "schemas": 0, "relationships": 0, "diagnostics": 0}}
        snapshots.sort(key=lambda item: (item.created_at, item.revision.revision), reverse=True)
        snapshot = snapshots[0]
        return {"available": True, "snapshot": self._snapshot_summary(snapshot),
                "counts": self._snapshot_summary(snapshot)["counts"]}

    def list_assets(self, project_id: str, asset_type: str, query: str = "") -> dict:
        if asset_type not in {"apis", "schemas"}:
            raise QualityAssetError("Asset type must be 'apis' or 'schemas'")
        repository = self._repository(project_id)
        summary = self.summary(project_id)
        if not summary["available"]:
            return {"snapshot": None, "items": [], "total": 0}
        snapshot = repository.load_snapshot(summary["snapshot"]["snapshot_id"])
        needle = query.strip().casefold()
        if asset_type == "apis":
            items = [{
                "id": item.api_id,
                "path": item.endpoint.path,
                "methods": list(item.endpoint.http_methods),
                "operation": item.operation.name,
                "controller": item.operation.controller,
                "summary": item.operation.summary,
                "lifecycle_status": item.lifecycle_status,
                "confidence": item.confidence,
                "permissions": list(item.security.permissions),
                "evidence_count": len(item.evidence),
            } for item in snapshot.apis]
            if needle:
                items = [item for item in items if needle in " ".join(str(item.get(key) or "") for key in ("path", "operation", "controller", "lifecycle_status", "permissions")).casefold()]
        else:
            items = [{
                "id": item.name,
                "name": item.name,
                "field_count": len(item.fields),
                "parent_schema_refs": list(item.parent_schema_refs),
                "evidence_count": len(item.evidence),
                "diagnostic_count": len(item.diagnostics),
            } for item in snapshot.schemas]
            if needle:
                items = [item for item in items if needle in (item["name"] + " " + " ".join(item["parent_schema_refs"])).casefold()]
        items.sort(key=lambda item: (item.get("path") or item.get("name") or "").casefold())
        return {"snapshot": summary["snapshot"], "items": items, "total": len(items)}

    def get_asset(self, project_id: str, asset_type: str, asset_id: str) -> dict:
        repository = self._repository(project_id)
        summary = self.summary(project_id)
        if not summary["available"]:
            raise QualityAssetNotFoundError("No discovery snapshot exists. Run asset discovery first.")
        snapshot = repository.load_snapshot(summary["snapshot"]["snapshot_id"])
        if asset_type == "apis":
            asset = next((item for item in snapshot.apis if item.api_id == asset_id), None)
            if asset is None:
                raise QualityAssetNotFoundError("API asset was not found")
            relations = [item for item in snapshot.relationships if item.source_ref == asset.api_id or item.target_ref == asset.api_id]
        elif asset_type == "schemas":
            asset = next((item for item in snapshot.schemas if item.name == asset_id), None)
            if asset is None:
                raise QualityAssetNotFoundError("Schema asset was not found")
            relations = [item for item in snapshot.relationships if item.source_ref == asset.name or item.target_ref == asset.name]
        else:
            raise QualityAssetError("Unknown asset type")
        return {"snapshot": summary["snapshot"], "asset": to_primitive(asset),
                "relationships": to_primitive(relations)}

    def get_asset_reference(self, project_id: str, asset_ref: str) -> dict:
        """Resolve a relationship reference without probing one asset type and causing a 404."""
        repository = self._repository(project_id)
        summary = self.summary(project_id)
        if not summary["available"]:
            raise QualityAssetNotFoundError("No discovery snapshot exists. Run asset discovery first.")
        snapshot = repository.load_snapshot(summary["snapshot"]["snapshot_id"])
        api = next((item for item in snapshot.apis if item.api_id == asset_ref), None)
        if api is not None:
            relations = [item for item in snapshot.relationships if item.source_ref == api.api_id or item.target_ref == api.api_id]
            return {"snapshot": summary["snapshot"], "asset_type": "apis", "asset": to_primitive(api),
                    "relationships": to_primitive(relations)}
        schema = next((item for item in snapshot.schemas if item.name == asset_ref), None)
        if schema is not None:
            relations = [item for item in snapshot.relationships if item.source_ref == schema.name or item.target_ref == schema.name]
            return {"snapshot": summary["snapshot"], "asset_type": "schemas", "asset": to_primitive(schema),
                    "relationships": to_primitive(relations)}
        raise QualityAssetNotFoundError("Referenced API or Schema asset was not found")

    def relationships(self, project_id: str) -> dict:
        repository = self._repository(project_id)
        summary = self.summary(project_id)
        if not summary["available"]:
            return {"snapshot": None, "relationships": []}
        snapshot = repository.load_snapshot(summary["snapshot"]["snapshot_id"])
        return {"snapshot": summary["snapshot"], "relationships": to_primitive(snapshot.relationships)}

    def compare(self, project_id: str, base_snapshot_id: str, head_snapshot_id: str) -> dict:
        repository = self._repository(project_id)
        try:
            base = repository.load_snapshot(base_snapshot_id)
            head = repository.load_snapshot(head_snapshot_id)
        except (FileNotFoundError, KeyError) as exc:
            raise QualityAssetNotFoundError("One or both selected snapshots were not found") from exc
        if base.project_id != project_id or head.project_id != project_id:
            raise QualityAssetError("Snapshots must belong to the selected project")
        diff = QualityDiffEngine().compare(base, head)
        repository.save_diff(diff)
        payload = to_primitive(diff)
        payload["counts"] = diff.counts
        return payload

    def get_diff(self, project_id: str, diff_id: str) -> dict:
        repository = self._repository(project_id)
        try:
            payload = repository.load_diff_payload(diff_id)
        except FileNotFoundError as exc:
            raise QualityAssetNotFoundError("Quality diff was not found") from exc
        if payload.get("project_id") != project_id:
            raise QualityAssetNotFoundError("Quality diff was not found")
        payload["counts"] = {
            kind: sum(1 for item in payload.get("changes", ()) if item.get("change_type") == kind)
            for kind in ("added", "removed", "modified")
        }
        return payload
