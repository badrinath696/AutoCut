# Current Development Status

**Last updated:** 8 December 2026

AutoCut is under active development. The initial documentation foundation, media-tool integration and individual media-validation layer are implemented. Product direction is defined around automatic interview editing with optional reference-guided editing.

## Implemented

### FFmpeg and FFprobe

- Executable discovery, identity and version verification.
- Safe subprocess execution with timeouts and output limits.
- Structured process errors and diagnostics.
- FFprobe JSON parsing and video, audio and other stream metadata.
- Rational timing, timestamps, stream details and Windows path handling.
- Automated unit and integration tests.

### Resource, evidence and subprocess contracts

- Immutable job resource-budget and usage contracts, thread-safe resource accounting, and structured evidence outcome contracts are implemented. Limits are injected; production resource values are not defined.
- Complete evidence payloads are checked for recursive immutability. Evidence contracts preserve exact rational timing but do not collect or parse media evidence.
- The shared subprocess runner supports incremental stdout consumption, independent stderr draining, bounded diagnostics, injected resource accounting, timeout and cancellation handling, child-process cleanup, and consumer finalization after EOF and successful process completion.

### Media validation

- Optional roles: `MAIN_FOOTAGE`, `BROLL`, `REFERENCE_VIDEO`, `VOICEOVER` and `BACKGROUND_MUSIC`.
- General validation accepts audio-only or actual-video-only files. Video roles require actual video; audio roles require audio. Attached pictures do not satisfy video requirements.
- Missing, non-regular, empty and unreadable files are checked before probing.
- Structured errors and warnings; confirmed media rejection becomes a validation error, while infrastructure failures propagate through `MediaToolError`.
- Unknown optional metadata produces warnings. Result paths are absolute.
- Validation uses metadata and basic readability; it does not decode the whole file or perform a full corruption scan. Editing-operation requirements remain separate.

### Standalone trim

- The standalone trim design is approved and documented in the [v0.1 media foundation specification](versions/v0.1-media-foundation.md).
- Stream selection and validation, rational timeline preflight, deterministic FFmpeg command construction, process execution, and the end-to-end trim workflow are implemented.
- Temporary output validation, safe QC-gated publication, and cleanup behavior are implemented.
- Real FFmpeg integration tests cover the trim workflow. Standalone trimming is implemented and approved; this does not mean all v0.1 media-foundation operations are complete.

### Standalone trim QC

- Independent trim output metadata QC is implemented and integrated into publication gating.
- QC checks the inspected output against the trim request before publication. Checks outside the implemented metadata scope remain unavailable and are not claims of full media integrity.

**Reported suite verification:** 409 passed, 4 skipped. This is the reported current result; it was not rerun for this documentation update and does not verify concatenation.

## Accepted product direction

- Interviews, podcasts and talking-head footage first.
- Automatic first draft, then user review and manual refinement.
- Reference video is optional input, but reference-guided editing is a core capability.
- Analyze reference separately and use a structured Reference Editing Profile.
- Local-first hybrid; cloud is optional and not mandatory.
- Windows desktop first.
- Focused AI editor with essential manual correction, not full professional-editor parity.

## Planned work

### Remaining v0.1 media operations

- Concatenation: the initial contract, bounded compact-record evidence architecture, and SHA-256-verified private staging design are approved and documented in the [concatenation design](versions/v0.1-concatenation-design.md); implementation has not started and remains subject to its blocker register.
- Basic rendering with explicit options and audio policy.
- General-render output QC against expected streams and output properties.

Concatenation and general rendering are not implemented. Standalone trim-specific QC is implemented; this does not complete QC requirements for other operations.

### v0.1 concatenation contract

The initial concatenation policies and approved evidence/staging architecture are recorded in the [concatenation design](versions/v0.1-concatenation-design.md). This is a design milestone only; complete decoded-evidence parsing and video/audio evidence adapters, source staging, Windows write-denying locks, and concatenation are not implemented. Duration/endpoint tolerance, CFR quantization bounds, numeric resource limits, final output/container compatibility, and remaining final-frame-duration evidence details remain gated. Production concatenation remains disabled until all required finite resource limits have approved values and active enforcement mechanisms, and unresolved media-policy decisions are approved and enforced. Negative mapped presentation starts are rejected in v0.1; negative packet preroll is accepted only when skip/discard evidence reliably establishes the non-negative decoded presentation start.

### Later milestones

A general timeline/EDL renderer is not implemented. It remains separate from standalone trim and concatenation.

- Audio extraction, ASR, timestamped transcripts and pause observations.
- Scene/frame analysis and visual catalogue.
- Interview content understanding, speaker observations where supported, highlight selection and explainable evidence.
- Reference analysis and Reference Editing Profile.
- Editing intelligence, EDL validation and automatic interview rough-cut generation.
- Reference-guided editing and B-roll matching/placement.
- Editable timeline, timeline preview, captions, basic audio/music and Windows desktop UI, followed by full timeline rendering and QC integration.

Items under Planned work are plans, not implementation claims. Preserve original media, keep editing decisions separate from rendering, and document status only with verification evidence.
