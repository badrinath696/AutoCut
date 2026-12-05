# Current Development Status

**Last updated:** 4 December 2026

AutoCut is under active development. The initial documentation foundation, media-tool integration and individual media-validation layer are implemented. Product direction is defined around automatic interview editing with optional reference-guided editing.

## Implemented

### FFmpeg and FFprobe

- Executable discovery, identity and version verification.
- Safe subprocess execution with timeouts and output limits.
- Structured process errors and diagnostics.
- FFprobe JSON parsing and video, audio and other stream metadata.
- Rational timing, timestamps, stream details and Windows path handling.
- Automated unit and integration tests.

### Media validation

- Optional roles: `MAIN_FOOTAGE`, `BROLL`, `REFERENCE_VIDEO`, `VOICEOVER` and `BACKGROUND_MUSIC`.
- General validation accepts audio-only or actual-video-only files. Video roles require actual video; audio roles require audio. Attached pictures do not satisfy video requirements.
- Missing, non-regular, empty and unreadable files are checked before probing.
- Structured errors and warnings; confirmed media rejection becomes a validation error, while infrastructure failures propagate through `MediaToolError`.
- Unknown optional metadata produces warnings. Result paths are absolute.
- Validation uses metadata and basic readability; it does not decode the whole file or perform a full corruption scan. Editing-operation requirements remain separate.

**Recorded verification:** `.venv\Scripts\python.exe -m pytest -ra` — 131 passed, 0 failed, 0 skipped in the Windows development environment. This is the recorded implementation result, not a test run performed by this documentation update.

## Accepted product direction

- Interviews, podcasts and talking-head footage first.
- Automatic first draft, then user review and manual refinement.
- Reference video is optional input, but reference-guided editing is a core capability.
- Analyze reference separately and use a structured Reference Editing Profile.
- Local-first hybrid; cloud is optional and not mandatory.
- Windows desktop first.
- Focused AI editor with essential manual correction, not full professional-editor parity.

## Planned work

### v0.1 trim design

The standalone trim design is approved and documented in the [v0.1 media foundation specification](versions/v0.1-media-foundation.md). Implementation has not started. Timeline trimming remains a non-destructive EDL/project change under ADR-011; this approved design covers rendering a separate trimmed output.

### Remaining v0.1 media operations

- Trimming with the specified range validation and accurate re-encode versus keyframe stream-copy behavior.
- Concatenation of ordered compatible clips; incompatible clips must be rejected or normalized only through an explicit profile.
- Basic rendering with explicit options and audio policy.
- Independent output quality control (QC) against expected streams and output properties.

These v0.1 operations are not implemented yet.

### Later milestones

- Audio extraction, ASR, timestamped transcripts and pause observations.
- Scene/frame analysis and visual catalogue.
- Interview content understanding, speaker observations where supported, highlight selection and explainable evidence.
- Reference analysis and Reference Editing Profile.
- Editing intelligence, EDL validation and automatic interview rough-cut generation.
- Reference-guided editing and B-roll matching/placement.
- Editable timeline, timeline preview, captions, basic audio/music and Windows desktop UI, followed by full timeline rendering and QC integration.

Items under Planned work are plans, not implementation claims. Preserve original media, keep editing decisions separate from rendering, and document status only with verification evidence.
