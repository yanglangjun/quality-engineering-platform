# API and Quality Engineering Backend

The Python package contains the platform's source discovery, quality-asset, AI-assisted analysis, test-asset, execution, verification, governance, and Web service capabilities.

## Implemented capability areas

- Technology-neutral project, API asset, discovery result, and Evidence models.
- Adapter protocol, registry, dispatcher, and normalization boundary.
- Java Tree-sitter Spring MVC Controller scanner, including route and lifecycle/deprecation metadata.
- Java DTO scanner for fields, inheritance/type references, validation/Jackson metadata, generics/arrays, and source Evidence.
- Effective inherited schema projection and API/DTO relationship discovery (D2).
- Project revisions, immutable quality snapshots, semantic fingerprints, structured diffs, and deterministic impact analysis (D3).
- AI risk analysis, structured test proposals, review lifecycle, and proposal-to-test-asset workflow.
- TestScenario/TestCase models, lifecycle, JSON persistence, and coverage analysis.
- Regression selection and RegressionPlan management.
- Local process and Docker execution adapters.
- Verification run/result/report/artifact records, controlled test workload execution, JUnit parsing, and result reconciliation.
- Quality gates, quality history, Finding lifecycle, RepairTask/fix-commit traceability, repair operations/feedback, and CI quality-gate status CLI.

Implementation is not equivalent to productization. Some backend services are not yet exposed by Web API routes or browser pages. See [Implementation Baseline](../../docs/IMPLEMENTATION_BASELINE.md) for the current layer-by-layer map and [Product Delivery Plan](../../docs/PRODUCT_DELIVERY_PLAN.md) for Web gaps.

## Java Spring MVC discovery

The Controller adapter reads source and extracts routes from `@RestController` / `@Controller`, mapping annotations, explicit `@PreAuthorize` expressions, and deprecation markers. `JavaDtoScanner` discovers declared object schemas, parent references, field/getter validation and Jackson annotations, and generic/array type references. Both scanners use Tree-sitter only; they do not compile, import, build, or execute the inspected project.

## Persistence boundary

The current Project Registry still uses SQLite, while several business-domain repositories use versioned JSON/JSONL files under the platform workspace. The PostgreSQL foundation is now being introduced through SQLAlchemy Core, Alembic and psycopg 3. The initial migration defines the Project Registry schema; application cutover and the remaining JSON-domain migrations are separate work packages. Large execution artifacts remain file-based and are represented in PostgreSQL by metadata, checksum and storage reference.

## Adapter boundaries

Java Spring MVC is the implemented source adapter. Python/FastAPI and PHP adapter directories are extension placeholders, not implemented scanners. OpenAPI ingestion is not established as a complete adapter.

## Development

```bash
python -m pip install -e ".[dev]"
pytest
```
