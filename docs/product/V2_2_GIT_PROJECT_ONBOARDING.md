# V2.2 Git Project Onboarding and Metadata Management

## Product rules

### Built-in project

- The already-cloned local RuoYi repository is a platform built-in project, not a user-created clone.
- Configure it with \`QE_BUILTIN_PROJECT_PATH\`; if omitted, startup checks for \`ruoyi\` under the first allowed project root and can recognize an existing RuoYi-Vue registration.
- Initialization is idempotent: an existing record at the same canonical path is marked built-in rather than duplicated.
- The platform never clones, checks out, builds, or modifies this built-in repository during startup.

### New project registration

1. User enters a remote HTTPS or SSH Git URL.
2. The platform lists remote branches and identifies the remote default branch.
3. User selects the branch to be used for quality analysis and subsequent tests. The default branch is preselected for convenience, but a selection is required.
4. The platform clones only that branch into a managed directory beneath the first configured allowed root.
5. The platform detects likely language/framework from repository manifests. Values explicitly selected in the registration form override detection; otherwise detected values are stored.
6. The project detail page exposes an Edit action so the user can correct detection or registration mistakes without re-registering.
7. The project is bound to the selected test branch.

The browser's primary registration workflow is Clone-based. The legacy local-path registration API remains for compatibility and internal bootstrap, not as the primary user-facing create flow.

### Project and branch semantics

- A project has one configured test branch for the initial single-user workflow.
- Registration requires selecting that branch.
- Asset discovery and future test execution use the project's configured test branch without asking again for each operation.
- Every immutable quality snapshot and future test run must record the exact Git commit SHA actually used. A branch name is not a reproducible version identifier.
- Project settings can change the configured test branch. The platform switches the managed checkout only when the worktree is clean and the target branch exists locally or as a fetched remote-tracking branch.
- If a user manually checks out a different branch, discovery is rejected until the configured branch is restored or changed in project settings.
- Parallel multi-branch workspaces / Git Worktree are deferred.

### Technology metadata

- Language and framework are controlled vocabularies, not free-form text.
- The framework choices depend on the selected language.
- The backend validates the language/framework pair; browser dropdowns are not the security or integrity boundary.
- Manifest detection is a recommendation, not an authoritative classification. The user can correct the detected values.
- Legacy aliases are normalized, including \`Jave\` → \`Java\`, \`SpringBoot\` → \`Spring Boot\`, and common JVM/JS/TS naming variants.

Initial vocabulary:

| Language | Frameworks |
|---|---|
| Java | Spring Boot, Quarkus, Micronaut, Other |
| Python | Django, Flask, FastAPI, Other |
| JavaScript | Express, NestJS, Next.js, Other |
| TypeScript | NestJS, Next.js, Express, Other |
| Go | Gin, Echo, Fiber, Other |
| C# | ASP.NET Core, Other |
| Other | Other |

### Editing project metadata

Project detail provides an Edit action for:
- Project name
- Main language
- Framework
- Notes
- Configured test branch

Repository URL and managed local path are source identity, not ordinary editable metadata. Changing repository origin or moving a checkout requires a separate future repository-migration workflow; users should not be able to type arbitrary filesystem paths into the normal project editor.

### Quality asset corrections

The current batch fixes presentation and navigation defects in discovered assets. It does not mutate the immutable source-discovery snapshot when a user changes an extracted value. A future asset-correction workflow must preserve:
- Immutable raw scanner output
- Separate human correction/override records
- Effective display values derived from raw facts plus approved corrections
- Actor, timestamp, before/after value, and reason for each correction

AI inferences must remain distinguishable from both source facts and human corrections.

## HTTP contract

- \`GET /api/technology-stacks\`: language/framework vocabulary.
- \`GET /api/git/branches?url=...\`: remote branch list and default branch.
- \`POST /api/projects/clone\`: clone a selected remote branch and create a project record.
- \`GET /api/projects/{id}/branches\`: local and remote-tracking branches for the project.
- \`PUT /api/projects/{id}\`: update editable metadata and optionally switch the configured test branch.

The existing \`GET /api/projects\`, project detail, connection, and revision APIs remain available.

## Safety and failure behavior

- Only HTTPS and SSH Git URLs are accepted; local paths and arbitrary Git protocols are not accepted by the Clone endpoint.
- Credentials must be configured through the local Git credential helper / SSH agent. Credential-bearing HTTPS URLs are rejected and must never be persisted.
- Git is invoked with argument arrays and without a shell. Interactive terminal prompting is disabled and operations have timeouts.
- Clone is restricted to a platform-managed directory under an allowed root. Failed clones are cleaned up and do not leave project records.
- Submodules are not recursively cloned.
- Branch names must match a branch actually advertised by the remote.
- A dirty worktree blocks branch switching and quality discovery.
- Built-in RuoYi remains read-only; the platform writes only its own SQLite metadata and quality-asset storage.
- The service remains local/single-user and must not be exposed to an untrusted network.

## V2.1 acceptance remediation

The same delivery batch also addresses the independent acceptance findings:

| Finding | Remediation |
|---|---|
| D1 legacy \`Jave\` prevents discovery | Additive migration and alias normalization; editable project metadata |
| D2 Evidence line assertion fails | Correct the test expectation to the scanner's method-node Evidence start line (line 9, including mapping annotation) |
| D3 API relationship navigation probes Schema then API | Add one typed backend reference resolver; stale async responses cannot overwrite a newer tab/selection |
| D4 nested constraint values render as \`[object Object]\` | Recursively format structured values and validation messages |
| D5 field-level Evidence is hidden | Render each field's Evidence in Schema detail |
| D6 required field always unknown | Infer required=true from explicit \`@NotNull\`, \`@NotBlank\`, and \`@NotEmpty\`; preserve unknown when source does not establish requiredness |
| D7 Jackson details are hidden | Show source annotation names and attributes, including \`JsonFormat\`, \`JsonIgnore\`, and \`JsonProperty\` |

## Acceptance

- Existing RuoYi registration is normalized and can be scanned without re-registering or changing the source checkout.
- V2 unit tests and the complete verification suite pass.
- Real browser discovery renders API/Schema counts, structured constraints, requiredness, field-level Evidence, and Jackson annotations.
- API and Schema relationship navigation makes one request, produces no intentional 404 probe, and stale requests cannot override current navigation.
- Clone and edit workflows use real backend state and persist across restart.
- The verifier remains read-only; no acceptance agent edits project files.
