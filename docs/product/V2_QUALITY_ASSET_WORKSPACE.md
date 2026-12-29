# V2 Quality Asset Workspace

## User workflow

V2 turns the existing Java/Spring discovery, schema relationship, immutable snapshot, and deterministic diff capabilities into a real project workspace.

1. Open a registered Java/Spring Boot project and confirm its configured test branch is checked out.
2. Open **Quality Asset Workspace** and run discovery for the current configured test branch Revision.
3. Browse discovered API endpoints and DTO/schema assets.
4. Inspect source Evidence, field validation/Jackson metadata, API permissions, and discovered relationships.
5. Create another snapshot after checking out a different clean Git revision.
6. Compare the two snapshots to inspect added, removed, and modified assets plus deterministic impact paths.

The discovery process parses source text with Tree-sitter. It does not compile, build, start, or execute the registered project.

## Revision consistency and safety

- Discovery requires the registered repository to be available, its Git worktree clean, and its checked-out branch to match the project's configured test branch.
- The snapshot revision is the exact Git HEAD read immediately before source discovery.
- Dirty or untracked source changes are rejected rather than silently attributed to the last commit.
- Each project is bound to a configured test branch. To compare revisions on that branch, update the branch and run discovery again at the new HEAD; snapshots retain exact commit SHA provenance.
- Discovery reads Java source only. It does not run Maven/Gradle, application code, annotation processors, or project scripts.
- The platform stores snapshots under its configured quality-asset storage root, partitioned by registered project ID. It does not write discovery files into the registered source repository.
- Existing immutable snapshots are idempotent: discovering identical content at the same project revision reuses the same snapshot identity.

## Supported initial extraction

- Spring MVC `@Controller` / `@RestController` route declarations, including class and method mappings.
- API HTTP methods, route paths, Controller and method names, deprecation state, permission annotations, and source Evidence.
- Java DTO object schemas and declared fields.
- Validation and Jackson annotations supported by the Java DTO scanner.
- Source-backed API-to-DTO and DTO-to-DTO relationships, inheritance projections, and unresolved/ambiguous type diagnostics.
- Semantic snapshot fingerprints, structured asset diffs, and graph-based impact paths.

This is source-level discovery, not a claim of complete runtime API coverage. Dynamic routes, generated code, custom framework conventions, and unresolved types may remain undiscovered; the platform preserves diagnostics and Evidence instead of inventing facts.

## HTTP API

All endpoints are project-scoped and served by the existing local web application.

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/projects/{id}/quality-assets/discover` | Discover the current clean Git revision and persist an immutable snapshot |
| GET | `/api/projects/{id}/quality-assets/summary` | Latest snapshot identity and asset counts |
| GET | `/api/projects/{id}/quality-assets/snapshots` | List snapshots for the project |
| GET | `/api/projects/{id}/quality-assets/apis?q=` | Search API assets in the latest snapshot |
| GET | `/api/projects/{id}/quality-assets/apis/{api_id}` | API details, relationships, and Evidence |
| GET | `/api/projects/{id}/quality-assets/schemas?q=` | Search DTO/schema assets |
| GET | `/api/projects/{id}/quality-assets/schemas/{schema_name}` | Schema fields, constraints, relationships, and Evidence |
| GET | `/api/projects/{id}/quality-assets/relationships` | List source-backed asset relationships |
| POST | `/api/projects/{id}/quality-assets/diffs` | Compare two project snapshot IDs and persist the result |
| GET | `/api/projects/{id}/quality-assets/diffs/{diff_id}` | Read a persisted diff |

## Storage configuration

The default quality-asset storage root is the `quality-assets` directory beside the configured `QE_PROJECT_DATABASE`. Set `QE_QUALITY_ASSET_ROOT` to override it. Each registered project receives its own subdirectory containing immutable snapshot payloads and persisted diffs.

## Acceptance focus

- Real RuoYi source discovery, with non-empty APIs, schemas, relationships, and source Evidence.
- Correct API-to-schema navigation and field constraint presentation.
- Rejection of dirty worktrees and unavailable projects.
- Persistence after service restart and idempotent repeat discovery.
- Two-revision semantic diff and impact analysis.
- No execution or modification of the system under test.


## V2.1 acceptance remediation notes

The initial independent browser acceptance found D1–D7. The current remediation batch normalizes legacy Java aliases (including `Jave`), adds editable project metadata, uses a single typed API/Schema reference endpoint, guards stale browser requests, formats nested validation attributes, renders field-level Evidence and Jackson annotation attributes, and infers explicit requiredness from `@NotNull`, `@NotBlank`, and `@NotEmpty`. The Evidence test now asserts the scanner's actual method-node start line, which includes the mapping annotation.
