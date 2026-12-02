# Data flow
1. Create project and classify raw footage, B-roll, narration, optional reference.
2. Ingestion validates streams and assigns IDs; source remains unchanged.
3. Audio extraction/ASR creates timestamped transcript; pause analysis is separate.
4. Scene detection samples bounded representative frames; descriptors/duplicate candidates enter catalogue/cache.
5. Narrative stage groups transcript and records visual intent/evidence.
6. Matcher ranks candidates for relevance, quality, variety, continuity and duration; optional style profile adjusts bounded choices.
7. Intelligence emits versioned EDL with reasons/provenance.
8. Validator checks references, ranges, order, overlaps, narration coverage and renderer capability; failure stops before render.
9. Renderer maps validated operations to FFmpeg argument arrays/filter graphs and records tool/profile.
10. QC probes streams, duration, sync and coverage. User reviews/adjusts; revalidate/rerender.

Sources of truth: user media and accepted edits. Frames/descriptors/embeddings/probe results are derived; renders/reports are outputs. Cache keys include source identity/fingerprint, settings and tool/model version. Avoid full-video RAM loads. Record stage state, I/O, warnings and safe errors; failed stages must not validate downstream artifacts. Recovery policy remains open. Data stays local; future remote inference requires opt-in/disclosure/local mode.
