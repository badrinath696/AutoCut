# Module responsibilities
Logical roles, not a requirement for 21 packages.
The table describes target boundaries. Currently implemented media-tool and
standalone trim responsibilities are documented in [Current Development Status](current-status.md).
The other roles remain planned unless that status explicitly identifies them.
| Responsibility | Owns | Boundary |
|---|---|---|
| Core/config | settings, IDs, errors, logging | no workflows |
| Project | lifecycle, references, persistence interface | no decoding |
| Ingestion/metadata | file checks, optional media-role validation, FFprobe metadata | never mutate originals |
| Audio/transcription | extraction/ASR adapters, transcript | no shot choices |
| Scene/frame | boundaries, bounded sampling | no unsupported narrative claims |
| Visual catalogue | descriptors, retrieval, duplicates | no deleting footage |
| Reference analysis | measured observations/confidence | no exact-match promises |
| Narrative | segments, intent, provenance | no render commands |
| Matching/intelligence | scoring, constraints, pacing, reasons | no bypass validation |
| EDL/timeline | versioned tracks/clips/transitions | no FFmpeg strings as domain data |
| Validator | assets/ranges/order/overlap/coverage/capabilities | no silent repair |
| Render/audio/subtitles | translate accepted EDL | no model text execution |
| QC | probe output vs expectations | no trusting exit code alone |
| Model manager | discovery, compatibility, provenance | no surprise download |
| UI/orchestration | user actions, progress, review loop | no duplicated domain logic |

Use typed contracts and versioned persisted schemas. Analysis records source IDs, time ranges, tool/model, confidence where available. Adapters expose capabilities/errors; tasks report progress/cancel. Avoid cycles/global mutable state.

Individual-file validation accepts an optional role: main footage, B-roll, reference video, voice-over or background music. With no role, audio-only and actual-video-only files are both accepted. Video roles require an actual video stream; audio roles require an audio stream. Attached pictures do not count as actual video, and missing optional streams do not cause rejection. Basic file checks cover missing, non-regular, empty and unreadable paths. Validation reuses the FFprobe inspection adapter; unknown optional metadata produces warnings. Confirmed FFprobe media rejection becomes a structured validation error, while inspection and tool infrastructure failures propagate as `MediaToolError`. Result paths are absolute. This validation uses metadata and basic file readability; it does not decode the entire file or perform a full corruption scan. Editing-operation requirements remain separate from individual-file validation.

## Supported operations and lower-level helpers

Use `trim_media()` for the complete standalone trim workflow. The execution adapter alone does not manage safe publication. The service returns `TrimWorkflowResult`. Before adding consumers, review the separate exported `TrimResult` and preserve compatibility for existing callers. Keep domain calculations independently testable. Review shared errors and publication helpers when a second consumer supplies concrete reuse evidence.
