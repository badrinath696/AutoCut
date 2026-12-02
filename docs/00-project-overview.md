# AutoCut AI — project overview
AutoCut AI is a planned Windows application taking raw footage, separately supplied B-roll, recorded voice-over, and optional reference video. It analyses material, proposes an edit, and renders a reviewable, editable first draft. The central challenge is translating uncertain narrative/visual analysis into explainable, safe, validated decisions; the MVP is not a full commercial editor.

The user remains in control. Preserve originals; separate project data, intermediates, and renders. Established direction: Windows, local-first, Python modular monolith, FFmpeg/FFprobe, existing open-source models, no MVP training or required GPU, optional cloud later, ₹0 initial budget. Hardware ranges from 8 GB integrated graphics to future 16/32 GB GPU systems.

`Assets → ingest/probe → audio/visual analysis → narrative + ranking → validated EDL → deterministic renderer → QC → review/export`

Models may be probabilistic; validation and execution should be deterministic. Success is defined by release criteria; no speed or quality guarantee exists before measurement. Application behavior is not implemented/claimed; see [status](current-status.md).
