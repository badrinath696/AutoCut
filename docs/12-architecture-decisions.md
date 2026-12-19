# Architecture decision record
## Accepted
**ADR-001:** Windows, local-first; optional cloud later, never mandatory. Privacy/scope drive this; hardware-aware models required.

**ADR-002:** Python modular monolith; incremental integration without service overhead. Enforce boundaries; no microservices without need.

**ADR-003:** FFmpeg/FFprobe direction; broad media support; exact build/codecs require license review.

**ADR-004:** Hybrid intelligence: deterministic algorithms + ML/CV + rules/scoring + optional LLM. Predictable validation/execution and contextual suggestions.

**ADR-005:** Versioned validated EDL separates decisions and renderer; timebase/VFR/transition semantics still open.

**ADR-006:** Resource-aware local inference; no GPU assumption, serialize heavy work on initial 8 GB machine, no unmeasured speed promises.

**ADR-007:** Reuse open source, no MVP model training; audit code, binary, codec, model licenses.

**ADR-008 — Initial target and workflow:** AutoCut initially targets interviews, podcasts and talking-head footage. Automatic first-draft generation is primary; users review and refine. Manual editing initially covers essential correction tools.

**ADR-009 — Reference-guided editing:** Reference video is optional input but reference-guided editing is a core capability. Analyze it independently and produce a versioned Reference Editing Profile with observable characteristics, timestamps, methods and confidence where available. Combine it with source evidence and user instructions only in editing intelligence. Reference content is not inserted into output unless separately imported. Do not promise exact creative reproduction.

**ADR-010 — Local-first hybrid (extends ADR-001):** This decision refines ADR-001's local-first direction. Local operation remains supported and is the default. Optional cloud inference may be added behind adapters with disclosure and user consent. Cloud is never mandatory for core workflow.

**ADR-011 — Non-destructive timeline:** Changing clip boundaries or arrangement updates project/EDL state and must not modify or re-encode original source media. Preview uses source media and current edit decisions. Accurate rendering is default; stream-copy/smart-render only when it preserves requested semantics.

**ADR-012 — Product references and scope:** Eddie AI is the primary AI-editing workflow reference. CapCut, DaVinci Resolve and Premiere Pro are selective UX/technical references, not feature-parity targets. Do not add features solely to match other editors.

**ADR-013 — Standalone trim strategy:** Preserve ADR-011: timeline trimming changes project/EDL state non-destructively and does not re-encode source media. A standalone v0.1 trim is a separate operation that writes a new output and preserves its source. The default output profile preserves source presentation properties (video dimensions, display aspect ratio and frame-rate characteristics, plus audio sample rate and channel layout where supported); unsupported required preservation must be reported rather than silently normalized. This does not require stream-copy: `AUTO` initially uses accurate re-encoding, and `STREAM_COPY` is explicit and permitted only when packet/keyframe boundaries can preserve the requested interval and stream semantics; reject otherwise rather than silently shifting boundaries or changing modes. Automatic video selection excludes attached pictures, prefers `disposition.default`, then uses the first eligible stream in FFprobe order; explicit stream indices override automatic selection and invalid selections fail. `include_audio` defaults to true and selects default audio first, then the first eligible audio stream in FFprobe order. A source without audio is valid and produces video-only output; `include_audio=false` omits audio, and an explicit audio index combined with it is invalid. Reject existing output destinations, and publish without clobbering a destination created concurrently. Reject trim requests when a reliable source presentation interval cannot be established. Codec, container, bitrate/file-size and audio-encoding choices, numeric QC duration tolerance and fixture evidence for establishing QC thresholds remain open; `AUTO` re-encoding does not promise bit-identical media or packets.

**ADR-014 — Standalone trim presentation timing:** Establish a reliable common presentation timeline from container timing and the selected streams' timing together. Do not assume zero, trust `format.start_time` alone, or use the earliest stream start without validation. Different stream time bases and legitimate stream start offsets are acceptable when their mapping is reliable; negative timestamps are acceptable when their timing relationship can be preserved. Reject contradictory or insufficient timing data, or a request whose source presentation interval cannot be established reliably. Do not silently rewrite timestamp discontinuities. For audio on a reliably mapped sample timeline, select samples in `[n_start, n_end)`, where `n_start = ceil((T_start - T_audio_origin) * sample_rate)` and `n_end = ceil((T_end - T_audio_origin) * sample_rate)`. This sample selection does not guarantee exact encoded container duration because codec delay, padding and timestamp quantization can affect output. Normalize the selected interval to a zero-based common presentation timeline while preserving relative audio/video timing and stream offsets; do not independently reset streams in a way that changes synchronization.

These decisions define product direction, not implemented functionality. Profile schema, measurable reference metrics, influence controls, cache keys and evaluation criteria remain to be designed before implementation.

## Related planning decisions

The [evolution register](evolution.md) supplements these ADRs. Existing accepted text remains in force.

## Open questions for review
1. Project portability: path references or managed copies; relinking when drives move?
2. CPython 3.14.3 is verified for development. Which future dependencies, wheels and packager combinations can be distributed?
3. UI: PySide6 vs native/other, licensing/accessibility?
4. Fixed/rational sequence rate; VFR PTS mapping?
5. Narration coverage with pauses, edited speech, natural audio?
6. ASR default and weight redistribution vs user download?
7. Supported codecs and redistributable FFmpeg build?
8. Schema migration, autosave, crash recovery, cancellation/retry?
9. First-draft quality bar/user evaluation?
10. Repository/product license? Undecided.
11. Disk/cache controls for large media on initial machine?

Resolve before dependent release; record date, owner, rationale and migration impact.
