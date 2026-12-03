# Edit Decision List (EDL)
EDL is the versioned validated contract between intelligence and renderer; it contains editorial decisions, not shell commands, FFmpeg strings, or prompts.

Narration references may point to interview/source speech or separately provided voice-over; voice-over is optional. The selected narration source and whether voice-over can be edited or is locked remain design questions.

Illustrative, not frozen:
```json
{"schema_version":"0.1","project_id":"p","sequence_id":"s","timebase":{"numerator":24,"denominator":1},"tracks":[{"track_id":"v1","kind":"video","clips":[{"asset_id":"a","timeline_start_frame":0,"timeline_end_frame":72,"source_start":{"numerator":120,"denominator":24},"source_end":{"numerator":192,"denominator":24},"transition_in":null,"narration_segment_id":"n1","reason":{"summary":"Shows location","evidence":[]}}]}]}
```
Prefer integer timeline frames and rational source coordinates. Preserve VFR stream timebase/PTS; frame number may not map uniformly to seconds. Floating seconds are display only. Minimum fields: IDs/schema/timebase, tracks, asset, timeline/source in/out, transition, optional narration reference, reason/evidence. Audio/subtitle schema needs design.

Reject missing assets or referenced speech/narration segments, negative/reversed/zero ranges, out-of-bounds source PTS, invalid order, illegal overlap/transition, track-stream mismatch, unsupported operations/media profile, and missing narration coverage when required by project constraints. Never silently clamp/reorder; repair proposals must be user-visible and revalidated.

Renderer accepts typed validated EDL + media descriptors/profile, constructs allowlisted argument arrays/filter graphs and controlled paths. No model text shell execution. QC compares output to EDL/profile.

Open before v0.6 EDL validation: sequence rate policy, VFR mapping, audio sample timebase, overlap/gap semantics, schema migration, narration coverage and whether voice-over is locked/editable.
