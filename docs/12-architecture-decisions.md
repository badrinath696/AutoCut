# Architecture decision record
## Accepted
**ADR-001:** Windows, local-first; optional cloud later, never mandatory. Privacy/scope drive this; hardware-aware models required.

**ADR-002:** Python modular monolith; incremental integration without service overhead. Enforce boundaries; no microservices without need.

**ADR-003:** FFmpeg/FFprobe direction; broad media support; exact build/codecs require license review.

**ADR-004:** Hybrid intelligence: deterministic algorithms + ML/CV + rules/scoring + optional LLM. Predictable validation/execution and contextual suggestions.

**ADR-005:** Versioned validated EDL separates decisions and renderer; timebase/VFR/transition semantics still open.

**ADR-006:** Resource-aware local inference; no GPU assumption, serialize heavy work on initial 8 GB machine, no unmeasured speed promises.

**ADR-007:** Reuse open source, no MVP model training; audit code, binary, codec, model licenses.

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
