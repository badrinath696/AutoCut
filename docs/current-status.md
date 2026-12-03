# Current Development Status

**Last updated:** 2 December 2026

AutoCut is under active development. The project has completed its initial documentation foundation and implemented the initial media-tool and individual media-validation layers.

## Implemented

### FFmpeg and FFprobe Integration

- FFmpeg and FFprobe executable discovery.
- Executable identity and version verification.
- Safe subprocess execution with timeout and output limits.
- Structured process errors and diagnostics.
- FFprobe JSON parsing and validation.
- Video, audio and other stream metadata extraction.
- Preservation of rational timing information, timestamps and stream details.
- Windows-compatible handling of media paths.
- Automated unit and integration tests.

### Media Validation

- Optional per-file roles: `MAIN_FOOTAGE`, `BROLL`, `REFERENCE_VIDEO`, `VOICEOVER` and `BACKGROUND_MUSIC`.
- General validation accepts audio-only or actual-video-only files. Video roles require an actual video stream; audio roles require an audio stream. Attached pictures do not satisfy a video requirement, and missing optional streams are accepted.
- Checks missing, non-regular, empty and unreadable files before probing.
- Reuses the FFprobe inspection adapter and returns structured validation errors and warnings. Confirmed media rejection becomes a validation error; infrastructure failures propagate through `MediaToolError`.
- Unknown optional metadata produces warnings rather than automatic rejection. Result paths are absolute.
- Validation is based on metadata and file readability; it does not decode the whole file or perform a full corruption scan. Editing-operation requirements remain separate.

**Verification:** `.venv\Scripts\python.exe -m pytest -ra` — 131 passed, 0 failed, 0 skipped on the development Windows environment.

## Current Scope

The media-tool foundation and individual-file validation are implemented. The broader ingestion workflow and editing operations remain future work.

## Planned Work

- Media-processing operations such as trimming and rendering.
- Audio extraction and speech analysis.
- Scene detection and visual analysis.
- Footage selection and B-roll matching.
- Editing decisions and timeline generation.
- Automatic first-cut creation.
- Captions, audio tools and desktop interface.

These are planned capabilities and are not currently claimed as implemented.

## Development Principles

- Preserve original media files.
- Validate media before processing.
- Keep editing decisions separate from rendering.
- Test important functionality before considering it complete.
- Document implementation status based on actual verification.

## Notes

Supported formats, performance, hardware requirements and release readiness will be documented as they are tested.

See the [development roadmap](11-development-roadmap.md) for planned milestones.
