# Module responsibilities
Logical roles, not a requirement for 21 packages.
| Responsibility | Owns | Boundary |
|---|---|---|
| Core/config | settings, IDs, errors, logging | no workflows |
| Project | lifecycle, references, persistence interface | no decoding |
| Ingestion/metadata | validation, FFprobe, streams | never mutate originals |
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
