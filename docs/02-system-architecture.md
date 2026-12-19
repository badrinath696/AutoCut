# System Architecture

AutoCut is one Windows desktop application built as a Python modular monolith. A project and job coordinator will sequence bounded stages and report progress, cancellation and errors.

This describes the target architecture. Implemented and planned functionality is tracked in [Current Development Status](current-status.md).

The implemented boundary currently covers media discovery, metadata validation,
shared process/resource contracts and standalone trim. The coordinator, project
store, analysis, editing intelligence, EDL validator, general renderer and UI
shown below remain planned. Test-only decoded helpers do not provide production
analysis or QC.

## High-level flow

```text
UI → project/job coordinator → project store
  → ingest and media validation
  → source analysis ───────────────┐
      audio / ASR / speakers       │
      scenes / frames / vision     ├→ narrative and editing intelligence
  → reference analysis             │      → validated EDL
      Reference Editing Profile ───┘      → preview / renderer → QC → review
```

Source analysis and reference analysis are independent inputs to editing intelligence. Reference video is optional, but reference-guided editing is a core product capability.

## Boundaries

- Presentation: project setup, asset import, instructions, progress, preview, timeline review and corrections.
- Orchestration: stage sequencing, dependencies, cancellation, resources and job state.
- Project: lifecycle, asset identity, persistence and relinking.
- Ingestion: file checks, optional role validation, FFprobe metadata and source identity; never mutate originals.
- Source analysis: audio extraction, ASR, speaker observations, scene detection, frame sampling and visual catalogue.
- Reference analysis: independently produce a versioned Reference Editing Profile with observations, timestamps, methods and confidence where available.
- Narrative/content: transcript segmentation, topic and intent observations, and evidence.
- Editing intelligence: combine source evidence, user instructions, constraints and the optional reference profile; rank or select clips and produce explainable decisions.
- EDL/timeline: versioned tracks, clips, source ranges, timeline positions, transitions, captions and audio decisions; no FFmpeg strings as domain data.
- Validator: check references, ranges, ordering, overlap, coverage, timing and renderer capability.
- Renderer: translate an accepted EDL and export profile into FFmpeg argument arrays and filter graphs.
- QC: inspect actual output against expected streams, timestamps, duration and synchronization.

## Reference-guided flow

1. Import an optional reference as a distinct `REFERENCE_VIDEO` asset.
2. Validate and inspect it separately from main footage and B-roll.
3. Run bounded audio and visual analysis.
4. Produce a versioned Reference Editing Profile with evidence, timestamps and confidence where available.
5. Let the user review or adjust the profile's influence.
6. Pass the profile to editing intelligence with source evidence and user instructions.
7. Generate an EDL using only designated source assets.
8. Validate and render.

Do not promise exact creative reproduction. Do not insert reference frames or audio unless they are separately imported as source or supporting assets.

## Editing and rendering

Timeline edits are non-destructive project and EDL changes. Moving a trim boundary must not create a newly encoded source file or alter originals. Preview decodes the needed source ranges. Final export renders the validated timeline accurately. Stream-copy or smart-render optimization is allowed only if it preserves requested semantics; never silently weaken accuracy.

## Trust boundaries and data

Deterministic code handles parsing, timestamps, validation and rendering. Models provide evidence and candidates, not unchecked commands. Parse, validate and allowlist model output. Never execute model-generated shell text. Preserve reasons and provenance for editing decisions. Keep stages bounded and observable, and sequence heavy work as needed for the target hardware. SQLite is proposed for metadata, not media blobs. Cache keys include source identity, settings and tool, model or profile versions. Cloud is optional, disclosed and consent-based; local mode remains supported.

Source-copy versus reference policies, relinking, project portability, schema migrations, cancellation and crash recovery remain open decisions. No service fleet is planned; keep the application local-first unless demonstrated requirements justify a change.

## Evolution across application boundaries

Keep one Windows application. Introduce each responsibility when a concrete workflow needs it. The coordinator owns job lifetime and resource use. The project owns accepted edits. Adapters produce evidence and candidates. A validator checks candidate constraints before acceptance, then checks the selected revision against the output profile before rendering. Only controlled application operations can publish outputs.

A change of analysis model should affect its adapter and dependent evidence. An export-profile change should leave the accepted edit intact. See [evolution decisions](evolution.md) and [timeline semantics](06-edit-decision-list.md).
