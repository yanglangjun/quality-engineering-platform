# API Discovery Architecture

## Principles

1. Discovery is a capability, not a Java-only scanner.
2. Framework and source-format specifics stay inside adapters.
3. Downstream components consume canonical API assets.
4. Inputs are read-only; target application code is never executed.
5. Unknown or ambiguous facts remain unknown and are reported, not guessed.

## Layers

- Project input: ProjectDescriptor identifies project, source location, technology hints and optional revision.
- Adapter contract: ApiDiscoveryAdapter exposes adapter_name, supports(project) and discover(project).
- Registry and dispatcher: register adapters and select exactly one supporting adapter. Ambiguous matches fail explicitly.
- Canonical models: ApiAsset, endpoint, operation, security, parameter and evidence objects.
- Normalization/output: validate adapter output and serialize it using a versioned schema in a later stage.

## Adapter families

Language/framework adapters may include Java Spring MVC, Python FastAPI and PHP frameworks. Source-description adapters may include OpenAPI documents. These are separate adapter families; OpenAPI is not a programming language adapter.

Only Java Spring MVC is in the first implementation scope. Other adapters are extension points, not implemented features.

## Safety

Adapters treat target repositories as untrusted, read-only input. They must not import or execute target application code, run build scripts, or invoke project-defined commands. Parsing is bounded and unsupported constructs must produce warnings.
