# AC-HARNESS-012-I: frozen acceptance cases

## 7. Frozen independent test matrix

The following 46 cases are independently specified expected
outcomes.

They are mandatory acceptance requirements, not descriptions
of observed implementation behavior.

Before writing production implementation:

- Record these expectations in the authorized test record.
- Implement the relevant executable assertions first.
- Record actual initial failure or blocking evidence.
- Do not change an expected outcome merely to make tests pass.
- Do not fabricate a test-first chronology.

Tests may be parametrized.

The number of pytest-collected instances need not equal 46.

Use synthetic contracts for isolated validation and real
staged-media evidence where the requirement concerns actual
integration.

T6-01 — Explicit request contract

A request with at least two ordered sources, explicit
destination, valid stream selections, audio policy and
reference output settings is structurally valid.

Structural validity alone does not establish media validity.

T6-02 — Source count

Zero and one source reject.

A request exactly at an injected source-count maximum is
permitted by the count check.

One above the maximum rejects without partial count
consumption, including previously consumed budget.

T6-03 — Invalid request types

Reject boolean, negative, floating-point or malformed
stream indices, invalid policy values, unknown fields and
incorrect source collection types.

Do not silently coerce incorrect types into accepted values.

T6-04 — Unsupported options

Reject arbitrary FFmpeg text, STREAM_COPY, unsupported
normalization and PRESERVE_IF_PRESENT.

No hidden strategy or configuration fallback.

T6-05 — Source and destination validation

Reject missing, empty, inaccessible or invalid sources,
unsafe destinations, existing destinations and destination
aliases to any source.

Do not modify the original source or destination.

T6-06 — Ordered repeated occurrences

A, B, A produces three ordered occurrence identities and
three independently staged copies.

Each occurrence is charged exactly once.

Equal digest values do not collapse occurrences.

T6-07 — Eligible video selection

Accept AUTO and a valid explicit index for a source with
exactly one eligible actual video stream.

Preserve the actual FFprobe stream index.

T6-08 — Invalid video cardinality

Reject zero or multiple eligible actual video streams.

An explicit index does not override rejection.

T6-09 — Attached pictures

An attached picture cannot satisfy the video requirement.

Selection must exclude attached pictures while respecting
all applicable unsupported-stream rules.

T6-10 — Invalid explicit selection

Reject explicit indices identifying absent, ineligible or
incorrectly typed streams.

Do not fall back to AUTO.

T6-11 — Required audio

REQUIRE_AUDIO accepts one valid selected audio stream per
source and rejects missing audio.

T6-12 — Extra audio streams

Reject additional unhandled audio streams under
REQUIRE_AUDIO, including when an explicit index is supplied.

T6-13 — Video-only policy

VIDEO_ONLY intentionally omits audio from all input
occurrences and records the omission.

Reject supplied audio selection.

Do not require mapped audio evidence in this policy.

T6-14 — Unsupported stream types

Reject subtitles, data, attachments and other unhandled
stream types according to the accepted design.

T6-15 — Protected media inspection

After staging, metadata and decoded-content inspection
receive only the protected staged path.

No original-source media inspection bypass is accepted.

T6-16 — Source integrity

Verify original-source hashes remain unchanged following
successful preflight and after an injected preflight failure.

Verify protected staged-file identity and digest association.

T6-17 — Cross-job evidence rejection

Evidence from job B supplied to job A rejects, even if
filename, digest, stream metadata and timing match.

T6-18 — Cross-occurrence and stream rejection

Evidence for a different occurrence, staged file or stream
rejects.

Repeated identical source bytes do not establish occurrence
identity.

T6-19 — Live plan ownership

A validated plan is usable only through its owning live
context.

After staging context exit, cancellation or failure,
attempted plan use rejects.

A fabricated or substituted plan must not gain validity
from matching public field values.

T6-20 — Deep immutability

Attempts to modify plan timing, source order, stream indices,
output settings or nested collections cannot change accepted
plan data.

A mutable request object must not retroactively alter
the validated plan.

T6-21 — Complete compatibility extraction

Independently supplied explicit required facts must survive
bounded staged-source extraction without type or value loss.

Verify exact aspect ratios and selected stream identities.

T6-22 — Missing and malformed compatibility facts

Reject missing, unknown, whitespace-only, malformed and
contradictory required presentation or audio facts.

Do not create inferred values to force acceptance.

T6-23 — Reference identity and headers

Accept only the approved unambiguous reference configuration
when its mandatory evidence is established.

Reject ambiguous format identities and contradictory
positive header facts.

Preserve the approved unavailable NUT signature rule.

T6-24 — Incompatible source properties

Individually vary required dimensions, SAR/DAR, pixel format,
color properties, field order, rotation, exact CFR and
applicable audio properties.

Reject every incompatibility that would require an
unapproved transformation.

T6-25 — Output configuration

Reject missing, malformed, incompatible or unapproved
output configuration.

Reject implicit output policy or normalization defaults.

A complete matching engineering-reference configuration is
structurally acceptable, subject to real evidence gates.

T6-26 — Positive common-clock evidence

Independently established clock evidence for the same
protected source occurrence and selected A/V streams
supports the approved identity mapping.

Use exact rational anchors.

Include different rational stream time bases.

T6-27 — Insufficient mapping evidence

Identical decoded starts/endpoints without independently
established clock evidence must reject.

A matching filename, digest, boolean or timeline enum
does not establish the mapping.

T6-28 — Contradictory mapping

Reject wrong context, wrong stream identity, non-identity
mapping, contradictory anchors, negative mapped starts
and genuine relative A/V offsets.

T6-29 — Effective decoded evidence

Use Task 4 effective audio timing rather than raw
uncorrected preroll timing.

Do not apply skip/discard correction a second time.

Reject incomplete, unavailable or contradictory evidence.

Preserve Task 5 cadence and endpoint rules.

T6-30 — Exact interval mismatch

Reject any unequal required A/V effective interval,
including a one-sample mismatch at 48000 Hz.

Do not pad, truncate or average.

T6-31 — Shared nonzero origin

Use verified interval [5, 26/5) for a clip.

Its duration is exactly 1/5.

When first in the schedule, its placement is [0, 1/5).

The positive original source origin must not become
an unintended output offset.

T6-32 — Exact ordered cumulative schedule

Given compatible source intervals:

A: [5, 26/5), duration 1/5.
B: [0, 2/5), duration 2/5.
A: repeated occurrence, duration 1/5.

Expected output placements:

A1: [0, 1/5)
B:  [1/5, 3/5)
A2: [3/5, 4/5)

Expected total duration: exactly 4/5.

No gaps, overlaps or occurrence collapse.

T6-33 — No accumulated rounding

Use compatible exact 24 fps clips of eight frames each,
with duration exactly 1/3.

Two clips produce an exact schedule endpoint of 2/3.

No floating-point or rounded microsecond schedule drift.

T6-34 — Duration-budget boundaries

For duration 1/3 second:

333333 microseconds rejects.
333334 microseconds accepts.

For aggregate duration 2/3 second:

666666 microseconds rejects.
666667 microseconds accepts.

Do not use the sum of individually rounded values as the
aggregate timing or accounting authority.

Do not double-count matching audio and video durations.

T6-35 — Dimension and pixel limits

Check exact inclusive width, height and pixel bounds.

Reject one-unit excess and invalid dimension types.

Reject configured output dimension violations.

Source metadata violations prevent full decoded traversal.

Reconcile selected-stream evidence and applicable properties.

T6-36 — Missing resource configuration

Missing mandatory applicable limits reject before the work
they are required to bound.

Preserve the original ResourceNotBudgetedError cause where
the existing contract requires the translation.

Do not substitute unlimited or hidden production defaults.

T6-37 — Shared resource accounting

Validate cumulative charges across multiple occurrences
and applicable evidence traversals.

Do not double-charge existing staging/evidence counters.

A resource overrun preserves its dimension and original
ResourceLimitExceededError semantics.

T6-38 — Overall job deadline

Use deterministic injected time control where appropriate.

Example:

Overall wall budget: 1000 ms.
Elapsed staging: 700 ms.

Remaining overall budget cannot exceed 300 ms.

At deadline expiry, reject before starting new subprocess
work.

An evidence job cannot reset the wall-clock budget.

Test before, at and after the actual expiry boundary.

T6-39 — Evidence deadline and subprocess ceilings

Repeated evidence traversals do not restart the enclosing
evidence deadline.

The effective process deadline cannot exceed the remaining
applicable job/evidence deadlines or process ceiling.

Verify timeout attribution and original resource-cause
preservation.

T6-40 — Cancellation propagation

Pre-cancelled jobs reject before unnecessary work.

Cancellation during preflight prevents a usable result,
propagates through subprocess execution and initiates
bounded cleanup.

Do not treat cancellation as incompatible media.

T6-41 — Logical and physical failures

Independently exercise missing budget, logical resource
breach, physical disk exhaustion and operational failure.

Preserve their distinct classifications and cause chains.

Do not claim logical counters guarantee physical disk
reservation or process RSS bounds.

T6-42 — Failure cleanup and deadline

Inject primary failure and secondary cleanup failure.

Preserve the primary failure.

Use one bounded enclosing cleanup deadline.

Release and remove owned resources safely where possible.

Report residual or uncertain resources without claiming
successful cleanup.

No validated plan may escape a failed preflight.

T6-43 — Real protected-source video-only preflight

Use deterministic, locally generated reference fixtures
with independently established expected properties.

Exercise actual native staging and protected-path FFprobe
inspection where required.

Verify exact stream selection, decoded cadence, compatible
properties and expected cumulative schedule.

Do not render a concatenated output.

If mandatory reference facts cannot be obtained, report
the exact missing evidence rather than inventing values.

T6-44 — Real protected-source A/V preflight

Use deterministic reference NUT/FFV1/PCM fixtures with
independently established expected intervals.

Verify:

- Protected source association.
- Real selected-stream evidence.
- Independently demonstrated common-clock evidence.
- Exact effective audio/video equality.
- Exact cumulative schedule.
- Failure on a genuine mismatched interval.

Synthetic mapping alone cannot satisfy the real positive
mapping requirement.

If actual independent common-clock evidence is unavailable,
record this case as blocked, not passed.

T6-45 — Existing accepted behavior

Verify relevant existing staging, decoded evidence,
compatibility validation, resource, evidence and subprocess
contracts remain intact.

When a shared interface is changed, include affected
existing callers and regression tests.

Standalone trim behavior must remain unchanged.

T6-46 — Scope and publication exclusion

Verify by inspection and executable boundary assertions
where applicable:

- No production FFmpeg rendering command is constructed
  or executed by Task 6.
- No concatenated output is published.
- No production success result is emitted.
- No EDL changes.
- No Task 7, 8, 9 or 10 implementation.
- No unapproved dependencies or architecture expansion.
- Production concatenation stays disabled.

## 9. Independent test matrix and test-first requirements

Recover and retain all original T6-01 through T6-46 cases.

No case is removed, deferred, converted into a skip or replaced
with synthetic-only acceptance.

Preserve unchanged:

T6-01 through T6-20.
T6-29 through T6-42.
T6-45 and T6-46.

Apply only the following approved refinements.

### T6-21 through T6-25

Extend applicable compatibility assertions to verify:

- Exact extraction of available mandatory facts.
- Explicit classification of authorized unavailable facts.
- Preservation of strict default behavior.
- Rejection of missing mandatory evidence outside the exception.
- Rejection of malformed, contradictory and mismatched facts.
- Rejection of observed-versus-unavailable mismatches.
- Distinction between missing rotation and explicit zero.
- Single-channel PCM with unavailable layout under the
  explicit engineering policy.
- Rejection of multichannel PCM with unavailable layout.
- Correct decoded picture-structure classification.
- Rejection of interlaced, mixed and contradictory flag cases.
- Explicit output configuration and unavailable-property
  disclosure without hidden defaults.

Retain the original container, dimension, aspect, pixel,
rational-rate and transformation-rejection requirements.

### T6-26 through T6-28

Preserve the original positive and negative mapping requirements.

Add independently specified assertions for:

- Packet-derived exact identity-clock anchors.
- Different exact stream time bases.
- Shared nonzero source origins.
- Missing, malformed and non-positive packet durations.
- Packet gaps and overlaps.
- Contradictory PTS/DTS.
- Unsupported side data.
- Incorrect stream or occurrence identities.
- Available stream-start contradictions.
- Packet-versus-decoded interval disagreement.
- Genuine relative offsets and unequal endpoints.

Matching decoded intervals without trusted mapping evidence
must still reject.

### T6-43 — Real protected video-only preflight

Retain actual native protected staging and real FFprobe evidence.

Use the approved narrow reference profile and independently
established fixture expectations.

Verify:
- Protected source association.
- Stream selection.
- Exact decoded cadence and final-frame duration.
- Approved compatibility evidence and unavailable disclosures.
- Exact cumulative schedule.
- No audio mapping or rendering.

### T6-44 — Real protected A/V preflight

Retain actual native protected staging and real media evidence.

Exercise the demonstrated packet-derived mapping mechanism.

Include positive equal A/V intervals at zero and nonzero
origins, together with negative genuine relative-offset and
unequal-endpoint controls.

Verify:
- Protected source and selected-stream association.
- Independent packet anchors.
- Effective decoded audio/video interval equality.
- Exact cumulative scheduling.
- Required rejection of mismatched intervals.
- Approved compatibility policy and unavailable disclosures.

Synthetic mapping alone cannot satisfy this test.

Do not weaken any negative outcome merely to obtain passing tests.

Freeze the amended test expectations in AC-HARNESS-012-tests.md
before writing the corresponding production implementation.

Implement relevant executable assertions first.

Record genuine implementation-absence or failing evidence.
Where existing behavior already satisfies an assertion,
record that honestly.

Do not fabricate test-first chronology.


## Evidence reconciliation

The original cases and approved amendments above were frozen before production
changes. Request and schedule tests first failed collection because their
modules did not exist. Eleven packet, picture and shared-wall assertions then
failed before their corresponding code was added. The pre-cancelled subprocess
test separately reproduced a spawn attempt before the boundary fix. Some
supplemental tests, including the physical-capacity classification assertion,
were added with or after their code. The executable chronology is partial.

| Cases | Local evidence and limits |
|---|---|
| T6-01–04 | Typed request and invalid type, count-minimum, strategy and field tests. Inclusive and atomic maximum count are covered by existing staging regression. |
| T6-05 | Existing path and destination staging tests. Hard-link alias test is pending native execution after sandbox WinError 5. |
| T6-06 | Existing staging regression exercises A/B/A order and digest. Adapter fixture checks repeated-copy identities for A/A. |
| T6-07–14 | Selection unit checks cover AUTO, explicit index, attached pictures, cardinality, wrong stream, required/extra audio, omission and unsupported stream. |
| T6-15–16 | Real FFprobe adapter tests exercise separately copied media and hash preservation through success and rejection. Native locks are pending. |
| T6-17–18 | Per-traversal context and selected-index checks plus accepted Task 5 context regression. Task 6 has no public evidence injection API. Independent cross-occurrence fault coverage is indirect. |
| T6-19–20 | Real adapter tests reject substituted plans and use after context exit. Model and plan definitions use frozen records and tuples. Cancellation-at-use and assignment mutation are not separately exercised. |
| T6-21–25 | Explicit facts, malformed aspect, missing/explicit rotation, unavailable mono layout, picture flags and trusted real probe tests. Existing strict Task 5 suite ran. The full field-by-field mismatch matrix is not independently exercised at the Task 6 boundary. |
| T6-26–28 | Exact positive packet tests and tests for PTS/DTS, gap, overlap and zero duration. Real adapter tests exercise zero/nonzero origin and offset/endpoint rejection. Missing and substituted packet evidence edge cases have partial direct coverage. |
| T6-29–30 | Existing decoded/effective-audio suite, packet-vs-decoded reconciliation, and real unequal interval rejection. The one-sample oracle is covered in accepted Task 5 tests. |
| T6-31–34 | Exact A/B/A placement and aggregate 2/3 tests. Tests exercise inclusive per-clip and aggregate ceiling boundaries. |
| T6-35–37 | Metadata and output checks execute in preflight. Missing-memory test rejects before staging. Existing staging and process tests exercise inclusive limits and original causes. Task 6-specific adversarial dimension and cumulative accounting assertions are partial. |
| T6-38–39 | Independent 700 ms elapsed staging example checks the original wall deadline. Existing runner and evidence deadline tests execute. A deterministic combined cleanup/deadline fault sequence is not independently exercised. |
| T6-40 | Pre-cancelled preflight cannot stage, and pre-cancelled incremental execution cannot spawn. Existing in-flight cancellation tests execute. |
| T6-41–42 | Existing staging fault tests plus typed physical-capacity assertion. Primary error and residual reporting use shared cleanup. An end-to-end injected cross-layer cleanup failure is unverified. |
| T6-43–44 | Five real-media adapter scenarios passed. Matching native protected Windows tests remain pending and were excluded from sandbox runs. |
| T6-45 | Consolidated regression, followed by targeted recheck. Only the native hard-link setup failed in the consolidated selection. |
| T6-46 | Inventory and source inspection. No renderer, output publication, EDL or workflow changes. Real adapter tests check destination stays absent. |

## Executed verification

Interpreter: .venv-uv/Scripts/python.exe. The strict environment flags were both
set to 1 during the consolidated and post-fix runs and restored in finally.

- Initial focused request/schedule run: 14 passed after implementation.
- Initial adapter run found Fraction serialization in the request snapshot.
  A subsequent run found a test double whose disk capacity was too small for
  repeated PCM. Both were corrected. The five adapter cases then passed.
- Consolidated command used -B -m pytest -ra -p no:cacheprovider, all three new
  test modules, the ten accepted contract modules listed in the amendment, and
  test_media_tools, test_media_validation, test_media_trim, test_media_trim_command,
  test_media_trim_execution, test_media_trim_integration, test_media_trim_quality_control
  and test_media_trim_service. Selection was
  -k 'not native and not real_media_reads_under_native_protection'.
  854 collected, 834 passed, 1 failed, 19 deselected, no skips. The failure
  was test_aliases_and_dangling_destination at os.link (sandbox WinError 5).
- Post-fix run used the same pytest flags with the three new modules plus
  test_media_process_streaming, test_media_process_lifecycle, test_media_staging
  and test_media_decoded_evidence. Selection was
  -k 'not native and not aliases_and_dangling_destination'.
  275 collected, 256 passed, 19 deselected, no failures or skips.

The remaining native verification includes the hard-link regression, genuine
Windows staging and real protected FFprobe integration. The adapter tests use
real FFmpeg/FFprobe and a test-only filesystem adapter. They are not evidence
of native ACL, file locking or host-wide cleanup.

After adding the shared-cleanup check, the same post-fix command collected 276
tests and passed all 257 selected, with 19 deselected and zero skips in 50.60 s.
The new cleanup test runs a real child against the test-only staging adapter,
injects a secondary subprocess cleanup report, checks the shared deadline and
sanitized note, and verifies that the primary exception is the same object.
It does not simulate a second staging cleanup failure. A final targeted check
of the cleanup test and accepted wrapped-resource regression passed both tests.
Ruff passed on the new Python files. The three shared files retain existing
Ruff diagnostics. Mypy reported eight pre-existing dependency errors in
evidence.py and discovery.py and none in the changed scope.

## Bounded review correction oracles

Freeze before production edits: F01 rejects explicit null or malformed probe
disposition, tags and side-data shapes with structured evidence errors. Absent
optional rotation containers still mean unavailable. F02 rejects padded
presentation strings and blank paths without changing legitimate spaced paths.
F03 rejects reference video mode on audio before any frame is accepted.
F05 rejects standalone multichannel configuration without a layout and
preserves omitted audio, mono-unavailable and explicit stereo.

### Review correction results

All 13 starting hashes matched the prior implementation report. The first
focused run of the frozen F01/F02/F03/F05 assertions produced 16 failures and
two passes. Null disposition and tags raised AttributeError. Invalid side-data
shapes escaped structured rejection in several cases. Padded pixel format and
color configuration, blank source, audio reference-video mode, and standalone
multichannel output without a layout were accepted. The grouped path test
initially stopped at the source assertion. The corrected run exercised both
the source and destination assertions. The two initial passes were malformed
rotation tag content and null side-data already rejected by the old code.

The final strict command, with both flags restored in finally, was:

    .venv-uv\Scripts\python.exe -B -m pytest -ra -p no:cacheprovider tests/test_media_concat_preflight.py tests/test_media_concat_preflight_ffmpeg.py tests/test_media_decoded_evidence.py tests/test_media_decoded_evidence_ffmpeg.py -k 'not native'

212 collected, 207 passed, five native cases deselected, no failures or skips.
Ruff reported the pre-existing import-order issue in decoded_evidence.py.
Mypy reported only the eight existing findings in evidence.py and discovery.py.

Coverage additions: single-source rejection (T6-02); original bytes and absent
output after injected failure (T6-16); substituted job, occurrence and stream
identities at the actual mapping validator boundary (T6-17/18); individual
dimension/aspect/pixel/presentation/audio mismatches before decode (T6-24);
inclusive output/source width, height and pixel values and each one-unit excess
(T6-35); real child failure with secondary runner and staging cleanup errors,
preserved primary identity and redacted residual reporting (T6-42); and exact
unavailable-property disclosures (T6-43/44). The independent cadence mismatch
assertions remain in Task 5. The new ownership assertions use synthetic source
contexts at the mapping boundary, with no public evidence injection API.

The original 46-case reconciliation remains above. Outstanding evidence includes
genuine protected Windows staging and FFprobe integration, exact combined
resource-accounting and timing fault sequences beyond the existing bounded
tests, and the hosted Windows/Ubuntu gates. Collection-only verification selected
20 deferred cases: 14 staging instances including the hard-link alias test and
the missing-capability control, one protected staging media test, and all five
Task 6 native reference instances. Selection did not execute the fixtures.

### Final audio consistency oracle

For explicit layouts, independently verify the channel count against FFmpeg's
named layout decomposition. Mono has one channel (FC), stereo has two (FL and
FR), and 5.1(side) has six (FL, FR, FC, LFE, SL and SR). Reject mismatches,
missing channel counts and layout names with no verified decomposition. Apply
the same rule to standalone output configuration and extracted evidence.
The preceding F05 test preserves video-only, unavailable single-channel
layout, explicit stereo and rejection of unavailable multichannel layout.

The frozen layout tests initially reported 10 failures and six passes.
Both configuration and extracted probe facts accepted one channel with stereo
and the other invalid combinations. After the correction, both strict flags
were enabled and restored around:

    .venv-uv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider tests/test_media_concat_preflight.py tests/test_media_concat_preflight_ffmpeg.py -k 'd12_explicit_layout or f05_output or t6_21_25_explicit_facts or t6_24_incompatible or adapter'

Result: 36 passed, 54 deselected, no failures or skips, in 7.80 seconds.
Targeted Ruff passed. Collection of the six standalone trim modules confirmed
262 cases. Native execution remains pending for the 20 previously identified
deferred cases and the 262 standalone trim cases.
