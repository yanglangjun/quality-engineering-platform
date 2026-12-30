"""Deterministic semantic comparison of quality-asset snapshots."""
from collections import defaultdict, deque
from dataclasses import asdict
import hashlib
from typing import Any

from api_discovery.models import Evidence
from api_discovery.versioning.fingerprint import fingerprint, normalize_api_path, semantic_value, to_primitive
from api_discovery.versioning.models import QualityAssetSnapshot
from .models import AssetChange, FieldChange, ImpactPath, QualityDiff


def _evidence(value: Any) -> tuple[Evidence, ...]:
    raw = to_primitive(value)
    if isinstance(raw, dict):
        raw = raw.get("evidence", ())
    return tuple(Evidence(**item) for item in (raw or ()) if isinstance(item, dict))


def _details(before: Any, after: Any, prefix: str = "") -> tuple[FieldChange, ...]:
    left, right = semantic_value(before), semantic_value(after)
    changes: list[FieldChange] = []
    def walk(a: Any, b: Any, path: str) -> None:
        if isinstance(a, dict) and isinstance(b, dict):
            for key in sorted(set(a) | set(b)):
                if key not in a or key not in b:
                    changes.append(FieldChange(f"{path}/{key}", a.get(key), b.get(key)))
                else:
                    walk(a[key], b[key], f"{path}/{key}")
        elif a != b:
            changes.append(FieldChange(path or "/", a, b))
    walk(left, right, prefix)
    return tuple(changes)


class QualityDiffEngine:
    def compare(self, base: QualityAssetSnapshot, head: QualityAssetSnapshot) -> QualityDiff:
        if base.project_id != head.project_id:
            raise ValueError("Cannot compare snapshots from different projects")
        before = self._assets(base)
        after = self._assets(head)
        changes: list[AssetChange] = []
        for key in sorted(set(before) | set(after)):
            old, new = before.get(key), after.get(key)
            if old is None:
                kind, old_fp, new_fp = "added", None, fingerprint(new["value"])
            elif new is None:
                kind, old_fp, new_fp = "removed", fingerprint(old["value"]), None
            elif fingerprint(old["value"]) == fingerprint(new["value"]):
                continue
            else:
                kind, old_fp, new_fp = "modified", fingerprint(old["value"]), fingerprint(new["value"])
            changes.append(AssetChange(
                change_id=hashlib.sha256(f"{key}:{kind}:{old_fp}:{new_fp}".encode()).hexdigest(),
                asset_type=(new or old)["type"], asset_key=key, change_type=kind,
                before_fingerprint=old_fp, after_fingerprint=new_fp,
                before_evidence=_evidence(old["raw"]) if old else (),
                after_evidence=_evidence(new["raw"]) if new else (),
                details=_details(old["value"], new["value"], key) if old and new else (),
            ))
        impacts = self._impacts(base, head, changes)
        identity = f"{base.snapshot_id}:{head.snapshot_id}:" + ":".join(item.change_id for item in changes)
        diff_id = hashlib.sha256(identity.encode()).hexdigest()
        return QualityDiff(diff_id, base.project_id, base.snapshot_id, head.snapshot_id, tuple(changes), impacts)

    def _assets(self, snapshot: QualityAssetSnapshot) -> dict[str, dict[str, Any]]:
        assets: dict[str, dict[str, Any]] = {}
        project = snapshot.project_id
        def put(key: str, kind: str, value: Any, raw: Any = None) -> None:
            if key in assets:
                raise ValueError(f"Duplicate asset identity while diffing: {key}")
            assets[key] = {"type": kind, "value": semantic_value(value), "raw": raw if raw is not None else value}
        for api in snapshot.apis:
            methods = ",".join(sorted(api.endpoint.http_methods))
            path = normalize_api_path(api.endpoint.path)
            key = f"api:{project}:{methods}:{path}"
            value = to_primitive(api)
            value["evidence"] = []
            value["security"]["evidence"] = []
            if value.get("deprecation"):
                value["deprecation"]["evidence"] = []
            put(key, "api", value, api)
        for schema in snapshot.schemas:
            put(f"schema:{project}:{schema.name}", "schema", {
                "name": schema.name, "parent_schema_refs": schema.parent_schema_refs,
                "description": schema.description, "additional_properties": schema.additional_properties,
                "annotations": schema.annotations, "diagnostics": schema.diagnostics,
            }, schema)
            for field in schema.fields:
                put(f"field:{project}:{schema.name}:{field.name}", "field", field, field)
        for view in snapshot.effective_schemas:
            put(f"effective:{project}:{view.schema_ref}", "effective_schema", view, view)
            for field in view.fields:
                put(f"effective-field:{project}:{view.schema_ref}:{field.name}", "effective_field", field, field)
        for relation in snapshot.relationships:
            context = next((item.symbol for item in relation.evidence if item.symbol), "")
            put(f"relationship:{relation.source_ref}:{relation.relation}:{relation.target_ref}:{context}",
                "relationship", relation, relation)
        for index, diagnostic in enumerate(sorted(snapshot.diagnostics, key=lambda item: (item.code, item.subject or "", item.message))):
            put(f"diagnostic:{index}:{diagnostic.code}:{diagnostic.subject or ''}", "diagnostic", diagnostic, diagnostic)
        return assets

    def _impacts(self, base: QualityAssetSnapshot, head: QualityAssetSnapshot,
                 changes: list[AssetChange]) -> tuple[ImpactPath, ...]:
        direct = {item.asset_key for item in changes}
        if not direct:
            return ()
        graph: dict[str, set[tuple[str, str]]] = defaultdict(set)
        api_keys: dict[str, str] = {}
        relation_endpoints: dict[str, tuple[str, str]] = {}
        for snapshot in (base, head):
            for api in snapshot.apis:
                methods = ",".join(sorted(api.endpoint.http_methods))
                key = f"api:{snapshot.project_id}:{methods}:{normalize_api_path(api.endpoint.path)}"
                api_keys[api.api_id] = key
            schema_refs = {schema.name for schema in snapshot.schemas}
            schema_nodes = {f"schema:{snapshot.project_id}:{name}" for name in schema_refs}
            api_nodes = set(api_keys.values())
            for rel in snapshot.relationships:
                # Unresolved/external types are diagnostic facts, not graph vertices.
                if rel.relation == "unresolved_type":
                    continue
                source = api_keys.get(rel.source_ref)
                if source is None and rel.source_ref in schema_refs:
                    source = f"schema:{snapshot.project_id}:{rel.source_ref}"
                if source not in schema_nodes | api_nodes or rel.target_ref not in schema_refs:
                    continue
                target = f"schema:{snapshot.project_id}:{rel.target_ref}"
                graph[source].add((target, rel.relation))
                graph[target].add((source, rel.relation))
                context = next((item.symbol for item in rel.evidence if item.symbol), "")
                relation_key = f"relationship:{rel.source_ref}:{rel.relation}:{rel.target_ref}:{context}"
                relation_endpoints[relation_key] = (source, target)

        starts: set[str] = set()
        for changed in direct:
            if changed.startswith("field:") or changed.startswith("effective-field:"):
                parts = changed.split(":")
                if len(parts) >= 4:
                    starts.add(f"schema:{parts[1]}:{parts[2]}")
            elif changed.startswith("schema:") or changed.startswith("effective:"):
                if changed.startswith("effective:"):
                    _, project_id, schema_ref = changed.split(":", 2)
                    starts.add(f"schema:{project_id}:{schema_ref}")
                else:
                    starts.add(changed)
            elif changed.startswith("relationship:"):
                starts.update(relation_endpoints.get(changed, ()))

        found: dict[str, ImpactPath] = {}
        for start in sorted(starts):
            queue = deque([(start, (start,), ())])
            visited = {start}
            while queue:
                current, path, rels = queue.popleft()
                for neighbor, relation in sorted(graph.get(current, ())):
                    if neighbor in visited:
                        continue
                    visited.add(neighbor)
                    next_path, next_rels = path + (neighbor,), rels + (relation,)
                    if neighbor not in direct:
                        found.setdefault(neighbor, ImpactPath(neighbor, False, next_path, next_rels))
                    queue.append((neighbor, next_path, next_rels))
        for key in direct:
            found[key] = ImpactPath(key, True, (key,), ())
        return tuple(found[key] for key in sorted(found))
