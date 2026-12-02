# Product requirements
## Outcome
Given raw footage, optional B-roll/reference, and narration, produce a coherent first cut without shot-by-shot manual selection; user can review and adjust.
## Capabilities
**Ingestion:** import multiple videos/audio/voice-over, separately classified B-roll, optional reference; validate streams, extract metadata, stable asset IDs, preserve originals and manage missing media.
**Audio/speech:** extract audio; timestamped transcript; silence/pause observations; narration duration; flag potentially unnecessary speech for review, never silently remove; future denoise/music/mixing.
**Video:** scene detection, representative-frame sampling, visual analysis, searchable catalogue, duplicate/unwanted candidates flagged for review.
**Editing intelligence:** segment narration, infer visual intent, match/rank shots with evidence, choose duration/pacing, reduce repetition, maintain continuity using rules/scoring/models.
**Reference style:** measure observable pace, cuts, transitions, captions/typography, colour, composition/audio; structured profile with confidence. No exact creative-reproduction promise.
**Timeline/render:** multi-track EDL, trims, arrangement, supported transitions/subtitles/audio mix, preview/final render, independent QC, review/adjust/rerender.
**Future only:** object/background removal, upscaling, dubbing/translation, advanced effects/motion graphics; require feasibility, hardware, license and UX review.
## Non-functional
Reliability/recovery; bounded memory, sampled frames and disk cache; configurable sequential models; modular/testable contracts; local privacy and safe paths; Windows portability; meaningful long-task status; never overwrite source; validate streams/duration/timestamps/sync/content.
No mandatory cloud, GPU, services, model training, or generative effects. Open decisions are in [ADR](12-architecture-decisions.md).
