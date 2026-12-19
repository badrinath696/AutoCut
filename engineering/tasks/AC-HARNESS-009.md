# AC-HARNESS-009 — Private staged sources

## Scope

**Design approved. Implementation paused.** Starting evidence is [b874898](https://github.com/badrinath696/AutoCut/commit/b8748989b3fedee2926181e90defeb2dba6995cc). Recheck the actual implementation base after documentation integration. This is [concatenation plan Task 3](../../docs/versions/v0.1-concatenation-implementation-plan.md), historically Task 15. T1 supplies the resource and error contracts. T2 provides shared process infrastructure. Task 3 can proceed independently of final CFR and codec choices once authorized.

Candidate scope is `app/media_tools/staging.py`, staging-specific tests and associated task evidence. Exclude trim edits, subprocess refactors, dependency or workflow changes, production decoded adapters, concatenation execution, publication implementation and research features. No modification of source media. See the [design](../../docs/versions/v0.1-concatenation-design.md).

## AC-HARNESS-009-D • owner decisions

The owner approved D01–D05 on 15 December 2026. This reconstruction follows the R2 historical reconciliation. The earlier 009-T questions and alternatives are superseded where they differ. These identifiers are independent of AC-R3-D01 through D16.

### D01 • Internal session and errors

Use an internal StagingSession or equivalent context-managed lifecycle. Reuse MediaToolErrorCategory and preserve underlying resource error semantics. Classify by actual cause.

| Cause | Category |
|---|---|
| Invalid source or destination | INVALID_ARGUMENT |
| Missing source | MEDIA_NOT_FOUND |
| Byte budget exceeded | OUTPUT_LIMIT |
| Verified digest mismatch | INVALID_OUTPUT |
| Lock acquisition or filesystem operation fails | PROCESS_FAILED |
| Cancellation | CANCELLED |
| Deadline exceeded | TIMEOUT |
| Required locking capability unsupported | TOOL_UNAVAILABLE |

A failed identity check cannot be treated as proof that paths are different. Preserve the underlying cause. Specify any remaining ambiguous exception translation before implementation.

### D02 • Isolation

Require an explicitly supplied trusted application-private root on a local fixed Windows NTFS volume. Verify isolation and inherited permissions. Reject public, untrusted, network, unsupported or unsafe reparse-point paths. Fail closed when privacy cannot be established. Never change existing user or project directory permissions. Use a unique owned job directory and exclusive creation for each file. Deployment path and provisioning remain open.

### D03 • Occurrences

Validate at least two nonempty, readable regular source occurrences and a safe, absent destination. Resolve valid source symlinks and hard links. Reject broken or inaccessible sources, destination aliases and uncertain identities. Preserve order. Stage A, B, A as three independent copies and charge all occurrences. No deduplication or cache. A source alias is distinct from an unsafe staging-root traversal.

### D04 • Six mandatory injected limits

| Dimension | Verification obligation |
|---|---|
| SOURCE_CLIP_COUNT | Count source occurrences per job, including repetitions. |
| STAGED_SOURCE_BYTES | Check each clip before writes. |
| AGGREGATE_STAGED_SOURCE_BYTES | Account cumulatively across copies. |
| TEMPORARY_DISK_BYTES | Observe peak temporary use, including partial files. |
| JOB_WALL_MS | Apply the remaining job deadline during copy and verification. |
| CLEANUP_DEADLINE_MS | Bound cleanup separately and report remaining resources on expiry. |

The original matrix named five dimensions in its questions. The approved version adds JOB_WALL_MS. Require all six before side effects, preserve ResourceNotBudgetedError semantics for missing configuration and enforce logical limits per chunk. Check staging-volume free space before copying. This does not reserve space. Account conservatively for short or failed writes. No production limits or numeric free-space margin have been selected.

### D05 • Native protection

Use Windows CreateFileW with GENERIC_READ, FILE_SHARE_READ and OPEN_EXISTING on supported storage. Do not add pywin32. Reject unsupported production platforms including Linux and macOS. Portable contract tests can run there. No advisory-lock fallback.

## Failure precedence and handoff

Classify the primary cause under D01. A cancellation is CANCELLED. A job deadline or cleanup deadline that is itself the primary failure is TIMEOUT. An ordinary primary lock or filesystem failure is PROCESS_FAILED. When cleanup fails or expires after a primary failure, preserve the earlier category and attach cleanup diagnostics, including any resources still held. Never claim cleanup succeeded if resource release is uncertain.

For downstream integration, finish required QC, release all staged handles and remove required staged inputs before publishing. A failure in any required step blocks publication. Attempt safe removal of temporary output and report any residuals. Once publication succeeds, a subsequent auxiliary cleanup failure produces a warning with the actual published destination. Task 3 supplies staging behaviour only. Tasks 6–8 own the integration and publication checks.

## Lifecycle and acceptance

1. Check inputs, root, budget completeness, cancellation and remaining time. Detect identity changes between preflight and opening. Never overwrite the destination.
2. Stream the copy and compute SHA-256 over copied bytes. Immediately acquire the write/delete-denying handle for each completed copy. Rehash through the protected handle and verify identity and digest before exposing a staged path.
3. Keep all required handles alive through downstream QC. Only verified staged paths may reach subsequent tools. This establishes equality with the observed copy stream. Arbitrary concurrent original-source mutation can escape detection.
4. Release handles before deleting owned files. Attempt remaining releases after a failure. Where closure or directory ownership is uncertain, avoid unsafe deletion and report residual resources. Preserve the primary error with secondary cleanup notes and respect the deadline.
5. Require [the independent matrix](AC-HARNESS-009-tests.md), native Windows behaviour and actual FFprobe/FFmpeg reads. Record the fixture properties, tool builds, permitted reads, denied changes, hashes, cleanup and all skips. Portable tests cannot certify native behaviour.

## Evidence and authorization

Task 009-T supplies test design and prior feasibility observations only. No implementation revision, test execution, review verdict or hosted run is recorded for 009-I. Obtain separate authorization for the bounded implementation. Review the resulting diff and local evidence independently. Obtain authorization for commit and push, verify hosted checks at the exact revision, then seek owner acceptance and integration authorization. Production concatenation remains disabled.
