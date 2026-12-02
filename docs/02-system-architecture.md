# System architecture
Use one Windows application/process with cohesive Python modules and adapters. A coordinator sequences jobs and reports progress; no service fleet.
```text
UI → project/job coordinator → project store (SQLite proposed)
  → ingest/FFprobe; audio/ASR/scene/vision; narrative + ranking
  → validated EDL → FFmpeg renderer → QC → user review
```
Presentation owns import/status/review; orchestration owns stage sequencing/cancel/resources; domain owns assets/constraints/EDL/validation; adapters own filesystem/SQLite/tools/models; infrastructure owns config/logging/cache/model discovery/hardware profile.

Deterministic code handles parsing, timestamps, validation and rendering. Models suggest evidence, never unchecked commands. Editing combines constraints, scoring, optional LLM. EDL is versioned and renderer-independent. Heavy stages are bounded, observable, and sequential as needed. Source is read-only. Model output is untrusted: parse/validate/allowlist, then renderer builds argument arrays/filter graphs; never execute model text.

SQLite is proposed for metadata, not media blobs. Source copy/reference, relinking, project portability, migrations, cancellation and crash recovery remain open. Cloud providers, if justified, sit behind interfaces; local mode remains supported.
