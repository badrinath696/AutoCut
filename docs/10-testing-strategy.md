# Testing strategy
Testing is mandatory. The existing suite covers media tools, validation, standalone trim, resource and evidence contracts, process lifecycle and filesystem safety. Synthetic fixtures and bounded decoded checks are test helpers. Broader activities below remain targets unless identified as implemented in [Current Development Status](current-status.md).

Unit: timestamp conversion, parsing, scoring constraints, EDL rules, cache keys, paths. Integration: probe/extract/scene/ASR adapters, persistence, renderer using small licensed fixtures. AI-output validation: malformed references/ranges, low confidence, missing evidence and inconsistent segmentation; unchecked output never renders. End-to-end: ingest → analyze → plan → validate → render → QC → adjustment/rerender. Performance/resource: time/memory/disk/cancel on named machine/media. Compatibility: Windows, CPU/GPU profiles, packaging, codecs, missing tools/models.

Fixtures include multiple resolutions/rates, portrait/landscape, no audio, VFR, very short clips, long VO, mixed codecs/containers, silence/no speech, corrupt/truncated, missing asset, duplicates, known-good renders. Track rights; large media may stay outside Git.

Exit code alone is insufficient. Probe streams/codecs/dimensions/rate/timebase/duration/timestamps/audio/sync and profile; verify expected content/coverage with deterministic markers where feasible. Record tool version and safe diagnostics. Default tests need no model download. Benchmark claims state hardware/settings/fixtures.

## Evidence required at operation boundaries

Record required and optional checks separately. Report passed, failed and unavailable observations with their reasons. Metadata, decoded frames and samples, timeline order and editorial constraints answer different questions. A required check without supporting evidence cannot authorize a successful publication. Preserve the existing scoped trim contract. Its metadata pass leaves unmeasured properties unverified.

Before a production adapter relies on incremental processes, test cancellation around stdout EOF, waiting, reader cleanup, finalization and successful return. Include slow consumers, deadline expiry and simultaneous failures. Specify which outcome takes precedence and verify that secondary cleanup errors leave the primary cause visible. See [acceptance groups](release-acceptance.md).
