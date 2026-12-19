# Post-v1 product and capability roadmap

**Owner-approved planning direction, 19 December 2026; version allocations are provisional.** Read with [existing roadmap](11-development-roadmap.md), [evolution decisions](evolution.md), [release acceptance](release-acceptance.md), [product strategy](product-strategy.md), [technology evolution](technology-evolution.md) and [research register](../engineering/research.md).

The existing v0.1–v1.0 objectives, detailed milestone exclusions, concatenation T1–T10 gates, integration checkpoints A–D and acceptance groups G01–G07 remain controlling. AC-HARNESS-009-I remains the next implementation candidate, paused until separately authorized. Source-only, optional narration, optional reference and combined supported input paths remain distinct. Reference media is not a source asset unless separately imported. No new v1.0 gate or deadline is created here.

## Release families

| Family | Planning purpose |
|---|---|
| v0.1–v1.0 | Accepted foundation and first complete Windows workflow |
| v1.x | Product maturity, quality, professional workflow and broader supported inputs |
| v2.x | Advanced intelligence, synchronized recording, localization, restoration and varied deliverables |
| v3.x | Adaptive compute, optional connectivity, collaboration and platform expansion |
| v4.x+ | Exploratory evidence-driven evolution |
| Independent research | Separate candidate experiments; no release commitment |

The table below uses directional minor-release allocations, not deadlines or commitments. Each is contingent on demonstrated value, supported interfaces, independent verification, hardware/privacy/licensing review and owner approval of a bounded scope. Split, combine or resequence only with recorded rationale and evidence; no feature is adopted merely by inclusion. Earlier feasibility work can be separately authorized without changing release objectives.

## v1.x: product maturity

| Candidate milestone | Capability envelope | Dependencies | Evidence to define before implementation |
|---|---|---|---|
| v1.1 reliability/performance/UX | Recovery, undo/redo, cache reuse, responsive preview, cancellation/retry, diagnostics, accessibility, shortcuts, installer/update reliability | Accepted v1.0, persistence, job coordinator | Interrupted recovery, retained source hashes and accepted state, measured performance and accessibility; no weaker semantics |
| v1.2 intelligent media organization | Proxies, tags, semantic search, smart collections, duplicate/take candidates, shot-quality observations, relinking, portable archive | Catalogue/visual evidence, stable asset and occurrence identities, exact timing, persistence | Original/proxy interval equivalence; incorrect relink rejection, annotated retrieval, archive/restore fidelity |
| v1.3 controllable editing refinement | Instruction-based and transcript-based corrections, multiple drafts, best-take and continuity improvements, pause/filler interpretation, section pacing, selective regeneration, J/L cuts within supported semantics | Versioned EDL, source links, dependency tracking, recovery | Unaffected accepted work preserved, bounded candidates, observable unsupported instructions, independent quality rubric |
| v1.4 audio/captions/basic finishing | Ducking, loudness, fades, dialogue/music balance, EQ/compression, word captions, SRT/VTT, multiple tracks, formatting and basic color management | Audio sample/time mapping, caption alignment, multi-track rendering | Sync, caption alignment after edits, measured levels, correct supported color and orientation; no silent fallback |
| v1.5 professional interchange/delivery | OTIO and separately verified editor formats, captions/transcript/stems, batch output, profile compatibility reports | Canonical validated EDL, exact identities/timing, render profiles | Interchange fidelity against target application/build, unsupported properties reported, accepted state unchanged |
| v1.6 workflow expansion/preferences | Educational and product demonstrations, narrated videos, vlogs, scripted takes, short-form workflow, reusable templates/brand/reference controls, explicitly editable preferences | Reliable intelligence, project settings and representative data | Workflow-specific quality/coverage comparisons, preference inspection and removal, no implicit training |

Essential media correctness, normal audio/caption alignment, recovery and supported v1.0 functionality cannot be deferred merely because later improvements are listed. A reference profile must be independent of source media; style observations and controls must not imply exact reproduction. Interchange preserves supported semantics only; occurrence lineage can be lost. Keep canonical project state internally and report uncertain/lost fields. External reimport is a separate compatibility investigation.

## v2.x: advanced editing capabilities

| Candidate milestone | Capability envelope | Dependencies | Evidence to define before implementation |
|---|---|---|---|
| v2.0 multimodal intelligence | Joint speech, visuals and text; action/events, people/objects, camera movement, OCR, composition, continuity, semantic ranking | Validated evidence, replaceable adapters and candidate ranking | Annotated event/scene evaluation, narrative relevance, false claims and uncertainty, measured model cost |
| v2.1 advanced reference guidance | Multiple references, section-specific influence, pacing, shot composition, caption/music/transition patterns, reusable profiles | Reference evidence, user preference/constraint separation, validated candidates | Reference observations versus labelled evidence, incompatibility reporting, source isolation |
| v2.2 multicamera | Audio/timecode sync, external audio, drift, speaker/angle selection, manual overrides | Exact time/sample mappings, sync evidence, multi-track preview/rendering | Known-offset/drift fixtures, master-audio preservation, manual overrides across revisions |
| v2.3 localization | Language detection, code switching, dual script where justified, subtitles/translation, typography, separate narration/dubbing outputs, optional consent-aware lip sync | ASR/alignment, language datasets, localized timeline links | Per-language and mixed-language accuracy, timing, meaning, permissions and consent |
| v2.4 audio restoration | Noise reduction, isolation, music/speech separation, de-reverberation, dynamics, beat/music-duration adaptation and mixing | Audio time mapping, bounded DSP/model backends | Original/enhanced comparison, artifacts, loudness and timing, source preservation |
| v2.5 visual finishing | Stabilization, scaling, subject tracking/reframing, color matching/LUTs, keyframes, masks, background/object editing, motion graphics | Color/timing contracts, preview/render parity, controls, GPU evaluation | Representative quality and temporal consistency, visible provenance where relevant, fail unsupported transformations |
| v2.6 multiple deliverables | Duration/aspect/language/brand variants, long-to-short proposals, reusable production workflows | Accepted revision, explicit constraints, distinct output render plans | Verify required content and feasible constraints, correct variants, identify new editorial revision versus render-only transform |

Advanced audio/visual generative actions require explicit scope, rights, user controls and output verification. Examples for future content include documentaries, ads, travel/vlogs, education, product demos, screen recordings, events, sports, music and scripted production. Each requires separate supported input profiles and labelled comparisons; do not promise generalized understanding.

## v3.x: connected platform

| Candidate milestone | Capability envelope | Dependencies | Evidence to define before implementation |
|---|---|---|---|
| v3.0 adaptive compute | CPU/GPU scheduling, optional remote model inference/rendering, cost estimates, resume/retry | Capability and budget contracts, validated provider results, privacy/consent | Recorded hardware and actual cost, failure recovery with accepted state retained, no silent remote fallback |
| v3.1 portability/sync | Optional accounts, portable project packages, remote references, resumable transfer, backups and conflicts | Stable schema, identity, persistence, retention and security design | Interrupted sync and adversarial conflict cases; local recovery without service |
| v3.2 review/collaboration | Timecoded comments, approvals, roles, shared project revisions and conflict recovery | Reliable local revision/permission model, sync/security evidence | Correct authorization, competing edits, recoverable approved state |
| v3.3 connected capture | Secure phone-to-project transfer, shot requests, mobile review and capture metadata | Stable gap/occurrence identity, safe insertion and revision checks | Stale request rejection/clarification, interrupted transfer, source and other decisions preserved |
| v3.4 extensibility | Versioned APIs, plugins, storage/model connectors, bounded automation | Stable internal contracts, permissions and capability negotiation | No validation bypass, failures isolated, version compatibility |
| v3.5 studio/platform expansion | Shared libraries/queues, organization settings, later macOS/Linux feasibility, optional web/mobile companion | Demand, distribution/platform and infrastructure evidence | Supported hardware/OS/format matrix, privacy/isolation, cost and workload tests |

GPU acceleration may be evaluated before v3.0 when justified. Optional computation and collaboration can be evaluated independently; no silent remote processing or mandatory cloud for the core workflow. Windows remains the initial platform.

## v4.x+ exploration

Advanced creative planning/reasoning, personalized preferences, consented generative supporting media, complex narrative/production analysis, semantic revision verification and bounded supervised automation are exploration areas. Do not promise model availability, human-equivalent creativity, performance or novelty. Re-evaluate the technology and customer evidence when planning a concrete milestone.

## Dependency sequencing and promotion

- Exact asset/version, occurrence, segment, decision and revision identity; source/timeline/sample mapping and persistence precede proxy/relink, external interchange and trusted revision operations.
- Speech/scene evidence and narrative links precede semantic ranking, B-roll/narration repair and context checks. Reference profiles precede reference feasibility claims. Missing evidence must be visible.
- Validated EDL, operation capabilities and render plans precede preview/export and constrained variants; measure technical correctness separately from editing quality.
- Stable local project and recovery precede remote sync, conflict handling, collaboration and plugins. Add services only for a demonstrated need.
- Research candidates have separate hypotheses, baselines and stopping rules; promotion requires owner approval. Prototype success does not certify a production release.

For every milestone, use [release acceptance](release-acceptance.md): declare allowed input profiles, feature exclusions, immutable expected evidence, tolerances, resource budget, privacy/license and failure behavior; record revision, tool/model versions, actual observations and independent reviewer. No hard numeric threshold selected by this roadmap. Track unexecuted, blocked and failed evidence distinctly. A successful process or model output is not sufficient proof of an accepted result.
