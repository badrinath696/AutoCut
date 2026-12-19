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

## AC-R7 consolidated planning decisions

**Owner approval on 19 December 2026.** The owner approved AC-R7-D01–D21 as presented in R7.7 and authorized separate R7.8 documentation drafts. Existing ADR-001–014, AC-R3-D01–D16, AC-HARNESS-009-D01–D05, v0.1–v1.0 objectives and release gates remain controlling. These decisions record planning direction, not implementation or integration authorization. See the [post-v1 roadmap](post-v1-roadmap.md), [technology evolution](technology-evolution.md), [product strategy](product-strategy.md) and [research register](../engineering/research.md).

| ID | Approved planning decision |
|---|---|
| AC-R7-D01 | Preserve the accepted v0.1–v1.0 development objectives and current implementation sequence. AC-HARNESS-009-I remains the next implementation candidate. Research and commercialization activities must not introduce unauthorized scope expansion. |
| AC-R7-D02 | Continue incremental architectural evolution. Retain the Python modular monolith, controlled media adapters, FFmpeg/FFprobe foundation and accepted non-destructive editing principles. Do not replace the architecture or introduce professional-editor feature parity, microservices or unnecessary dependencies without demonstrated need. |
| AC-R7-D03 | Establish v1.x as the product-maturity phase, prioritizing reliability, editing quality, usability, accessibility and professional workflow improvements after v1.0 acceptance. |
| AC-R7-D04 | Include intelligent media organization, semantic search, proxy editing, reliable relinking and project portability in future capability planning, subject to identity and timing verification. |
| AC-R7-D05 | Prioritize controllable AI-assisted editing and selective revision workflows. Provide appropriate correction tools and preserve approved work where reliable evidence permits. Semantic intent-verification innovations require separate research acceptance. |
| AC-R7-D06 | Introduce professional editing interoperability through verified import/export adapters when justified. AutoCut's internal versioned EDL and project representation remain canonical. Unsupported or lost editing properties must be disclosed. |
| AC-R7-D07 | Expand beyond interviews into additional content workflows and advanced multimodal, reference-guided, multilingual, multicamera, audio, visual and multi-deliverable capabilities. Each workflow requires independent feasibility and quality evaluation. |
| AC-R7-D08 | Retain local-first operation and use the current 8 GB Windows machine as the initial through-v1 development target, not a permanent capability limit. Permit future evaluation of stronger local hardware, GPU acceleration and optional consent-based cloud processing through replaceable execution backends. |
| AC-R7-D09 | Evaluate synchronization, accounts, collaboration, connected capture, plugins, automation interfaces and broader platform support only when stable project, identity, security and revision contracts exist. Preserve local operation and avoid premature distributed infrastructure. |
| AC-R7-D10 | Retain the verified CPython 3.14.3 and locked development baseline. Evaluate future dependencies against actual package artifacts, compatible runtimes, installation, execution and packaging evidence before adopting or changing versions. |
| AC-R7-D11 | Use hybrid intelligence: deterministic algorithms, specialized speech and vision models, embeddings, optional LLMs and multimodal models through replaceable adapters. Compare whisper.cpp with faster-whisper for v0.2 and establish conventional visual-analysis baselines before adopting heavier models. |
| AC-R7-D12 | Investigate search, scoring, graph algorithms and constraint optimization as alternatives or complements to generative AI. Candidate editing decisions must remain independently validated, regardless of the decision-generation method. |
| AC-R7-D13 | Evaluate SQLite as the leading local metadata-storage candidate and PySide6 as the leading desktop-interface candidate. Adopt neither until persistence, recovery, usability, performance, packaging and licensing requirements are verified. |
| AC-R7-D14 | Require evidence-based technology selection, dependency provenance, model and dataset rights, resource measurements, independent correctness testing, privacy safeguards and distribution review. Defer custom model training until a specific benefit over simpler alternatives is demonstrated. |
| AC-R7-D15 | Maintain the separate innovation research register. Preserve all eight research directions, withdraw unsupported originality claims, reuse shared architectural foundations and require falsifiable experiments, independent evaluation and explicit owner approval before production promotion. |
| AC-R7-D16 | Consolidate IntentGit and RevAnchor as one research direction. Preserve its 30 controlled verdicts, ten project aggregates and six-export pilot evidence while retaining their limitations. Require trusted lineage or clarification when export-only identity is ambiguous. Resume deferred experiments only when they resolve a material technical question. |
| AC-R7-D17 | Retain the narrowed research directions for ContextGuard, IndicCut, CutCompile, Shoot Into the Draft, Reference Fit Check and narration-aware repair. Treat intent preservation as a product-wide research direction rather than an independently established monolithic innovation. |
| AC-R7-D18 | Position AutoCut as an AI-first application that transforms existing footage into editable drafts, initially focusing on independent talking-head and educational creators and adjacent freelance editing workflows. Interviews remain the first implementation use case, not the complete product boundary. |
| AC-R7-D19 | Evaluate customer value through total editing effort, draft quality, correction workload, revision preservation, export reliability and repeat usage. Do not substitute synthetic research, competitor popularity or AI-generated opinions for verified customer demand. |
| AC-R7-D20 | Investigate commercially sustainable local-first and optional cloud business models. Defer final pricing, billing, subscriptions, paid cloud infrastructure and commercial commitments until product value, utilization and costs are adequately understood. |
| AC-R7-D21 | Retain AutoCut as the current engineering working name, while recognizing the existing commercial name collision. Conduct a separate naming and availability investigation before public commercial launch. Do not rename repository paths, application modules or product identifiers without separate approval. |

### Open implementation boundaries

Resolve residual staging exception translation and provisioning questions under [009-D](../engineering/tasks/AC-HARNESS-009.md) before their dependent operations; no 009-I authorization is implied. Keep production numeric limits, compatibility policies and general rendering gates open until separately approved. Exact schema, timebase/VFR semantics, capabilities, storage and migration, UI toolkit, model choices and weight terms, hardware profiles, license/distribution, interoperability targets, cloud provider/costs, pricing, final name and research promotions require their own decisions. Planning minor versions are provisional; they do not change v1 acceptance or the current task sequence.

For future work retain risk-proportionate verification: recover repository state and accepted decisions, obtain bounded authorization, specify requirements and independent expected results before implementation, perform local verification, independently review and correct findings, separately authorize publication, verify hosted CI and exact revision, then obtain owner acceptance/integration authorization as applicable. Do not manufacture passing evidence or claim independent review from the implementation agent's own checks.
