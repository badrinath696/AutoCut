# Data flow

## Individual media validation (implemented)

1. Receive a `MediaValidationRequest` containing a path and an optional role.
2. Normalize the input path to an absolute path.
3. Check that the file exists, is a regular file, is non-empty and can be opened for reading.
4. Inspect the file through the existing FFprobe inspection adapter.
5. Classify actual video and audio streams. Attached pictures are not actual video streams.
6. Apply the optional role requirements. Without a role, either an audio stream or an actual video stream is sufficient. Video roles require actual video; audio roles require audio. Missing optional streams are accepted.
7. Add warnings for unknown optional metadata on streams that are present. These warnings do not make the result invalid.
8. Return a `MediaValidationResult` with an absolute path, metadata when inspection succeeded, and structured errors and warnings.

Confirmed media rejection is returned as a validation error. FFprobe availability, timeout, invalid output and other infrastructure failures propagate through `MediaToolError`. This is per-file, metadata-based validation; it does not fully decode or scan media for corruption. Editing-operation requirements are checked separately by the later EDL/operation validation stage.

## Standalone trim (implemented)

1. Validate the request, source and destination paths, and selected streams.
2. Resolve the presentation timeline and construct an explicit re-encoding command.
3. Render to a private temporary path on the destination filesystem.
4. Inspect output metadata and publish without overwrite only when mandatory checks pass.
5. Clean temporary paths and preserve primary errors with cleanup diagnostics.

See [Trim workflow](trim-workflow.md) for the check-to-unlink limitation and
[Trim QC](trim-quality-control.md) for unavailable decoded checks.

## Broader planned project flow

1. Create a project and classify source footage and optional supporting assets. Keep an optional reference as a separate asset.
2. Ingestion validates streams and assigns IDs; source remains unchanged.
3. Audio extraction/ASR creates timestamped transcript segments from interview/source speech or separately provided voice-over; voice-over is optional. Pause analysis is separate.
4. Scene detection samples bounded representative frames from source footage; descriptors and duplicate candidates enter the catalogue/cache.
5. Analyze an optional reference independently and create a Reference Editing Profile with observations and confidence where available.
6. The narrative stage groups speech/transcript segments and records visual intent/evidence.
7. Editing intelligence combines source evidence and user instructions with the optional reference profile, then ranks candidates for relevance, quality, variety, continuity and duration.
8. Intelligence emits a versioned EDL with reasons and provenance using designated source assets.
9. The validator checks references, ranges, order, overlaps, narration coverage and renderer capability; failure stops before rendering.
10. The renderer maps validated operations to FFmpeg argument arrays/filter graphs and records tool/profile.
11. QC probes streams, duration, sync and coverage. The user reviews/adjusts; the project can then be revalidated and rendered again.

Reference scenes, audio and dialogue are not output content unless separately imported as source or supporting media.

Sources of truth: user media and accepted edits. Frames/descriptors/embeddings/probe results are derived; renders/reports are outputs. Cache keys include source identity/fingerprint, settings and tool/model version. Avoid full-video RAM loads. Record stage state, I/O, warnings and safe errors; failed stages must not validate downstream artifacts. Recovery policy remains open. Data stays local; future remote inference requires opt-in/disclosure/local mode.

## Regeneration after edits

Keep the accepted revision while computing a candidate. Identify analysis inputs by asset version, time span, settings and producer version. Record which evidence a candidate used. Invalidate affected results after changes and reject stale results arriving for a superseded revision.

A transcript correction can affect narrative ranking while leaving an unchanged visual catalogue usable. A replacement reference can invalidate pacing suggestions while leaving source speech intact. Mark unresolved dependencies for review. Revalidate before acceptance and keep previous accepted work recoverable.
