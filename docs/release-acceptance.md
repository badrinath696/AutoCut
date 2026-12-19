# Milestone and v1 acceptance

**Approved evaluation framework • evidence pending.** No release is certified here. For each milestone, record the objective, allowed inputs, excluded operations, expected outputs, dependencies, failure handling, fixture rights, tolerances, resource profile, privacy and license review. Freeze expected outcomes independently before implementation. Record observed results, revision, tool builds, exceptions and reviewer. Missing mandatory evidence leaves the gate open.

## Planning beyond the detailed v0.1 and v0.2 specifications

| Release | Evidence to define before implementation |
|---|---|
| v0.3 | Annotated scene boundaries, bounded frame sampling, catalogue links and duplicate-candidate errors. |
| v0.4 | Source-linked narrative segments, reasons for rankings and independent checks for lost meaning. |
| v0.5 | Reference pacing observations versus labelled cuts. Report unsupported properties and uncertainty. |
| v0.6 | Valid and invalid candidate decisions, conflict handling and deterministic EDL rejection before execution. |
| v0.7 | Compare source-only, narration-led and reference-guided fixtures with a declared quality rubric. |
| v0.8 | Verify B-roll provenance, caption alignment, music levels and supported transition boundaries. |
| v0.9 | Exercise correction, undo, save, reopen, interrupted recovery and preview versus export. |
| v1.0 | Verify complete Windows journeys and every applicable group below on declared supported profiles. |

These evidence targets leave numeric thresholds, supported combinations and tooling open. [v0.1](versions/v0.1-media-foundation.md) and [v0.2](versions/v0.2-audio-and-speech.md) retain their existing exclusions.

## Release evidence register

| Group | Original gate IDs | Required demonstration |
|---|---|---|
| G01 Media | V1-G01, V1-G02 | Import identified supported fixtures. Reject corrupted and unsupported inputs without false success. |
| G02 Draft | V1-G03, V1-G04, V1-G05 | Run without supporting inputs, then with narration and with a reference. Verify reference-only assets contribute no frames or audio. |
| G03 Project | V1-G06, V1-G07, V1-G08, V1-G09 | Compare source hashes, inspect decisions, correct one occurrence and recover the accepted state after reopening or interruption. |
| G04 Export | V1-G10, V1-G11 | Verify outputs independently. Inject cancellation, invalid output and resource exhaustion. Check publication and residual files. |
| G05 Hardware and privacy | V1-G12, V1-G13, V1-G14 | Measure the initial Windows profile, demonstrate offline core operation and inspect data paths and diagnostics. |
| G06 Release quality | V1-G15, V1-G16 | Document code, binary, codec and model distribution rights. Evaluate editing quality separately from technical correctness. |
| G07 Distribution | V1-G17 | Install a packaged build on a clean supported machine, reopen a fixture and exercise recovery. |

## Architecture experiments

All are proposed tests requiring separate execution approval. Keep the original inputs and expected evidence independent of the implementation.

| Group | Cases | Evidence that would falsify the intended behaviour |
|---|---|---|
| X01 Identity | A01 repeated asset, A02 relink, A06 reopen | Two occurrences collapse, the wrong asset silently binds or timing changes after reload. |
| X02 Model isolation | A03 swap adapter, A11 missing model | Rendering needs provider-specific changes, a model downloads silently or a failed load corrupts state. |
| X03 Regeneration | A04 transcript correction, A05 revise draft | Unrelated accepted selections disappear or superseded analysis replaces current work. |
| X04 Constraints | A07 reference isolation, A08 protected edits | Reference-only media enters output or regeneration alters a protected occurrence. |
| X05 Execution | A09 cancellation, A12 hardware profiles | Invalid work is published, residuals are hidden or a lower-resource profile silently changes semantics. |
| X06 Presentation | A10 preview and export | The same revision yields a different cut order or unsupported alignment discrepancy. |

For each run record the case, expected result, observed result, evidence path and disposition. Report blocked, failed and unexecuted cases separately. A decision to waive a release requirement needs explicit owner review.
