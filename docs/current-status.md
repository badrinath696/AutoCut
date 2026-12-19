# Current development status

**Implementation snapshot** 15 December 2026

AutoCut is an AI-first video editor in development. The initial implementation targets interviews, podcasts and talking-head footage. The goal is an editable first draft from source footage and optional B-roll, voice-over, music and reference material, followed by user review and refinement. Source-led, voice-over-led and reference-guided workflows are intended directions, subject to milestone decisions. Reference analysis is independent of source analysis and reference input is optional.

## Implemented

### Media processing

- FFmpeg and FFprobe discovery and version checks, shell-free process execution, bounded output and structured errors.
- FFprobe JSON metadata inspection and typed stream metadata, including rational time bases and exact timing fields. Metadata rates and durations do not establish a complete decoded timeline.
- Per-file validation with optional media roles. Video roles require actual video, audio roles require audio, and attached pictures do not count as video. Basic file checks and metadata validation do not scan the entire file for corruption.
- Standalone trim preflight, stream selection, rational presentation-timeline mapping, explicit encoding configuration, FFmpeg execution and metadata-level output QC. `AUTO` uses re-encoding; stream-copy is currently rejected. Standalone trim writes a new file. Timeline edits remain non-destructive.
- Temporary output is checked and QC runs before atomic no-overwrite publication. Windows uses rename and POSIX uses a hard link. Path checks fail closed on unexpected identity errors. Rollback checks the captured file identity before unlinking and preserves primary errors with cleanup diagnostics.

### Shared infrastructure

- Immutable resource-budget and evidence-outcome contracts, exact rational evidence times, and thread-safe accounting are available in `app/media_tools/resources.py` and `evidence.py`. Limits are injected; there are no approved production concatenation defaults. A complete evidence envelope validates the payload graph and state. It does not collect or validate decoded media.
- The shared subprocess runner supports incremental stdout, independent bounded stderr draining, cancellation, timeouts and bounded cleanup. The incremental runner accounts for delivered bytes against an injected budget and finalizes the consumer after successful completion. Callbacks must return promptly. Reader or descendant-held handles can outlive the cleanup deadline; there is no OS-level process-tree containment.
- Deterministic synthetic fixtures, decoded video/audio checks and capability checks live under `tests/`. They verify test media and trim behavior. They are not production decoded-evidence adapters or production decoded QC.

### Development verification

The [development guide](development-environment.md) describes CPython 3.14.3, uv 0.13.15 and locked wheel-only synchronization into a separate environment. The [CI workflow guide](ci-verification.md) describes SHA-pinned actions, archive checksums, strict media and symlink gates, and non-blocking Ruff and mypy diagnostics. Generated root media and local recordings are ignored; synthetic fixtures do not require private recordings.

The local Windows result for the implementation committed as `d772ebae187a0458f315c23c44a9d71bdae19c2f` was 575 passed and 6 skipped. The six skips were Windows symlink privilege failures (WinError 1314). The [hosted CI run](https://github.com/badrinath696/AutoCut/actions/runs/49536974904) for that commit passed 581 tests on Windows and 580 on Ubuntu, with one expected Windows-only junction skip on Ubuntu. Both jobs used strict media and symlink gates. The run reported 59 Ruff findings and 16 mypy errors in six application files. These diagnostics are non-blocking. This documentation change has not been tested by that run.

## Approved design and remaining work

Standalone trim is implemented within the [media foundation](versions/v0.1-media-foundation.md). Its QC checks reported metadata; it cannot prove full decodability, exact decoded endpoints, VFR preservation or packet-level synchronization. Exact duration QC remains unavailable without an approved evidence-based policy.

Concatenation and general rendering are not implemented. The [concatenation design](versions/v0.1-concatenation-design.md) and [implementation plan](versions/v0.1-concatenation-implementation-plan.md) distinguish shared prerequisites from the remaining operation. Private SHA-256-verified staging, Windows write-denying handles, production decoded-evidence adapters, CFR and endpoint validation, concatenation planning/execution and decoded output QC remain unimplemented. Staging is intended to verify and protect staged bytes, without guaranteeing original-source immutability.

Production concatenation stays disabled until required finite resource limits have approved values and active enforcement, unresolved timing and compatibility policies are approved and implemented, and staging, evidence and publication gates are verified. No numeric tolerance, codec matrix or output-size enforcement policy has been selected here. General rendering has separate acceptance criteria.

## Product direction

- Windows desktop first, local-first hybrid processing and optional, consent-based cloud use.
- Python modular monolith with bounded, sequential heavy work for the initial 8 GB integrated-graphics target. No measured minimum hardware or speed claim is made.
- Preserve original media. Validate structured EDL decisions independently of FFmpeg and construct deterministic rendering commands from validated data.
- Analyze an optional reference separately into a Reference Editing Profile. Use its observations to guide decisions without treating reference content as source media.

Audio and speech analysis, scene and visual analysis, reference profiles, editing intelligence, EDL validation, automatic rough cuts, B-roll matching, captions, general rendering and the desktop UI remain planned. See the [roadmap](11-development-roadmap.md) and [audio and speech milestone](versions/v0.2-audio-and-speech.md).

## Remaining limitations

- Rollback identity checking and unlinking are separate operations. Concurrent replacement between them is outside the supported threat model; arbitrary adversarial filesystem changes are not prevented.
- Bounded subprocess cleanup does not guarantee termination of descendants that retain pipe handles. A blocked reader may finish later. Callback execution is synchronous.
- Windows symlink verification requires the relevant privilege. Strict mode fails when it is unavailable. Ubuntu FFmpeg packages and hosted runner images can change.
- Static-analysis findings remain. FFmpeg build and codec licensing require review before distribution. Packaging, release criteria, representative hardware measurements and product features remain outstanding.

## Reconstruction checkpoint • 19 December 2026

The [harness acceptance](../engineering/baseline.md) is complete at `b874898`. v0.1 remains in progress. [Task 3 staging](../engineering/tasks/AC-HARNESS-009.md) has an approved design only. Production concatenation stays disabled. General rendering remains separate. The [evolution register](evolution.md) records approved planning principles. No demonstration, research feature or release is certified by this update.
