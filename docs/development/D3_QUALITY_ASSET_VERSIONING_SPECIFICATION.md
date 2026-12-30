# D3 — Quality Asset Versioning and Diff Analysis Specification

**Status:** Frozen for implementation  
**Scope:** API + DTO + fields + validation + Jackson behavior + inheritance projections + relationships + deterministic impact analysis  
**Storage:** Repository abstraction with immutable JSON snapshots  
**Identity:** Independent stable asset keys and content fingerprints

## 1. Goal and boundaries

D3 turns the D0–D2 discovery outputs into immutable, revision-bound quality-asset snapshots, compares two snapshots deterministically, and traces direct changes to affected API/DTO assets through the D2 relationship graph.

D3 is a source-analysis capability. It does not build or execute the target project, run HTTP requests, generate tests, execute tests, call AI providers, or claim runtime compatibility. Test-case linking is deferred until the test-asset work package.

## 2. Inputs

A snapshot is built from project identity and source revision metadata; discovered ApiAsset objects; declared ObjectSchema objects; D2 EffectiveObjectSchema projections; D2 SchemaRelationship objects; and discovery diagnostics.

The builder receives all collections explicitly. It must not silently rerun scanners or infer missing inputs.

## 3. Revision identity

ProjectRevision contains project_id, immutable revision (normally full Git commit SHA), optional branch/repository URL/parent revision, and capture timestamp.

Branch and timestamp are metadata, not revision identity. The same project + revision + identical canonical assets must yield the same content fingerprint. A non-Git revision may be used for exploratory snapshots but must be explicitly marked as non-immutable/unverified; it must not be represented as a commit SHA.

## 4. Asset identity and fingerprints

Identity and content are separate:
- API: project + normalized HTTP method set + normalized endpoint path. If multiple APIs collide on this key, snapshot construction fails; do not silently merge or guess by method/controller name.
- DTO: project + fully qualified schema name.
- Declared field: DTO identity + field name.
- Relationship: source ref + relation kind + target ref + stable source symbol when available (for example, the declaring field or Controller method), so two fields that reference the same DTO remain distinct.
- Effective field: effective DTO identity + field name.

Fingerprint input is canonical JSON (UTF-8, sorted object keys, stable list ordering, compact separators, no NaN). SHA-256 is used. Evidence location, line numbers, excerpts, scan timestamps, branch name, and other provenance-only metadata are excluded from semantic fingerprints. Evidence remains persisted and is attached to change records as before/after provenance. Field declaration order is not semantic; fields are sorted by name. Constraints, annotations, API parameters, permissions, deprecation state, JSON behavior, types, parent refs, and relationship topology are semantic.

A snapshot content fingerprint is computed from sorted per-asset semantic fingerprints and stable diagnostic content. Evidence-only changes must not change the content fingerprint.

## 5. Snapshot model and persistence

QualityAssetSnapshot contains snapshot ID, project ID, ProjectRevision, snapshot format version, APIs, declared schemas, effective schemas, relationships, diagnostics, per-asset fingerprints, aggregate content fingerprint, and creation timestamp.

Snapshots are immutable once published. The JSON repository uses one directory per snapshot and a manifest plus deterministic JSON payload files. Writes occur in a temporary sibling directory, are fully serialized and validated, then atomically renamed into place. A failed write must not leave a published partial snapshot.

Repository contract: save snapshot (idempotent for same snapshot identity/content); load by snapshot ID; list snapshots for a project; save/load a diff result.

The first implementation uses local JSON files and no database dependency. Consumers depend on the repository protocol, not the JSON implementation. The storage root is caller-configurable; default workspace data is under .workspace/quality-assets/ and must be gitignored.

## 6. Diff model and rules

QualityDiff identifies base/head snapshots and contains asset changes, field-level change details, direct changed assets, impacted assets and deterministic impact paths, and aggregate counts.

Change types: added, removed, modified. Unchanged assets are omitted.

Diff compares APIs (route identity plus semantic API contract). Because HTTP method + normalized path form API identity, a method/path change is represented as removal + addition; operation metadata, parameters, security, lifecycle/deprecation, and source adapter changes are modifications. DTO declarations (parent refs, description, additional-properties behavior, annotations, diagnostics and declared fields); fields (type/data_type/type_ref, required, nullable, description, format/default, read/write flags, JSON input/output/inclusion, constraints, annotations, diagnostics); effective schemas; relationships (source, relation, target, confidence and diagnostics); and diagnostics (stable code/message/subject/severity). Evidence is excluded from semantic comparison.

Field details use stable JSON paths and before/after values. Evidence is included from both snapshots when available. Evidence-only movement does not create a semantic change.

## 7. Identity matching and ambiguity

Identity collisions within either snapshot are hard errors. D3 does not attempt heuristic rename detection. An HTTP method/path change therefore appears as one API removal plus one API addition; a DTO rename follows the same remove/add rule.

## 8. Impact analysis

Impact analysis starts from directly changed asset keys and traverses the union of base/head relationship graphs in both directions where semantically appropriate:
- DTO/field changes propagate to APIs that request/response/parameter-reference the DTO, and to DTOs whose fields reference the changed DTO.
- API changes are direct impacts only in this phase.
- Inheritance changes propagate to descendants via inherits.
- Relationship changes include both removed and added edges in the traversal graph.

The analyzer reports direct changes separately from indirect impacts, deduplicates by asset identity, records deterministic paths and relation labels, and never upgrades an indirect impact into a direct change. It does not infer runtime call graphs.

## 9. Diagnostics and compatibility

D3 preserves existing D0–D2 models and public scanner behavior. Core D0–D2 discovery models remain exported from api_discovery.models. D3 snapshot models and services are exposed from api_discovery.versioning; diff models and services are exposed from api_discovery.diff. This package boundary avoids making the core model package depend on higher-level versioning services. Snapshot format version is explicit and loaders reject unsupported future versions. Serialization must preserve nested Evidence and JSON round trips.

## 10. Acceptance criteria

- Same revision and same semantic assets produce identical fingerprints and idempotent snapshots.
- Evidence line movement alone does not alter semantic fingerprints or create a diff.
- API, DTO, field, validation, Jackson, inheritance, effective projection, relationship and diagnostic changes are detected.
- Field order and mapping insertion order do not create false diffs.
- API/DTO identity collisions fail explicitly.
- Path/DTO renames are represented as remove + add, not guessed modifications.
- Inherited base-field changes identify descendant DTOs and related APIs as impacted.
- Snapshot and diff JSON round trips preserve structured content.
- Atomic storage prevents partial published snapshots.
- RuoYi source-only scans produce persistable snapshots with deterministic results; no target build/runtime execution.