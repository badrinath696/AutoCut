# AutoCut

AutoCut is a video editing application that helps turn raw footage into a finished first cut.

The idea is simple: add your main footage, B-roll, voice-over and an optional reference video. AutoCut analyses the material and creates an initial edit that you can review and refine instead of arranging every clip manually.

## What AutoCut aims to do

- Select relevant shots from the available footage.
- Find suitable B-roll for different parts of the narration.
- Arrange clips based on the content and pacing of the video.
- Create automatic cuts and transitions.
- Generate subtitles from speech.
- Improve audio and manage background music.
- Use a reference video to understand its editing style.
- Let users adjust the timeline, clips, captions and audio after the first draft.

The goal is not to replace manual editing. It is to reduce the repetitive work involved in creating the first cut while keeping the final editing decisions in the user's hands.

## How it works

AutoCut is being developed in Python. It uses FFmpeg for media processing and is designed to combine traditional algorithms, speech and vision models, and editing rules to make editing decisions.

The editing decisions are kept separate from the actual video rendering. This allows an edit to be reviewed and changed before the final video is generated.

## Current development status

AutoCut is under active development.

**Implemented**
- FFmpeg and FFprobe discovery and version checks.
- Media process execution with error handling and resource limits.
- Media metadata extraction and parsing.
- Automated tests for the media tools integration.

**In progress**
- General-purpose media validation.
- Core media-processing operations.

**Planned**
- Audio and speech analysis.
- Scene detection and visual analysis.
- Automatic shot selection and B-roll matching.
- Editing timeline and decision generation.
- Automatic first-cut creation.
- Captions, audio tools and a desktop interface.

These features are planned capabilities, not claims that they are already available.

## Project structure

- `app/` — Application source code.
- `data/` — Input files, output files, cache and models.
- `docs/` — Project specifications and technical documentation.
- `tests/` — Automated tests.
- `AGENTS.md` — Development instructions for coding agents.

## Documentation

- [Project overview](docs/00-project-overview.md)
- [Product requirements](docs/01-product-requirements.md)
- [System architecture](docs/02-system-architecture.md)
- [Technology decisions](docs/03-technology-decisions.md)
- [Development roadmap](docs/11-development-roadmap.md)
- [Current development status](docs/current-status.md)

## Note

AutoCut is still being developed. Features, supported formats, system requirements and performance will be documented as they are implemented and tested.

The project license has not yet been selected.
