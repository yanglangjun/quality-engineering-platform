# First-Phase API Test Plan

## Objective
Build an independently maintained API automation suite for RuoYi-Vue Spring Boot 3.x. Validate business behavior, not merely successful HTTP responses.

## Scope

### P0 — Authentication
- Successful login and incorrect credentials.
- Missing or malformed required fields.
- Requests without a token.
- Requests with an invalid token.
- Authenticated access to protected endpoints.

### P0 — User management
- List query, pagination, and supported filters.
- Create a valid user.
- Reject duplicate usernames.
- Validate required fields and invalid inputs.
- Update and delete users.
- Handle nonexistent identifiers.
- Verify persistence and relevant state changes.

### P0 — Role and permission behavior
- Verify authorized access.
- Verify access denial for insufficient permissions.
- Compare behavior across identities with different roles.
- Verify permission changes where setup and teardown are reliable.

### P1 — Department management
Only after P0 is stable: query hierarchy; create/update departments; validate parent/child relationships; verify deletion constraints and status behavior.

## Test design techniques
Use where appropriate: equivalence partitioning, boundary-value analysis, decision tables for permission combinations, state-transition testing for enable/disable behavior, positive/negative/exception-path testing, and data-integrity checks.

## Implementation direction
Initial stack: Java, JUnit 5, REST Assured, and Maven. The suite is independent of RuoYi's own test source. Base URL, credentials, and environment-specific values come from configuration/environment variables; never commit secrets.

## Test data strategy
Use dedicated test identities and clearly prefixed data. Make tests repeatable and safe to rerun. Prepare data during setup and clean up after execution. Avoid execution-order dependencies and destructive tests against shared/production data.

## Assertions and evidence
For each scenario define preconditions, request, data, expected HTTP and business response, expected state change, cleanup, and failure evidence. Do not assume every business failure maps to a non-2xx HTTP status; verify actual response conventions.

## Result model
Distinguish PASS, FAIL, ERROR, SKIPPED, and UNKNOWN. An assertion failure differs from infrastructure errors such as runner crashes, unavailable services, and execution timeouts.

## Exit criteria
P0 scenarios run against local RuoYi; test data setup/cleanup is reliable; repeated runs are consistent; failures include actionable diagnostics; results are machine-readable; suite runs independently from the platform.