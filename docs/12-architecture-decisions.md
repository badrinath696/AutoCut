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

These decisions define product direction, not implemented functionality. Profile schema, measurable reference metrics, influence controls, cache keys and evaluation criteria remain to be designed before implementation.

## Open questions for review
1. Project portability: path references or managed copies; relinking when drives move?
2. Python version supporting dependency and packager set? 3.14 may lack wheels.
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
