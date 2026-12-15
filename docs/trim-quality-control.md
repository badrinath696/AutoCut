# Trim output quality control

`inspect_trim_output()` in `app.media_tools.trim.quality_control` checks a completed trim output with the existing `inspect_media()` FFprobe adapter, then evaluates its parsed metadata against the validated `TrimExecutionPlan` and `TrimEncodingConfig`. It accepts either an already discovered FFprobe `ToolInfo` or an explicit FFprobe path. `evaluate_trim_output()` exposes the deterministic metadata-only evaluator for tests and callers that already have `MediaMetadata`.

## Report semantics

`TrimQualityReport.checks` is an immutable mapping of evaluated mandatory check names to booleans. `passed_checks` and `failed_checks` expose their names, and `passed` must equal whether all evaluated checks passed. `unavailable_checks` is an immutable mapping of checks that could not be evaluated to an explanation; unavailable checks are neither passes nor failures. `warnings` is an immutable tuple of limitations and does not independently affect `passed`. Reports with no evaluated checks are invalid. The Python field types intentionally change from `dict`/`list` to immutable mapping/tuple representations; serialization still emits ordinary mappings and a JSON-compatible warning sequence.

## Evaluated properties

QC rejects missing, empty and non-regular output paths before probing. A successful FFprobe inspection must provide valid format metadata and at least one stream. QC checks output container-format compatibility where the available format name supports that comparison, exactly one non-attached video stream, expected audio count, absence of extra video/audio/other stream types, video codec and dimensions, and selected audio codec, sample rate, channel count and channel layout where both layouts are available.

FFmpeg encoder names and FFprobe codec names can differ. A small explicit alias table covers common encoders such as `libx264` → `h264`, `libx265` → `hevc`, and `libvpx-vp9` → `vp9`; equal unregistered names are compared directly, while different unregistered names are reported unavailable rather than assumed to match or mismatch. FFprobe format metadata identifies an output format or family; it does not identify the historical FFmpeg muxer that produced the file. A distinguishable output format can support a compatibility check, but it is not proof of muxer provenance. Shared family names such as `matroska,webm` and `mov,mp4,m4a,3gp,3g2,mj2` remain unavailable for a specific compatibility check because they do not distinguish the candidate formats. A distinguishable incompatible name fails the check; unrecognized mappings are unavailable.

Exact `Fraction` values from `RationalValue` are used for timing summaries. When reported, start values are accepted without requiring zero (negative timestamps can be valid), and container/video/audio duration summaries are checked for positive duration. The exact requested elapsed duration comparison is unavailable: summary metadata does not reveal the encoded final frame/sample boundary, while frame cadence, codec delay or padding, and muxer timestamp quantization affect reported endpoints. No fixed tolerance is invented.

## Limits and future extensions

The current metadata does not contain packet/frame timestamp sequences. QC therefore marks VFR preservation, timestamp monotonicity and discontinuity detection, full frame decodability, and packet-level A/V synchronization unavailable. Average and nominal frame rates do not prove VFR behavior. Metadata inspection confirms reported properties; it is not a media decode or corruption scan.

The bounded decoded-media helpers in `tests/decoded_media.py` verify synthetic
test outputs. They do not change the production QC contract or supply
concatenation evidence.

A later extension could add bounded packet/frame inspection behind the existing media-tool adapters, then define evidence-based endpoint and synchronization criteria. Such work should add independent tests and must not change the current report to claim properties the available evidence cannot establish. `inspect_trim_output()` remains available as a standalone API and is also called by `trim_media()` before publication.
