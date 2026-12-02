# Current Development Status

**Last updated:** 2 December 2026

AutoCut is under active development. The project has completed its initial documentation foundation and started implementation of the media-processing layer.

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

**Verification:** 76 tests passed on the development Windows environment. The implementation was independently reviewed.

## Current Scope

The first implementation milestone establishes the foundation for working with media files.

The next development task is general-purpose media validation with optional intended media roles, such as main footage, B-roll, voice-over, background music and reference video.

## Planned Work

- General-purpose media validation.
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
