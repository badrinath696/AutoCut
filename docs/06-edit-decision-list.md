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

## Identity and time across revisions

Project state owns asset references, settings and history. The editable decision list orders occurrences. A separate render plan binds one validated revision to a particular output profile. Preview and export must agree on decisions for that revision.

Distinguish the project, asset and asset version, sequence, track, occurrence, analysis segment, decision and revision. Two uses of identical frames need distinct occurrence identities. Preserve relevant parentage when a split creates children. A file path alone cannot prove identity on relink. The example above remains partial. Field names, migration format and ID generation are open.

The negative-range validation above applies to coordinates whose domain excludes negative values. Native source presentation timestamps can be negative under ADR-014 when mapping is reliable. Preserve the source origin, rational timebase and stream offsets. Specify conversions to timeline positions, samples and output timestamps before freezing the schema. Test a nonzero origin, variable frame rate and two adjoining intervals for dropped or repeated content. Do not infer an unapproved sequence rate or rounding policy.
