# Manual Claude Tasks as First-Class Independent Verification

## Status and scope

This document defines the product contract for integrating QEP's existing manual Claude test-task workflow into the quality platform. It is a Stage 3 browser/productization increment over the existing HTML/JavaScript application. It does not authorize PostgreSQL migration, React migration, a new Agent Runtime, or changes to the private qe-monitor execution engine unless a separately reviewed contract requires them.

The feature must reuse the existing P4/P5 domain boundaries. It must not redefine the meaning of a test asset or a platform-owned verification run.

## 1. Domain boundaries

Three concepts must remain distinct:

1. **Test assets (P4):** reusable test intent and design, including TestScenario, TestCase, steps, assertions, approval/lifecycle and API/schema/risk coverage.
2. **Platform execution (P5):** QEP-owned VerificationRun, ExecutionRecord, TestCaseResult, parser-produced TestReport and ArtifactRecord. A passed result requires validated execution evidence and reconciliation; AI text or a process exit code is insufficient.
3. **External independent verification:** a bounded external review task executed by qe-monitor/Claude Agent SDK against an exact repository commit. Its result is a separate durable record and must not be fabricated into P5 TestCaseResult or TestReport records.

The existing Claude task panel is an execution/transport view, not yet a durable quality-history workflow.

## 2. External independent-verification record

Introduce a provider-neutral aggregate named IndependentVerification (or an equivalent name consistent with existing naming). It must preserve at least:

- Stable record ID and the immutable external task ID.
- QEP project ID when the task is associated with a registered project.
- Canonical repository URL, branch and full target commit SHA.
- Exact acceptance-prompt snapshot and SHA-256 digest.
- Created/updated/completed timestamps.
- Provider and model identifiers when supplied by the runner; never store credentials.
- External task execution status, independent verification verdict and human acceptance decision as three separate fields.
- Raw normalized report snapshot, summary, findings and evidence references with provenance.
- Correlation references to the original inbox task, event stream and report artifact, without treating the inbox as the only durable business record.
- Schema/format version and source timestamps.

Allowed independent-verification verdicts: PASS, PASS_WITH_WARNINGS, FAIL, BLOCKED, INCONCLUSIVE. The external task status is a separate state machine. Human acceptance is a separate append-only decision stream: PENDING, ACCEPTED, REJECTED, ACCEPTED_WITH_FOLLOW_UP. The agent/runner may not write or infer the human decision.

The initial implementation may use the existing single-host JSON persistence convention. It must remain project-scoped and versioned, with safe IDs, atomic writes, corruption detection and immutable source snapshots. PostgreSQL is a later migration stage; do not introduce a second database now.

## 3. Linking rules

- Resolve a QEP project only when its configured repository URL matches the submitted repository under a documented canonicalization rule. If no unique project matches, retain the record as unassociated rather than guessing.
- The target commit SHA is the primary revision identity. Branch is submission context, not proof that the SHA belongs to that branch.
- Keep an explicit association between the external task and the durable independent-verification record. Retries or duplicate events must be idempotent.
- Findings and evidence belong to the independent-verification record and retain their source report identity. They are not automatically P6 Findings and are not TestCaseResults.
- A human may explicitly promote a validated finding into the P6 Finding lifecycle in a later workflow. Promotion must preserve provenance and must not silently duplicate or overwrite a Finding.
- An independent-verification record may reference a P5 VerificationRun only through an explicit validated relation. It must not create a synthetic P5 run simply to make the result appear in the execution workbench.
- Test assets remain reusable definitions. Do not write execution status, verdict or report content into TestScenario/TestCase.

## 4. User workflows

The browser must support:

1. Submit a manual independent-verification task with repository URL, branch, exact SHA and prompt snapshot.
2. Show task transport/execution status while it is running, without conflating status and verdict.
3. Persist and display the final normalized report, findings and evidence.
4. Browse project-scoped independent-verification history and filter by commit, verdict and human decision.
5. Open a detail view with exact prompt hash, provider/model, task timeline, report, finding/evidence provenance and links to the target commit.
6. Record a human acceptance decision with a required note for rejection or follow-up; preserve actor, timestamp and append-only history.
7. Re-open a task by task ID after a browser timeout or refresh; do not depend on an in-memory polling loop.

The existing standalone Claude task panel may remain the submission surface initially, but successful completion must lead to a durable project/revision-linked record and a history/detail view.

## 5. Inbox and report contract hardening

- Resolve the configured inbox once through a shared helper. An explicitly configured value must be a non-empty absolute path; invalid configuration fails closed with a clear 503. Do not silently reinterpret an empty or relative path as the process working directory.
- The QEP and qe-monitor consumers must use the same documented task, state-directory, event and report contract. Document exact filenames, schemas, lifecycle statuses, event payload shape, report payload shape, atomic publication and temporary-file behavior.
- Parse JSONL events defensively: every non-empty line must be an object with a valid status and required event fields; malformed records return a controlled corruption error, not a traceback.
- Parse report JSON defensively and distinguish absent, malformed, unsupported-version and permission-denied states.
- Ignore temporary files and require atomic publication of completed event/report files.
- Preserve least-privilege shared-directory permissions. Document group ownership, setgid, umask, read/write responsibilities and the fact that the current deployment has already validated bidirectional QEP/qe-monitor access.
- Bound request bodies in bytes consistently with the prompt character limit. Return clear 413/400 errors before attempting to parse oversized bodies.
- Validate GitHub URL path segments and Git ref syntax at the input boundary. Verify repository/commit existence and SHA identity using a bounded provider adapter where network access is explicitly permitted; distinguish invalid references from provider unavailability. Do not claim branch ancestry unless it is actually checked.
- Add request media-type and same-origin protections appropriate to the localhost single-user service. Do not imply that these replace authentication if the service is later exposed to an untrusted network.

## 6. Frontend correctness

- Prevent duplicate submissions while a task is active.
- Ensure only the current task's polling response can update the UI; cancel/ignore stale polling work when a new task is submitted or the project changes.
- Preserve the submitted prompt hash and task identity after the first poll.
- Display unknown future statuses safely and distinctly.
- On timeout or transient fetch failure, preserve the task ID and provide a direct refresh/re-query action.
- Display verdict, task status and human acceptance decision in separate sections.
- Provide list/detail/history rather than making the latest task result disappear when the page is refreshed.

## 7. Ordered implementation and acceptance dependencies

Deliver coherent increments in this order:

### A. Contract and storage foundation

- Confirm current main SHA, project matching behavior, inbox event/report schemas and qe-monitor producer behavior.
- Implement versioned IndependentVerification and append-only human-decision records with atomic JSON persistence, idempotent task correlation and project/revision listing.
- Add unit tests for model validation, repository round-trip, immutability, corruption, concurrency/idempotency and decision transitions.
- Do not change P4 or P5 record semantics.

### B. Inbox and submission boundary

- Add absolute-path inbox validation, strict event/report parsing, bounded request-body handling, safe GitHub URL/ref validation and controlled error mapping.
- Add deterministic API tests for invalid configuration, oversized/malformed requests, invalid refs, permission errors, corrupt events/reports and normal task creation/status.
- Confirm qe-monitor task/event/report schema compatibility against its actual implementation and tests before changing either side.

### C. Result ingestion and history API

- Idempotently upsert task lifecycle/report snapshots into IndependentVerification when polled or through a bounded synchronization path.
- Add project-scoped list/detail APIs, commit/verdict/decision filters and append-only human acceptance/rejection APIs.
- Preserve orphan/unmatched tasks without guessing a project association.

### D. Browser workflows

- Add an Independent Verification history/detail view and human decision workflow.
- Harden submission/polling/timeout/re-query behavior.
- Keep this area separate from the Test Asset Library and the P5 execution-results workbench.

### E. P5 results browser

- Separately expose existing persisted VerificationRun, ExecutionRecord, TestCaseResult, TestReport and ArtifactRecord records through read-only project-scoped APIs and browser views.
- Preserve parser/reconciliation provenance and safe artifact retrieval limits.
- Do not enable execution launch as part of a read-only results browser unless the executor orchestration is separately productized and accepted.

### F. Governance and regression promotion

- Only after durable external-verification history exists, design explicit reviewed promotion of findings into P6 Finding lifecycle and reviewed regression design into P4 TestScenario/TestCase.
- Preserve source report, commit, actor and evidence provenance. No automatic conversion from prose to passed test cases.

## 8. Acceptance criteria

- Test assets remain unchanged when an external Claude task completes.
- A completed task is durably queryable after QEP restart and browser refresh.
- Every record can be traced to one project (or explicitly unassociated), repository, branch, exact commit SHA, prompt hash and external task ID.
- Task execution status, agent verdict and human acceptance decision are never collapsed into one field.
- A Claude PASS_WITH_WARNINGS remains PASS_WITH_WARNINGS; an outer transport schema mapping does not erase the original verdict.
- A narrative finding cannot create a passed TestCaseResult or P5 TestReport.
- P5 results remain separately browseable from their persisted records.
- Corrupt/missing/unsupported external events and reports fail safely and visibly.
- Duplicate polls/events do not create duplicate records or decisions.
- Deterministic checks run in GitHub Actions; local Claude acceptance is reserved for uncovered cross-process, permissions and real-runtime risks.
- The feature is independently accepted against an exact commit SHA before it is described as productized.
