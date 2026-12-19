# Architecture evolution register

**Owner approval • 19 December 2026**
AC-R3-D01 through AC-R3-D16 govern planning. [ADR-001 through ADR-014](12-architecture-decisions.md) remain accepted. The [009-D contract](../engineering/tasks/AC-HARNESS-009.md) has a separate namespace. The owner authorized standalone drafts only. No row authorizes implementation, publication or integration.

## Architecture

| ID | Decision and rationale | Next evidence or decision |
|---|---|---|
| AC-R3-D01 | Evolve incrementally. Preserve verified safety behaviour and existing investment. | Require a concrete problem, compatibility assessment and regression evidence before migration. |
| AC-R3-D02 | Keep the Python modular monolith and controlled media adapters. Logical boundaries need no empty packages. | For new consumers, identify the supported operation, owner and dependency direction. |
| AC-R3-D03 | Address interface overlap and technical debt in bounded changes. | Review trim results, public exports, shared errors, process duplication, publication reuse and diagnostics. Preserve callers and CI policy. |

## Project and time

| ID | Decision and rationale | Next evidence or decision |
|---|---|---|
| AC-R3-D04 | Keep asset versions, occurrences, segments, decisions and revisions distinguishable. | Verify repeated ranges, split lineage and relinking before freezing persisted identity. |
| AC-R3-D05 | Separate project state, editable decisions and profile-specific render plans. | Reuse one accepted revision for two outputs. Verify that source and accepted decisions remain unchanged. |
| AC-R3-D06 | Preserve exact coordinate mappings, schema versions and recoverable edits. | Define interval boundaries, migration and recovery tests before persistence. Storage technology stays open. |

## Intelligence and computing

| ID | Decision and rationale | Next evidence or decision |
|---|---|---|
| AC-R3-D07 | Combine deterministic analysis and replaceable models. Adapters expose capabilities, errors, timestamps, versions and available confidence. | Swap a test adapter and reject malformed evidence. A missing model must be visible without silent downloads. |
| AC-R3-D08 | Track dependencies and regenerate only affected candidates where reliable. | Change narration or reference and verify stale evidence cannot overwrite accepted work. |
| AC-R3-D09 | Retain local-first operation with an initial 8 GB target. Keep stronger machines and optional providers possible. | Benchmark named profiles. Review remote privacy, consent and failure handling separately. |

## Reliability

| ID | Decision and rationale | Next evidence or decision |
|---|---|---|
| AC-R3-D10 | Coordinate remaining job time, resource usage and cancellation across phases with a separate cleanup deadline. | Test exhaustion between stages and cancellation at completion. Record remaining resources if cleanup expires. |
| AC-R3-D11 | Make verification coverage explicit for each operation. | Demonstrate that a successful process with missing mandatory evidence cannot publish. |
| AC-R3-D12 | Retain risk-proportionate independent verification, source safety and diagnostic privacy. | Keep scope, tests, review, corrections, hosted CI and owner authorization traceable. |

## Delivery and research

| ID | Decision and rationale | Next evidence or decision |
|---|---|---|
| AC-R3-D13 | Preserve [release objectives](11-development-roadmap.md) and distinguish dependencies from release numbers. | Keep 009 as the next candidate. Retain the independent reference and source paths. |
| AC-R3-D14 | Use checkpoints A–D to detect integration problems early. | Obtain bounded authorization and record evidence separately for each experiment. |
| AC-R3-D15 | Specify measurable acceptance before implementing each milestone. | Use [G01–G07](release-acceptance.md) and predeclare fixture-specific tolerances. |
| AC-R3-D16 | Keep [research](../engineering/research.md) separate from shipped commitments. | Require evidence, a stopping rule and an owner decision before promotion. |

## Example review

A user uses identical frames twice and protects only the opening shot. A new reference suggests shorter cuts. Keep separate occurrence IDs, preserve the approved opening and evaluate changes to the other use independently. If an export loses occurrence identity, flag uncertainty. Verify the accepted revision against the render plan before publication. This example illustrates the contracts and does not claim a working constraint engine.
