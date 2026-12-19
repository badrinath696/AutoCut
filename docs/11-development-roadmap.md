# Development Roadmap

Directional roadmap for automatic interview editing, core reference-guided editing with optional reference video input, local-first hybrid processing and Windows desktop. It is not a guaranteed schedule. Detailed acceptance documents are maintained for [v0.1](versions/v0.1-media-foundation.md) and [v0.2](versions/v0.2-audio-and-speech.md); milestones should be reassessed as evidence becomes available. Standalone trim is implemented. Concatenation and general rendering remain separate v0.1 work; see the [concatenation plan](versions/v0.1-concatenation-implementation-plan.md) for gates.

| Release | Objective |
|---|---|
| v0.1 | Media foundation: tool discovery, metadata, individual media validation, supported media operations and QC |
| v0.2 | Audio extraction, local ASR, timestamped transcript and pause observations |
| v0.3 | Scene/frame analysis, visual catalogue and B-roll index |
| v0.4 | Interview content understanding, narrative segments, highlight selection and explainable evidence |
| v0.5 | Reference video analysis and a versioned Reference Editing Profile for pacing, cut patterns, captions, transitions, framing and supported audio observations |
| v0.6 | Editing intelligence, source/reference/instruction fusion, candidate ranking, decisions and EDL validation |
| v0.7 | Automatic interview rough-cut generation and reference-guided editing |
| v0.8 | B-roll matching and placement, captions, basic audio/music and supported transitions |
| v0.9 | Editable timeline, preview, essential manual corrections, rerender and recovery |
| v1.0 | Windows desktop workflow from import through automatic draft, reference guidance when provided, refinement and verified export |
| v1.x | Improve edit quality, profile controls, reliability, performance, accessibility and UX |
| v2.x | Evaluate translation/dubbing, advanced audio cleanup, stabilization, upscaling, object removal, advanced effects and multicamera |
| v3.x | Evaluate optional cloud inference, sync/accounts or collaboration only if validated user needs justify them; local mode remains supported |

## Milestone principles

- Reference video input is optional, reference-guided editing is a core capability, and the application must work without a reference video.
- Analyze source footage and reference independently; combine structured results only in editing intelligence.
- Profiles describe observed characteristics and confidence; do not promise exact reproduction.
- Prioritize automatic first drafts over broad manual-editor parity.
- Build only the manual tools needed to correct generated interview edits.
- Preserve originals; timeline edits are non-destructive.
- Keep EDL independent of FFmpeg and validate before rendering.
- Local processing remains the default; cloud is optional and requires disclosure and consent.
- Every release needs bounded requirements, measurable acceptance, tests and risk, license and resource review.
- Planned milestones are not implementation claims. See [Current Development Status](current-status.md).

## Integration checkpoints

These checkpoints guide separately authorized investigations. They do not expand release scopes or bypass [concatenation gates](versions/v0.1-concatenation-implementation-plan.md).

| Point | Earliest dependency | Demonstration and stopping condition |
|---|---|---|
| A | Existing standalone trim | Inspect a permitted input, trim one interval and compare source hashes and the scoped QC report. No AI claim. |
| B | Accepted compatible concatenation path | Render ordered whole fixtures A, B, C. Remove B from a structured candidate and regenerate A, C. Verify decoded order, unchanged sources and recoverable original decisions. Stop on missing evidence. |
| C | v0.2 observations and approved interval rendering | Map timestamped suggestions to sources. Review proposed changes and confirm no speech disappears without approval. Keep this outside v0.2. |
| D | Sufficient narrative evidence, limited ranking, validated decisions and rendering | Generate a small source-only interview draft, inspect reasons, correct one interval and verify unaffected decisions. Evaluate meaning against a predeclared rubric. This requires some later capabilities and cannot certify v0.7. |

T3 staging depends on T1. T4 parsing depends on T1 and T2. T5 needs T4 and timing decisions. T6 brings T3–T5 together with the approved resource and output policies. T7 execution, T8 QC and T9 real-tool acceptance retain all plan gates. T10 general rendering has a separate approval boundary. An early representation may precede the v0.9 UI. Source-only selection can be investigated without waiting for the reference profile.

Use [release acceptance](release-acceptance.md) before interpreting any checkpoint as product evidence. Optional compute and collaboration may be evaluated independently after v1 without committing either to a release.

## Approved long-term planning extension (AC-R7)

The owner approved AC-R7-D01–D21 on 19 December 2026. Consult the [consolidated decisions](evolution.md#ac-r7-consolidated-planning-decisions) and [post-v1 roadmap](post-v1-roadmap.md) for directional minor-version capability groups, dependencies and future evaluation requirements. The v0.1–v1.0 objectives and all earlier gates/checkpoints above are unchanged. Interviews are the initial use case, not the full product boundary. v1.x focuses on maturity and professional workflow support, v2.x on advanced editing intelligence and media workflows, v3.x on optional connected computing and collaboration, and v4.x+ on evidence-driven exploration. Release allocations are provisional, not schedules or implementation authorizations. See [technology evolution](technology-evolution.md) and [product strategy](product-strategy.md); [research candidates](../engineering/research.md) remain separate and require owner approval before promotion. The 8 GB initial target does not rule out stronger future hardware. Private staging (AC-HARNESS-009-I, design approved, implementation paused) remains the next implementation candidate.
