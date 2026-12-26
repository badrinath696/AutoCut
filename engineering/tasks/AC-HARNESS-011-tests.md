# AC-HARNESS-011-I — Frozen independent expectations

Status: expectations frozen before tests and production implementation.

## 5. Independent test matrix — frozen expectations

These are minimum mandatory Task 5 acceptance cases.

Preserve the identifiers and expected outcomes.

Record all expectations in engineering/tasks/AC-HARNESS-011-tests.md
before writing production implementation.

Parametrization is encouraged to avoid unnecessary test duplication.

Use exact predetermined inputs and expectations.
Do not calculate expected outcomes using the production function
being tested.

### A. Exact-rational CFR classification

Use the following independently calculated fixture grid:

Common time base: 1/120000 second.

Rate                  Ticks per frame
24000/1001            5005
24/1                  5000
25/1                  4800
30000/1001            4004
30/1                  4000
50/1                  2400
60000/1001            2002
60/1                  2000

T5-01:
For each of the eight rates, provide at least three frames
with PTS [0, delta, 2*delta] and direct duration delta.

Expected:
Correct unique exact rational rate, count 3,
endpoint 3*delta/120000 seconds.

T5-02:
Use 25 FPS, time base 1/120000, origin 600000 ticks,
PTS [600000, 604800, 609600], duration 4800.

Expected:
25 FPS, start 5 seconds, endpoint 128/25 seconds,
duration 3/25 seconds.

No independent origin reset.

T5-03:
Empty, one-frame and two-frame sequences.

Expected:
No successful CFR classification.

T5-04:
For 25 FPS, use duplicate, decreasing or missing PTS.

Expected:
Reject incomplete or contradictory evidence.
No validated result.

T5-05:
At time base 1/120000:
PTS [0, 4800, 14400, 19200], duration 4800.

Expected:
Reject missing-frame discontinuity.
Do not infer a successful 25 FPS sequence.

T5-06:
At time base 1/120000:
PTS [0, 4800, 9601, 14400].

Expected:
Reject non-exact cadence, even when the deviation is one tick.

T5-07:
At time base 1/120000:
PTS [0, 4800, 10800, 15600].

Expected:
Reject irregular cadence.

T5-08:
At time base 1/51000:
PTS [0, 2000, 4000, 6000], duration 2000.

This is exactly 51/2 FPS, outside the candidate universe.

Expected:
Reject unsupported cadence.

T5-09:
At time base 1/25:
PTS [0,1,2,3,4,5,6,7,8,9].

Expected:
Reject ambiguity between 25, 24 and 24000/1001 under the
conservative competing-rate envelope.

Do not remove the competitors because their period is fractional.

T5-10:
At time base 1/25:
PTS [0,1,2,3,4,6,7,8,9,10].

Expected:
Reject the dropped-frame/coarse-time-base case.

T5-11:
At time base 1/15000:
PTS [0,500,1000], duration 500.

The 30000/1001 candidate differs from the 30/1 grid by a
total residual width of exactly one tick.

Expected:
Reject ambiguity at the inclusive one-tick boundary.

Using [0,500,1000,1500], duration 500:

Expected:
Accept unique 30/1 classification when all other evidence is valid.

T5-12:
At time base 1/1000:
PTS [0,33,67,100,133], consistent quantized 30 FPS-like timing.

Expected:
Reject because fractional-tick positive classification is
outside the initial approved scope.

T5-13:
Exact 25 FPS decoded sequence with absent, misleading or
conflicting nominal/average frame-rate hints.

Expected:
Classification follows complete decoded evidence, not metadata
hints alone.

T5-14:
Malformed, non-positive, invalid or duplicate candidate-rate
configuration; non-positive time base; malformed timestamp type.

Expected:
Structured rejection without clipping, rounding or float fallback.

### B. Endpoint and evidence completeness

T5-15:
25 FPS, time base 1/120000:
PTS [0,4800,9600], final duration 4800.

Expected:
Direct endpoint 3/25 seconds.

T5-16:
Same regular PTS sequence with missing, zero or negative
final decoded-frame duration.

Expected:
Reject missing or invalid mandatory endpoint evidence.

T5-17:
Same sequence with final duration 4799 or 4801.

Expected:
Reject contradictory final duration.

T5-18:
An explicitly provided intermediate duration contradicts
the exact frame grid.

Expected:
Reject contradiction.

An absent optional intermediate duration with complete exact
PTS and reliable final duration does not itself invent a duration
or invalidate otherwise sufficient evidence.

T5-19:
Observer has an apparently valid prefix, but EvidenceJob ends
failed, cancelled, timed out, incomplete or unavailable.

Expected:
No validated cadence or clip result.
Preserve the applicable original failure information.

T5-20:
Complete summary disagrees with observer count, endpoints,
first/last PTS, selected identity or rational time base.

Expected:
Reject contradiction.

T5-21:
Attempt to finalize or reuse observer state from a different
source/stream context or already failed traversal.

Expected:
Reject; no cross-source or stale-state acceptance.

### C. Common timeline and A/V interval rules

T5-22:
Video time base 1/120000, 25 FPS, origin 600000,
five frames and duration 4800 ticks each.

Audio time base 1/48000, effective start 240000 ticks,
9600 effective samples at 48000 Hz.

Expected:
Shared start 5 seconds.
Both endpoints 26/5 seconds.
Shared duration 1/5 second.

T5-23:
Video and audio mapped starts are exactly zero and endpoints
are exactly equal, using different rational time bases.

Expected:
Shared interval accepted.

T5-24:
Both selected mapped starts are negative.

Expected:
Reject negative presentation origin.

T5-25:
Video start 0, audio effective start 1/48000 second.

Expected:
Reject non-zero relative A/V start, even though the offset
is only one sample.

T5-26:
Required common mapping evidence missing, contradictory,
belongs to a different occurrence, or merely shares an enum label.

Expected:
Reject.
Do not infer common origin from the earliest timestamp.

T5-27:
Video duration 2/5 seconds, audio duration 11/25 seconds.

Expected:
Reject unequal effective intervals.
No padding or shared-interval guess.

T5-28:
Video duration 2/5 seconds.
Audio effective sample count 19199 or 19201 at 48000 Hz.

Expected:
Reject one-sample mismatch.

Exactly 19200 samples:
Accept when all other required evidence agrees.

T5-29:
30000/1001 FPS, 15 frames.
Video duration 1001/2000 second.
24024 effective audio samples at 48000 Hz.

Expected:
Exact shared interval accepted.

For 12 video frames, the theoretical audio count is 19219.2.
Neither 19219 nor 19220 actual samples is exactly equal.

Expected:
Reject both approximated intervals under the initial policy.

T5-30:
Use independently validated Task 4 effective AAC interval:
start 0, samples 2400 at 48000 Hz, endpoint 1/20.

Expected:
Use those effective values unchanged.
Do not subtract priming or discard padding again.

A failed Task 4 contradictory-evidence result must remain rejected.
Do not claim AAC reference-profile compatibility from this
mathematical reconciliation case.

T5-31:
VIDEO_ONLY with a valid video interval.

Expected:
Accept video interval independently of intentionally omitted audio.

REQUIRE_AUDIO with absent required audio:
Reject.

PRESERVE_IF_PRESENT:
Unsupported.

### D. Reference compatibility and timing comparison

T5-32:
Two otherwise compatible input rates 25/1 and 50/2.

Expected:
Equivalent reduced rational rates compare equal.

25/1 versus 30000/1001, or 30/1 versus 30000/1001:
Reject differing rates.

T5-33:
Explicit NUT/FFV1 engineering reference facts with applicable
PCM s16le, 48000 Hz audio, matching explicit presentation
properties and reliable timing.

Expected:
Reference compatibility succeeds.

Unknown header signature alone is not rejection if exact
format_name "nut" and all mandatory facts agree.

T5-34:
Ambiguous format name:
"mov,mp4,m4a,3gp,3g2,mj2" or "matroska,webm".

Expected:
Reject as unavailable or unsupported mandatory compatibility.

A positive contradictory header observation with claimed NUT:
Reject.

T5-35:
Unsupported container or codec, missing required configuration,
wrong selected stream properties or a request requiring an
unapproved transformation.

Expected:
Reject; no silent defaults or substitution.

T5-36:
Independently vary dimensions, aspect ratio, pixel format,
audio sample rate, channel layout or relevant presentation
properties between otherwise compatible clips.

Expected:
Reject required-property mismatch or missing required facts.

Do not automatically resize, distort, resample or remap channels.

T5-37:
Expected reference interval 2/5, observed equivalent
rational interval 4/10.

Expected:
Exact comparison succeeds.

Observed 2/5 + 1/120000, absent endpoint, inconsistent
timeline coordinate or failed evidence:

Expected:
Reject; no implicit tolerance.

T5-38:
Reference metadata-policy observations explicitly establish
no unauthorized inherited source tags or chapters while
allowing required structural metadata.

Expected:
Policy validation succeeds.

Unexpected source metadata, unapproved chapters, missing mandatory
inspection evidence or lost required presentation semantics:

Expected:
Reject or mark mandatory compatibility unavailable.

Do not claim actual stripping occurred without output evidence.

### E. Resource, streaming and real-tool acceptance

T5-39:
Feed at least 5000 and then 20000 exact 25 FPS records
with fixed candidate configuration.

Expected:
Same bounded number of retained candidate states.
Exact counts and endpoints.
No timestamp arrays, growing collections or spool files.

Verify actual logical memory behavior proportionately.
Do not claim a constant-RSS proof.

T5-40:
Missing or insufficient injected memory/resource budget
for the simultaneous classifier and parser state.

Expected:
Structured resource failure with original cause and dimension.
No successful partial value.
No hidden default or duplicate record/byte charging.

T5-41:
Successful real FFmpeg/FFprobe NUT/FFV1 video-only
fixture: 25 FPS, five frames, direct decoded duration.

Expected:
Unique 25/1 cadence, five frames and exact duration 1/5 second.

Use an independently determined fixture timeline.
Require successful independent probe completion.

T5-42:
Successful real NUT/FFV1/PCM s16le, 48000 Hz reference
fixture: 25 FPS, five video frames and 9600 effective audio samples.

Expected:
Reliable common start and exact equal 1/5 second endpoints.
No guessed audio correction.

Use explicit fixture properties and independently inspect
the frame/sample evidence.

T5-43:
Real reference fixture with common positive presentation
origin of 5 seconds, when the fixture construction reliably
establishes and independent probing confirms that origin.

Expected:
Both mapped starts 5 seconds, endpoints 26/5 seconds,
shared duration 1/5 second.

Unexpected representation must fail the mandatory fixture
rather than silently changing the oracle.

T5-44:
Real mismatched A/V reference fixture:
25 FPS, ten video frames (2/5 seconds), audio duration
11/25 seconds (21120 samples at 48000 Hz).

Expected:
Both evidence collections may succeed individually.
Combined compatibility must reject unequal intervals.

Do not perform production concatenation.

T5-45:
Existing Task 4 decoded-evidence, resource and evidence-contract
regressions.

Expected:
Previously accepted behavior remains unchanged.

T5-46:
Scope and architecture inspection.

Expected:
Exact allowlisted files only.
No modification to existing production modules or tests.
No new dependency, public operation, command generator,
production scheduling, full output QC or publication path.

No production concatenation activation.


## Executed coverage and evidence

All expectations above were frozen before production code. Initial unit tests
failed collection because the new module was absent. The four real fixtures
first passed independent generation/probe assertions, then failed at the missing
module import. This does not establish behavioral failures for every negative
case. Supplemental assertions were added after the first implementation pass;
the executable test-first record is therefore partial, not fully test-first.
They reproduced acceptance of a mismatched endpoint timeline, unknown mandatory
properties, float sample rate and absent metadata inspection before corrections. A later assertion also reproduced float clock-anchor acceptance before exact-rational validation was added.
Effective-audio and owned-traversal adapter tests also preceded those additions.

Names below omit the common `test_` prefix. `FF` refers to the new FFmpeg module.

| Case | Executable test or inspection |
|---|---|
| T5-01 | t5_01_exact_grid (eight independent delta oracles) |
| T5-02 | t5_02_nonzero_origin |
| T5-03 | t5_03_empty_and_t5_04_order; t5_03_05_to_12_16_to_18_reject |
| T5-04 | t5_03_empty_and_t5_04_order; t5_04_14_missing_malformed_pts |
| T5-05 | t5_03_05_to_12_16_to_18_reject: discontinuity |
| T5-06 | same: one-tick deviation |
| T5-07 | same: irregular cadence |
| T5-08 | same: unsupported 51/2 |
| T5-09 | same: coarse time base, all eight competitors |
| T5-10 | same: dropped-frame coarse sequence |
| T5-11 | t5_11_inclusive_boundary_and_subset |
| T5-12 | t5_03_05_to_12_16_to_18_reject: fractional-period sequence |
| T5-13 | t5_13_metadata_hint_cannot_establish_cadence |
| T5-14 | t5_14_invalid_configuration; t5_04_14_missing_malformed_pts |
| T5-15 | t5_15_18_direct_endpoint_optional_duration |
| T5-16 | t5_03_05_to_12_16_to_18_reject: absent/nonpositive final duration |
| T5-17 | same: 4799/4801 final durations |
| T5-18 | same: contradictory intermediate duration; t5_15_18_direct_endpoint_optional_duration |
| T5-19 | t5_19_21_failed_and_stale; t5_19_21_owned_traversal_preserves_original_resource_failure |
| T5-20 | t5_20_summary_reconciliation; t5_20_time_base_and_coordinate_mismatch |
| T5-21 | t5_19_21_failed_and_stale; t5_21_completed_observer_cannot_finalize_twice; owned-traversal test |
| T5-22 | t5_22_exact_stream_time_bases_and_t5_32_close_rates; t5_22_23_28_29_30_common_intervals; FF T5-43 |
| T5-23 | t5_22_23_28_29_30_common_intervals; FF T5-42 |
| T5-24 | t5_24_25_27_28_29_reject_intervals |
| T5-25 | same: one-sample offset |
| T5-26 | t5_26_mapping_and_t5_31_policy; t5_26_mapping_anchors_require_exact_rationals |
| T5-27 | t5_24_25_27_28_29_reject_intervals; FF T5-44 |
| T5-28 | interval parametrizations: 19199/19200/19201 samples |
| T5-29 | interval parametrizations: 24024 accepted; 19219/19220 rejected |
| T5-30 | t5_30_effective_audio_adapter_and_failed_evidence |
| T5-31 | t5_26_mapping_and_t5_31_policy; FF T5-41 |
| T5-32 | t5_32_reference; t5_32_independently_classified_rate_equality |
| T5-33 | t5_32_reference |
| T5-34 | t5_34_35_36_compatibility_reject |
| T5-35 | same; t5_35_unavailable_required_facts |
| T5-36 | t5_34_35_36_compatibility_reject |
| T5-37 | t5_37_exact_comparison |
| T5-38 | t5_38_metadata; t5_38_missing_inspection_field_is_not_empty_observation |
| T5-39 | t5_39_bounded_state; t5_39_retained_candidate_state_and_allocations |
| T5-40 | t5_40_memory_failure; t5_40_simultaneous_memory_and_no_duplicate_charges |
| T5-41 | FF test_reference_fixture[T5-41] |
| T5-42 | FF test_reference_fixture[T5-42] |
| T5-43 | FF test_reference_fixture[T5-43] |
| T5-44 | FF test_reference_fixture[T5-44] |
| T5-45 | Existing Task 4, resource and evidence suites in required command |
| T5-46 | Git inventory: five authorized untracked files only; no tracked diff or staged files. No public exports, CI, dependencies, commands for production rendering, scheduling or publication changed. |

### Final local verification

Both strict capability flags were set to `1` for the required command:

```powershell
& .\.venv-uv\Scripts\python.exe -B -m pytest -ra -p no:cacheprovider tests/test_media_concat_validation.py tests/test_media_concat_validation_ffmpeg.py tests/test_media_decoded_evidence.py tests/test_media_decoded_evidence_ffmpeg.py tests/test_media_resource_contracts.py tests/test_media_evidence_contracts.py
```

Result: 286 passed, zero failed, zero skipped, 14.47 seconds. This includes
106 new cases and 180 existing cases. Earlier intermediate runs are superseded.
FFmpeg and FFprobe are the existing Gyan 9.1 essentials build; Python is 3.14.3.
Independent probes establish direct frame durations, five/ten frames,
9600/21120 samples and the five-second origin. Audio uses generated silence.
The real tests collect video and audio with one shared EvidenceJob.

`python -B -m ruff check --no-cache` on all three new Python files: clean.
Targeted mypy initially hit duplicate module-name resolution. With
`--explicit-package-bases`, a unique temporary `--cache-dir` and `MYPYPATH`
pointing to `tests`, it reports eight errors in unchanged `evidence.py` (two)
and `discovery.py` (six), none in the three new files. Mypy remains nonblocking.
The environment variable was restored. No dependency changes were made.

No retained timestamp arrays or spool writes exist. Candidate state contains
exactly eight extrema/period slots. Traced Python allocations during the 20000
record test remained below the asserted 100000-byte bound; this is not RSS.
The shared logical peak reserves classifier state plus the existing runner
reserve plus eight times the injected record-byte limit. It does not consume
parser evidence-byte or record counters a second time.

Process cleanup check: Get-Process returned zero python/ffmpeg/ffprobe processes.
CIM command-line inspection was unavailable in the sandbox and is not claimed.
No matching native staging directories were listed. Pytest fixtures and mypy
caches use sandbox-managed temporary directories; no broad deletion was run.
No source or reference media was accessed. Whitespace and conflict-marker checks
are performed on all five new files in addition to git diff --check.

## Bounded correction oracles, recorded before edits

- F01: unavailable and invalid strings reject even when both fact sets match.
- F02: both interval and mapping stream identities require non-negative exact integers. Zero remains valid. Negative decoded audio identity rejects.
- F03: two valid 4800-tick durations followed by an absent, zero or negative final duration reject at PTS 0, 4800 and 9600. Three valid durations end at 3/25 seconds.
- F04: video-only rejects selected audio or clock mapping arguments and any populated audio compatibility field. A source may still contain audio that selection intentionally omits.
- F05: one authoritative error code survives translation alongside the identical outcome; conflicting error codes retain all diagnostics with only a generic incomplete classification. OUTPUT_QC initialization failures retain the exact resource cause and requested phase.
- T5-40: the inclusive logical peak accepts at exactly 806912 bytes for the 65536-byte record limit on the current shared runner contract, and rejects one byte below without double-counting evidence.

### Correction reproduction and coverage

The unchanged implementation exposed F01 unavailable mandatory facts, F02
invalid interval/mapping and decoded-audio identities, F04 conflicting selected
audio inputs, and F05 loss of authoritative failure codes. The first phase
test hit a read-only tracker method; after patching the class rather than its
instance, replaying the original phase behavior reproduced the missing outcome.
F03 and both exact T5-40 memory-boundary cases passed before the production
correction. The original initial implementation still has the partial
test-first chronology described above.

The F01 tests strengthen T5-35 and T5-36. F02 covers T5-26 and T5-30. F03
isolates T5-16, F04 strengthens T5-31 and T5-33, and F05 strengthens T5-19
and T5-40. The existing cleanup note test still checks exception identity.
The bounded affected selection passed 47 tests with 89 deselected:

    python -B -m pytest -q -p no:cacheprovider tests/test_media_concat_validation.py -k 'test_f0 or t5_19 or t5_26 or t5_30 or t5_32 or t5_35 or t5_40'

T5-29 operates on exact mapped interval fixtures, and T5-30 tests supplied
effective AAC evidence rather than AAC reference compatibility. T5-33 through
T5-36 and T5-38 use explicit synthetic compatibility and inspection facts.
T5-37 rejects absent observed evidence at its interval boundary, with failure
propagation exercised separately. T5-39 and T5-40 establish bounded logical
state and accounting, without an RSS guarantee. Production fact extraction,
staged-source binding, and hosted cross-platform fixture behavior remain
outside the local evidence.

The consolidated six-file command documented above ran once after correction,
with both strict flags set and restored in finally. It collected 320 tests:
320 passed, zero failed and zero skipped in 37.42 seconds. The existing
real-media cases ran. Targeted Ruff was clean. Targeted mypy with the same
explicit package bases and a fresh sandbox cache reported the same eight
diagnostics in unchanged dependencies. At completion Get-Process found zero
Python/FFmpeg/FFprobe matches. No native staging directories or pytest-prefixed
directories in the shell's TEMP were listed. Pytest uses sandbox-managed
temporary storage; host-wide cleanup and CIM were not verified.
