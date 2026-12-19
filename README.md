# AutoCut

AutoCut is an AI-first video editor focused initially on interviews, podcasts and talking-head footage. It aims to turn existing raw footage into an editable first draft that users can review and refine.

Users provide main footage and may add optional supporting assets such as B-roll, voice-over, music and images. A reference video is also optional. AutoCut analyzes source footage and reference material separately; reference content is not used as source footage unless it is separately imported.

## Product direction

- Automatic first-draft generation is the primary workflow, followed by user review and refinement.
- Interviews, podcasts and talking-head footage are the initial target.
- Reference-guided editing is a core capability, but a reference video is optional.
- Processing is local-first hybrid. Cloud processing may be added as an optional, disclosed and consent-based service, but is not required for core functionality.
- Windows desktop is the first platform.
- Eddie AI is the primary AI-editing workflow reference. CapCut, DaVinci Resolve and Premiere Pro are selective UX and technical references, not feature-parity targets.
- AutoCut is a focused AI editor, not a complete professional NLE clone.

## Planned workflow

1. Import interview footage and optional supporting assets.
2. Optionally import a reference video and optionally provide editing instructions.
3. Validate and inspect assets without modifying originals.
4. Analyze source speech, scenes, speakers and visual content.
5. Analyze the reference separately and create a versioned Reference Editing Profile.
6. Combine source evidence, instructions and the optional reference profile to guide explainable editing decisions.
7. Generate and validate a versioned, editable EDL/timeline.
8. Preview, refine, render and independently inspect the output.

This is the planned product workflow. See [Current Development Status](docs/current-status.md) for implemented functionality.

## Implementation approach

AutoCut is being developed in Python as a modular monolith and uses FFmpeg for media processing. Editing decisions are kept separate from rendering so proposed edits can be reviewed and changed before export. Original media files must remain untouched.

## Current status

Implemented: FFmpeg/FFprobe discovery and version checks, bounded media process execution, metadata extraction, optional per-file media-role validation, and standalone trim with metadata QC and no-overwrite publication. Shared resource and evidence contracts support future operations.

Planned: concatenation, general rendering, audio extraction/transcription, scene and visual analysis, interview content understanding, reference analysis/profile, editing decisions/EDL, automatic rough cuts, B-roll matching, captions, audio tools and desktop UI. See the status document for current limits and verification.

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
- [Module responsibilities](docs/04-module-responsibilities.md)
- [Data flow](docs/05-data-flow.md)
- [Development roadmap](docs/11-development-roadmap.md)
- [Architecture decisions](docs/12-architecture-decisions.md)
- [Current development status](docs/current-status.md)
- [Engineering workflow and records](engineering/README.md)

## Note

AutoCut is still being developed. Supported formats, system requirements and performance will be documented as they are implemented and tested. The project license has not yet been selected.

## Engineering status and direction

The current application supports media inspection and standalone trimming. Follow [current status](docs/current-status.md) for working features, the [roadmap](docs/11-development-roadmap.md) for planned releases and the [evolution decisions](docs/evolution.md) for design constraints. A generated, editable interview draft remains a product goal.
