# P5.2 — Docker-Isolated Execution Specification

**Status:** implemented, independently verified, and frozen at `7d2115d0b12cb02e958dc10bd8c3a99bc369f3f0`  
**Depends on:** frozen P5.1 Executor contract at `6761f16b12485348bb5364c3000008486120522d`  
**Scope:** single-host Docker execution, workspace containment, container hardening, resource bounds, timeout/cancellation, output capture, and deterministic cleanup.

## 1. Purpose and trust boundary

P5.2 adds a Docker-backed executor for project-specific and untrusted test workloads. It complements rather than replaces `LocalProcessExecutor`, which remains restricted to trusted host commands.

Docker isolation is a defense-in-depth boundary, not a claim of perfect containment against kernel/container-runtime vulnerabilities or a hostile Docker daemon administrator. The host Docker socket is used by the trusted platform executor only and must never be mounted into the workload container.

## 2. Design

- Implement `DockerExecutor` behind the existing `Executor.execute(ExecutionRequest, cancel_event)` protocol.
- Use the Docker CLI through argument vectors with `shell=False`; do not add a Docker SDK dependency.
- Use the configured image, never an image supplied through `ExecutionRequest.command`.
- Mount only a configured workspace root at `/workspace`; the request working directory must resolve beneath that root. The workspace mount is writable because test tools may need to create reports. No other host paths are mounted.
- Run with a non-root UID:GID, `--cap-drop=ALL`, `no-new-privileges`, `--read-only` root filesystem, bounded `/tmp` tmpfs, `--pids-limit`, `--memory`, and `--cpus`.
- Default network policy is `none`. Network-enabled execution is not part of this increment.
- Do not pass host environment wholesale. Only request-provided environment entries with shell-style identifier keys and newline-free values are passed through a private mode-0600 temporary env file; values stay out of the Docker CLI argument list and host Docker CLI process environment. The env file is removed after container start/run returns. Docker CLI control variables are separately allowlisted.
- Container names are derived from validated execution IDs plus a random suffix. The executor removes the container in a finally path, including after timeout or cancellation.
- stdout/stderr and process outcomes are returned through the existing `ExecutionResult`; bounded capture and status semantics remain consistent with P5.1.

## 3. Configuration

`DockerExecutionConfig` contains the configured image, resolved workspace root, Docker executable, non-root user, CPU/memory/PID limits, tmpfs size, termination grace, and Docker CLI environment allowlist. Configuration is validated at construction. Resource limits must be finite and positive; PID limit must be positive; user must be a numeric non-root UID:GID pair.

The initial executor supports a single configured image and one workspace mount. Image pulling, registry credentials, remote Docker contexts, network access, arbitrary bind mounts, privileged mode, devices, host PID/network namespaces, and Docker socket mounts are out of scope.

## 4. Lifecycle

1. Validate request and ensure its resolved working directory is a descendant of the configured workspace root.
2. Build a deterministic Docker argument vector with security/resource flags and the configured image.
3. Start the container attached with a unique name and no automatic removal, so cleanup remains explicit and observable.
4. Delegate bounded stdout/stderr, timeout, and cooperative cancellation of the Docker CLI process to the P5.1 local process primitive.
5. In all cases, reconcile the named container with repeated `docker container inspect` and `docker rm --force` calls until absence is confirmed. A missing-container response from a single `rm` is not proof of cleanup: the Docker daemon may still be completing an in-flight create after the local CLI is cancelled or timed out. If no container has appeared, retain an absence-observation window for the full cleanup deadline; after a container is observed, require a quiet absence interval after removal. Cleanup is bounded by `cleanup_timeout_seconds`. If the daemon completes container creation only after the full never-seen absence-observation window expires, the executor cannot guarantee reclamation; it returns `ContainerCleanupTimeout` rather than reporting cleanup success. No post-window orphan sweeper is included in P5.2.
6. Cleanup failure must never turn a successful workload into a success result. Preserve an existing workload failure, timeout, or cancellation status while attaching `ContainerCleanupError` evidence; a successful workload with unconfirmed cleanup becomes `ERROR`.
7. Map normal exit, non-zero exit, timeout, cancellation, Docker/launch failure, and cleanup failure to the existing terminal statuses.

A Docker daemon outage or unavailable CLI returns a structured `ERROR`; it must not fall back to host execution.

## 5. Security requirements

- No shell command construction or interpolation.
- Never run as UID 0; never use privileged mode.
- Drop all Linux capabilities and enable no-new-privileges.
- Read-only container root filesystem; only the workspace bind mount and bounded temporary filesystem are writable.
- Network disabled by default and fixed to `none` in P5.2.
- CPU, memory, and PID limits always applied.
- Workspace path traversal and symlink escapes rejected after path resolution.
- No host home, SSH keys, cloud credentials, environment wholesale, Docker socket, devices, or arbitrary host directories mounted.
- Do not log environment values.
- Cleanup runs after every attempted container start and is bounded by a timeout.

## 6. Verification and known boundary

Independent read-only acceptance passed at `7d2115d0b12cb02e958dc10bd8c3a99bc369f3f0`:

- Full suite: 98 passed, 2 skipped, 0 failed, 0 warnings; collection-warning-as-error run also passed.
- Preflight, run-tests, and postflight all exited successfully.
- Real Docker integration: 2 passed using the locally available `python:3.11-slim` image; no image was pulled.
- Real-container probes confirmed non-root identity, network disabled, read-only root, dropped capabilities, no-new-privileges, bounded resources, workspace-only mount, and no host environment leakage.
- Success, non-zero exit, timeout, and cancellation all ended with the named container absent. Twelve additional short-timeout/cancellation stress iterations left zero orphan containers.
- No Critical, High, or Medium findings.

Known bounded limitation: a Docker daemon creation delayed beyond the configured `cleanup_timeout_seconds` observation window may still produce a late orphan container. P5.2 reports `ContainerCleanupTimeout` and does not claim absolute reclamation in that case. A post-window orphan sweeper is not implemented.

## 7. Non-goals

No distributed runner/fleet, remote executor, scheduler, Docker-in-Docker, runtime node registration, network allowlists, image build/pull orchestration, secret broker, arbitrary mount API, HTTP test runner, JUnit parsing, persistence, AI diagnosis, or CI integration.

## 8. Acceptance

- Existing P5.1 tests and behavior remain unchanged.
- Unit tests validate configuration, command construction, workspace containment (including symlinks), non-root/security flags, explicit environment passing, bounded resource flags, status mapping, delayed daemon container creation after CLI timeout/cancellation, repeated inspect/remove reconciliation, and cleanup failure behavior using a fake Docker CLI or mocked process primitive.
- Docker integration tests run only when Docker is available; otherwise they are explicitly skipped and the report records that limitation.
- A real container probe demonstrates non-root identity, no network, read-only root filesystem, workspace-only write access, bounded resources, captured output, and removal after success, failure, timeout, and cancellation.
