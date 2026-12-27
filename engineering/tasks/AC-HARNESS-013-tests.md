# AC-HARNESS-013-I: Frozen independent expectations

Frozen before the first Task 7 implementation or final-command probe.

## 9. Independent test-first requirements

The following matrix defines mandatory independent
expected outcomes.

Record the test cases and frozen expectations in
AC-HARNESS-013-tests.md before production implementation.

Do not derive expected outcomes from the production
implementation or the observed rendering result.

Use independent rational arithmetic, independent raw
FFprobe inspection, decoded sample counts and synthetic
content oracles where applicable.

Executable tests should precede the corresponding
production implementation wherever feasible.

Preserve an honest test-first chronology.

For each case, record:

- Requirement ID.
- Preconditions.
- Independent expected outcome.
- Executable test identifiers.
- Actual result.
- Exact limitations or incomplete coverage.

Do not claim that indirect or partial evidence satisfies
an entire requirement.

## 10. Mandatory independent test matrix

### Group A — Trusted context and command construction

T7-01 — Authentic plan ownership
Accept an authentic live validated plan.
Reject a fabricated, copied/substituted or foreign-context
plan before rendering.

T7-02 — Expired or closed context
Reject execution after context exit, cancellation or
expiration, without creating a child process or output.

T7-03 — Ordered protected sources
Map every input occurrence to its own approved staged path.
Preserve source order and repeated occurrences.
Never render from original source paths.

T7-04 — Selected stream identity
Map exact validated video/audio stream indices, including
nonzero indices. Do not rely on FFmpeg automatic selection.

T7-05 — Deterministic command construction
Identical validated inputs and configuration produce
identical argv/filtergraph values.
Use no shell and no arbitrary caller options.

T7-06 — Path safety
Handle valid spaced and Unicode filesystem paths as
separate argv entries.
Reject substituted or unsafe paths and shell/option
injection attempts.

T7-07 — Audio policy
VIDEO_ONLY maps no audio.
REQUIRE_AUDIO maps exactly the validated audio stream.
Missing required audio rejects.
No synthesized silence.

### Group B — Independent timing and presentation semantics

T7-08 — Trusted time-base retention
Preserve independently verified selected-stream
time bases or a separately proven exact mapping.
Reject missing, contradictory or substituted timing facts.

T7-09 — Common source origin
Zero and nonzero source presentation origins are
normalized exactly once.
Both selected A/V streams use the common validated origin.

T7-10 — Fractional origin
Exercise a valid non-integer source presentation origin
on a fractional-rate fixture.
Verify exact representability and output timing.
Reject unrepresentable origins rather than rounding them
silently.

T7-11 — Numeric boundary safety
Exercise exact FFmpeg rational and integer precision
boundaries, including accepted boundary controls and
rejected out-of-range cases.
Reject before launching FFmpeg.

T7-12 — Exact video-only cadence
Parameterize all eight approved rate candidates using
independent rational frame-grid expectations.
Verify every decoded output frame PTS, frame count,
cadence and reliable final-frame duration.

T7-13 — Exact A/V cadence and samples
Parameterize all eight rate candidates using fixtures
with mathematically integral clip sample counts.
Verify exact video cadence, decoded audio samples,
common origin and equal effective endpoints.

T7-14 — Clip boundaries and repeated occurrences
Verify at least three ordered occurrences, including
a repeated source and compatible differing source
time bases.
Verify exact cumulative rational boundaries.

T7-15 — Cumulative fractional-rate rounding
Use repeated short fractional-rate clips.
Verify the complete cumulative schedule, not only
individual clip durations or nominal rates.
Do not accept accumulated timestamp drift.

T7-16 — Content-order oracle
Use distinct synthetic visual regions/colors and
non-musical test signals where applicable.
Independently verify the output contains the expected
clip content in the correct order and at the
expected boundaries.
Timing alone is insufficient.

T7-17 — Unsupported timing rejects
Reject any demonstrated unsupported exact mapping,
cadence or endpoint configuration without implicit
normalization.
Do not introduce an arbitrary timing tolerance.

### Group C — Rendering profile and transformation controls

T7-18 — Reference encoding
Independently verify NUT, FFV1 and applicable PCM s16le
48 kHz output with the approved explicit configuration.
Verify selected stream topology.

T7-19 — Pixel-format preservation
Verify yuv420p and yuv422p preservation using valid
representative fixtures.
Reject unapproved formats, including rgb24.
Do not accept silent substitution.

T7-20 — Dimensions and aspect ratio
Verify exact preservation of independently expected
dimensions, SAR and DAR.
Include an explicitly non-square SAR fixture.

T7-21 — No automatic conversion
Verify command controls and demonstrate that an
unsupported conversion cannot silently succeed.
Reject unauthorized scaling, resampling, pixel conversion,
channel remapping or frame-rate conversion.

T7-22 — Metadata and chapters
Inject synthetic arbitrary source metadata and chapters.
Verify they are not inherited.
Permit required structural/encoder metadata only
under the approved policy.

T7-23 — Rotation and presentation limitations
Preserve observed versus unavailable distinctions.
Reject configurations requiring unsupported rotation,
color or field-order preservation.
Do not treat missing rotation as observed zero.
Do not silently transform the decoded picture.

T7-24 — Audio layout evidence
Accept the approved single-channel PCM unavailable-layout
case without manufacturing mono evidence.
Reject contradictory or unsupported layout configurations,
including multichannel inputs with insufficient layout
evidence.

### Group D — Output limits and resource accounting

T7-25 — Exact output-size boundary
An output whose actual byte size equals the injected
OUTPUT_BYTES limit succeeds.
Verify accounted size equals actual file size.

T7-26 — Minus-one boundary
Set the limit to one byte below the independently
established complete output size.
Reject before the exceeding chunk is written.
Observe no logical file-size overshoot at any write.

T7-27 — First-chunk rejection
A cap smaller than the first incoming chunk rejects
without writing any bytes from that chunk.

T7-28 — Mid-stream byte-cap failure
Use multiple binary chunks and force a later overrun.
Previously accepted bytes remain correctly accounted.
The rejected chunk is not written.
The partial artifact is not returned as successful.

T7-29 — Binary integrity and stderr isolation
Verify arbitrary binary bytes survive unchanged,
including LF/CRLF byte sequences.
Stderr must not enter the media output.
Read chunks and queues remain bounded.

T7-30 — Combined temporary-disk accounting
Exercise an injected TEMPORARY_DISK_BYTES limit with
live staged inputs and growing output.
Verify inclusive boundary acceptance, over-limit
rejection before writing and no double counting.

T7-31 — Missing applicable budget
Independently omit OUTPUT_BYTES, FFMPEG_PROCESS_MS
and other newly applicable budget dimensions.
Reject before unsafe execution.
Preserve the original resource cause and classification.

T7-32 — Accounting separation
Rendering bytes are not charged to EVIDENCE_BYTES.
Rendering subprocess duration uses FFMPEG_PROCESS_MS.
Preserve existing evidence/resource counter contracts.

T7-33 — Physical disk exhaustion
Inject a physical disk-full write error.
Distinguish it from logical budget rejection.
Preserve the original error cause.
Do not claim this injection is real physical disk
exhaustion testing.

### Group E — Execution failure, cancellation and lifecycle

T7-34 — Write failure and short write
Exercise operational write failure and incomplete writes.
Track only actual confirmed bytes.
Reject the artifact, clean up safely and preserve
the primary failure.

T7-35 — Nonzero subprocess exit with partial output
Force a subprocess to emit binary bytes and then fail.
Never return a successful rendering artifact.
Remove owned partial output when safe.

T7-36 — Empty, incomplete or invalid execution result
Reject empty output, incomplete stream delivery or
unsuccessful finalization.
Do not confuse subprocess exit zero with complete
output evidence.
Task 8 full QC remains deferred.

T7-37 — Per-process deadline
Exercise FFMPEG_PROCESS_MS expiry, including appropriate
pre-start and mid-process cases.
Terminate/reap through shared lifecycle mechanisms.
Preserve timeout classification and resource cause.

T7-38 — Shared job deadline and cancellation
Use the continuing Task 6 job deadline.
Exercise expired deadline, cancellation before start
and cancellation during output delivery.
Do not grant a fresh full job duration.

T7-39 — Combined failure and cleanup failure
Independently inject primary rendering/resource failure
plus secondary process/output cleanup failure.
Verify primary category, original chained resource
exception and bounded sanitized cleanup diagnostics.
Report remaining resources honestly.

### Group F — Artifact ownership and regression boundaries

T7-40 — Private temporary output
Verify exclusive owned temporary creation on the
destination filesystem.
Reject unsafe replacement, redirection or aliasing.
Never overwrite or modify the final destination.
Do not change existing user/project directory permissions.

T7-41 — Live rendering-artifact handoff
Verify successful artifact ownership belongs to the
same active preflight context.
Retain native protected source lifetime.
Reject stale or substituted artifact access.
Verify defined cleanup/abandonment behavior.

T7-42 — Real pipe output readability
Verify real FFmpeg binary pipe output can be
independently inspected and decoded.
Compare against independent direct-file fixture evidence
where useful.
Require semantic equivalence; do not impose universal
byte identity across FFmpeg builds.
Verify representative seek/read behavior.

T7-43 — Existing contract regressions
Verify affected shared process, evidence, resource,
staging, preflight, scheduling and trimming contracts.
Preserve the existing process defaults and failure
classifications.
Use focused regression coverage proportional to
actual shared-interface modifications.

T7-44 — Scope and publication exclusion
Verify no public production concatenation activation,
no final destination publication, no Task 8 QC
or Task 9 acceptance implementation, and no changes
outside the approved file allowlist.

Verify all pre-existing decisions and deferred
integration cases remain preserved.

## 11. Independent rational fixture oracles

For exact video rate r and n frames:

Expected clip duration = n / r

Expected video timestamps are the corresponding
exact rational frame-grid positions.

For REQUIRED_AUDIO at 48000 Hz:

Expected decoded clip samples = n * 48000 / r

Select n values for which this expression is an integer.

The following are independent mathematical fixture
expectations, not inferred FFmpeg outcomes:

Rate          Frames A+B     Samples A+B
24000/1001    3+4            6006+8008
24/1          3+4            6000+8000
25/1          3+4            5760+7680
30000/1001    5+10           8008+16016
30/1          3+4            4800+6400
50/1          3+4            2880+3840
60000/1001    5+10           4004+8008
60/1          3+4            2400+3200

Independently calculate:

- Exact cumulative clip boundaries.
- Complete expected frame timestamp sequence.
- Expected final decoded-frame endpoint.
- Expected total audio sample count.
- Expected output endpoint.
- Expected clip ordering.

Use small, deterministic synthetic fixtures.

Verify actual source fixture facts before using them.

For valid fractional nonzero origins, independently
choose a representable common presentation origin
compatible with the source video and audio clocks.

Do not trust container duration as the decoded
presentation duration.

Do not test only frame counts and process exit codes.

If the final approved command cannot meet an exact
expectation, establish the failure and report the
unsupported configuration.

Do not change the oracle to match the observed result.


## Chronology and evidence reconciliation

The original matrix was frozen before command feasibility and production edits.
The first command and output tests failed collection because both modules
were absent. They passed after implementation. The full real-media suite and
some resource/lifecycle assertions followed the first implementation, so
executable test-first coverage was partial. An injected staging test initially
used a coarse cadence grid and was rejected as ambiguous by existing Task 5
validation. The fixture was corrected to its independently known 25 fps
grid with a 1/51200 time base. No accepted behavior was changed.

The test oracles derive time and sample counts from independent fixture facts
and inspect actual raw probe output. The final 9.1 configuration passed
16 adapter cases across all eight candidate rates and both audio modes. Those
cases used A/B/A, 4:3 sample aspect ratio, yuv420p/yuv422p, a 1/8-second origin
on the 24000/1001 case, and verified visual and nonmusical PCM content at clip
boundaries. At 25 fps the two source time bases differed and the final
artifact was seeked and decoded at the A/B boundary. Native tests use real
protected staging; adapter tests use a test-only filesystem adapter.

| IDs | Executable evidence and limitations |
|---|---|
| T7-01–02 | Real adapter rejects copied plan/artifact and stale access. Artifact boundary tests exercise expired and pre-cancelled plans before child/output. Foreign-owner behavior follows the same identity check; no separate dual-live-owner test. |
| T7-03–07 | Command tests check deterministic argv, protected spaced/Unicode paths, explicit nonzero indices and audio scope. Real A/B/A and substituted-path tests exercise owner binding. No caller argv interface. |
| T7-08–11 | Plan retains preflight time bases. Command tests cover missing/unacceptable timing, exact rational and expression bounds. Real fixtures exercise origin 1/8 and different time bases. |
| T7-12–16 | All eight rates in adapter fixture matrix, in both audio modes. Exact frame PTS and final duration, independent contiguous PCM timing/sample counts, decoded color and sample ordering. Native subset pending. |
| T7-17 | Unsupported command timing rejects. No claim for schedules beyond the exact timing guard. |
| T7-18–22 | Independent reference format/codec/topology/pixel/SAR/DAR checks and source tags/chapters absent after re-encode. Command checks conversion disabled and rgb24 rejected. No dedicated adversarial audio remapping fixture. |
| T7-23–24 | Configurations with unverified explicit presentation properties or layout fail closed. Real PCM fixture retains unavailable layout rule. No full matrix of individually varied required presentation metadata. |
| T7-25–32 | Prospective chunk and combined-disk boundary tests, exact and minus-one owned artifact tests using an injected binary writer/child, byte and stderr separation, missing output/process budget, accounting separation. Encoded-media tests check accounted bytes vs file size, but the exact/minus-one limits are exercised with injected output. |
| T7-33–36 | Disk-full cause and short write injection, partial nonzero and empty artifact removal. Existing runner tests cover incomplete consumption. No physical disk exhaustion claim. |
| T7-37–39 | Render-process timeout and owner expiry/cancel tests. Existing lifecycle tests cover in-flight cancellation; direct render-specific mid-delivery cancellation and pre-spawn elapsed process-budget injection remain untested. Resource overrun plus staging cleanup failure preserves dimension and reports redacted residuals. |
| T7-40–42 | Owned output and stale/substitution tests, exact decoded result and representative seek. Genuine Windows volume, ACL and handle protection and affected alias/link cases are pending. |
| T7-43–44 | Affected regression command below. File inventory and code inspection confirm the internal execution boundary and no final publication, Task 8, or Task 9 implementation. |

## Executed verification

Both strict flags were set to 1 and restored in finally for the consolidated
run. Interpreter: .venv-uv/Scripts/python.exe (Python 3.14.3 x64). Media:
FFmpeg and FFprobe 9.1-essentials_build-www.gyan.dev.

    .venv-uv\Scripts\python.exe -B -m pytest -ra -p no:cacheprovider tests/test_media_concat_command.py tests/test_media_concat_execution.py tests/test_media_concat_execution_ffmpeg.py tests/test_media_concat_preflight.py tests/test_media_concat_preflight_ffmpeg.py tests/test_media_concat_schedule.py tests/test_media_process_lifecycle.py tests/test_media_process_streaming.py tests/test_media_resource_contracts.py tests/test_media_evidence_contracts.py tests/test_media_decoded_evidence.py tests/test_media_staging.py tests/test_media_staging_ffmpeg.py tests/test_media_trim_command.py tests/test_media_trim_execution.py -k 'not native and not aliases_and_dangling_destination'

472 collected, 450 passed, 22 deselected, zero failures or skips, 61.23 seconds.
The final follow-up used the three new modules and selection
'numeric_boundaries or cleanup or substituted or (adapter and 25/1)'.
43 collected, five passed, 38 deselected, zero failures or skips, 4.04 seconds.
The follow-up verified the late test additions without repeating unaffected
regressions. No native privilege failures were deliberately repeated.

Targeted Ruff passed on the new files. The changed-scope scan retained 29
existing findings in process.py. Mypy retained eight existing dependency
findings in evidence.py and discovery.py, with no findings in changed files.

Exact deferred selection was verified with pytest --collect-only for the
staging, staging FFmpeg, Task 6 FFmpeg and Task 7 FFmpeg modules using
-k 'native or aliases_and_dangling_destination'. 22 of 103 instances
were selected, covering the 14 staging instances, one protected staging
media instance, five Task 6 native instances and both Task 7 native render
instances. Collection is not native execution. Hosted verification remains
pending for both supported CI environments.

### Exact deferred node IDs

```text
tests/test_media_staging.py::test_aliases_and_dangling_destination
tests/test_media_staging.py::test_native_lock_and_cleanup
tests/test_media_staging.py::test_native_unsafe_root_and_junction
tests/test_media_staging.py::test_native_conflicting_writer
tests/test_media_staging.py::test_missing_native_capability
tests/test_media_staging.py::test_native_isolation_rechecked_before_sensitive_write[False]
tests/test_media_staging.py::test_native_isolation_rechecked_before_sensitive_write[True]
tests/test_media_staging.py::test_native_operational_security_failure
tests/test_media_staging.py::test_native_same_basenames_and_independent_jobs
tests/test_media_staging.py::test_native_ancestor_and_inherited_acl_rejection[parent-delete-child]
tests/test_media_staging.py::test_native_ancestor_and_inherited_acl_rejection[unsafe-inherited-read]
tests/test_media_staging.py::test_native_policy_faults[owner]
tests/test_media_staging.py::test_native_policy_faults[network]
tests/test_media_staging.py::test_native_policy_faults[no-acls]
tests/test_media_staging_ffmpeg.py::test_real_media_reads_under_native_protection
tests/test_media_concat_preflight_ffmpeg.py::test_t6_43_44_protected_preflight[native-video-0]
tests/test_media_concat_preflight_ffmpeg.py::test_t6_43_44_protected_preflight[native-equal-0]
tests/test_media_concat_preflight_ffmpeg.py::test_t6_43_44_protected_preflight[native-equal-5]
tests/test_media_concat_preflight_ffmpeg.py::test_t6_43_44_protected_preflight[native-offset-0]
tests/test_media_concat_preflight_ffmpeg.py::test_t6_43_44_protected_preflight[native-unequal-0]
tests/test_media_concat_execution_ffmpeg.py::test_native_protected_pipe_render[False]
tests/test_media_concat_execution_ffmpeg.py::test_native_protected_pipe_render[True]
```

### Frozen F01 correction oracles

Remove the destination parent after successful preflight. Rendering must
reject before starting a child or allocating output, report PROCESS_FAILED,
and chain the exact FileNotFoundError. The primary message must exclude the
fixture path. Inject an output-allocation ENOSPC and require the existing
StagingDiskFullError with the same cause. Combine the missing-parent failure
with staged-file removal failure and verify the primary remains intact and
residual staged files are reported. An existing competing destination must
retain its bytes and fail as INVALID_ARGUMENT before rendering. T7-02 also
requires a direct render attempt after successful context exit with no new
child or artifact, separately from stale artifact access.

### F01 correction evidence and T7-02 reconciliation

Before production edits, the allocation selection gave three failures and two
passing controls. Missing parent raised raw FileNotFoundError with and without
an injected staging cleanup fault. Injected ENOSPC raised raw OSError. The
competing-destination and exact-limit/closed-context controls passed.
A separate Windows adapter fault simulation showed that an OSError during
volume handle close replaced the prior FileNotFoundError. This simulated the
failure ordering without calling native Windows handles.

T7-02 retains the original wording above. The cancelled and expired
test_render_artifact_boundaries cases already established rejection before
child start or output creation. Prior tests checked stale artifact access,
which did not by itself attempt execution after exit. The exact boundary test
now calls render again after successful context exit and checks rejection,
an unchanged child count and no remaining output. The new assertion passed
before the allocation fix. The original partial executable test-first
chronology is unchanged.

The final focused run used both strict gates and restored their prior values:

    .venv-uv\Scripts\python.exe -B -m pytest -ra -p no:cacheprovider tests/test_media_concat_execution.py tests/test_media_concat_execution_ffmpeg.py -k 'render_artifact_boundaries or t7_33 or f01_volume or (adapter and 25/1)'

42 collected, 17 passed, 25 deselected, zero failures or skips, 8.00 seconds.
Targeted Ruff passed for staging.py and test_media_concat_execution.py.
The adapter media cases use real FFmpeg with test filesystem operations.
No updated native execution was performed. The earlier 450-test sandbox and
owner-reported 22-test native results are historical revision evidence.

Rerun for final native allocation evidence:

    tests/test_media_concat_execution_ffmpeg.py::test_native_protected_pipe_render[False]
    tests/test_media_concat_execution_ffmpeg.py::test_native_protected_pipe_render[True]
