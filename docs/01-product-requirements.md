# Product Requirements

## Outcome

Given interview or talking-head footage, optional supporting assets, optional editing instructions and an optional reference video, AutoCut should produce a coherent editable first cut. The application must work without a reference video and should not require users to provide every type of supporting asset.

## Accepted product decisions

- Initial target: interviews, podcasts and talking-head footage.
- Source-led, voice-over-led and reference-guided workflows are intended product directions, subject to milestone scope. The initial target does not define the full product boundary.
- Primary workflow: automatic first draft, then user review and refinement.
- Reference-guided editing is a core capability; reference video input is optional.
- Processing is local-first hybrid. Optional cloud processing may be considered later, but is never mandatory for core functionality.
- Platform: Windows desktop first.
- Eddie AI is the primary AI-workflow reference. CapCut, DaVinci Resolve and Premiere Pro are selective UX and technical references, not parity targets.
- Build a focused AI editor with essential manual correction tools, not a complete professional NLE.

## Inputs

- Main footage: source material to edit.
- Supporting assets (optional): B-roll, voice-over, music and images.
- Reference video (optional): style guidance, analyzed independently from source footage.
- Editing instructions: audience, goal, target duration, structure and constraints.

Reference scenes, dialogue, music and other content must not be inserted into output unless separately imported as source or supporting media.

## Core capabilities

These sections define product requirements; implementation status is tracked in [Current Development Status](current-status.md).

### Ingestion and project management

Import and classify multiple assets, validate streams, inspect metadata, assign stable IDs, preserve originals and detect missing media. Each file is validated individually; users do not need to provide every asset role or a fixed combination of roles.

### Source analysis

Extract audio; produce timestamped transcripts; identify speakers where supported; detect scenes; sample frames; build a visual catalogue; and identify important statements, repetitions and candidate pauses. Uncertain inferences retain confidence and evidence where available.

### Reference analysis

Analyze the reference separately. Measure supported characteristics such as pacing, cut frequency, shot duration, transitions, caption placement and appearance, framing, B-roll frequency and audio or music characteristics. Produce a versioned Reference Editing Profile with observations, timestamps, methods and confidence where available. Distinguish measured observations from inferred preferences. Do not promise exact creative reproduction.

### Editing intelligence

Segment content, select relevant moments, rank shots by relevance, quality, continuity, variety and duration, use an optional reference profile as guidance, match B-roll, reduce repetition without changing meaning, and retain reasons and provenance for decisions. Never silently remove uncertain speech that may change meaning.

### EDL and timeline

Generate a versioned renderer-independent multi-track EDL. Validate asset references, source ranges, ordering, overlaps, coverage and renderer capabilities. Timeline trimming is non-destructive: update project and EDL decisions without rewriting source media.

### Preview, rendering and output

Preview from source media and current EDL. Render accurate output from a validated timeline. FFmpeg command construction stays inside the renderer adapter. Independently inspect streams, timestamps, duration, synchronization and output requirements. A successful FFmpeg exit code alone is not proof of valid output.

### User refinement

Provide essential tools to trim, split, delete, reorder, replace B-roll, edit captions, adjust audio, and use basic transitions, crop, speed, text and common export profiles. Advanced professional grading, node compositing, complex audio mixing and multicamera are not initial requirements.

## Non-functional requirements

Reliability and recovery; bounded memory, sampled frames and disk cache; configurable sequential models; modular and testable contracts; local privacy and safe paths; Windows portability; meaningful long-task status; never overwrite source; and validate streams, duration, timestamps, synchronization and content.

There is no requirement for mandatory cloud, GPU, distributed services, model training or generative effects. Open architecture decisions are tracked in [ADR](12-architecture-decisions.md).

## Future only

Object removal, upscaling, translation or dubbing, advanced denoising and effects, motion graphics and multicamera require separate feasibility, hardware, license, privacy and UX review.

## Workflow acceptance examples

| Input | Expected behaviour within the declared profile |
|---|---|
| Footage alone | Generate a candidate using source evidence. Missing narration, music or reference must not prevent this path. |
| Footage and voice-over | Associate narration spans with visual selections. Flag gaps where required coverage cannot be established. |
| Footage and reference | Use supported reference observations to guide the cut. Only separately designated source assets may contribute output content. |
| Combined inputs | Respect accepted decisions and explicit project constraints. Surface incompatible requests and seek a decision before changing protected work. |

These are future acceptance examples. The policy for editing narration, the supported input combinations and the quality rubric still require milestone decisions.
