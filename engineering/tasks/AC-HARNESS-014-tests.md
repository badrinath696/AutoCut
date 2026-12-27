# AC-HARNESS-014-I: Frozen independent expectations

## 6. Independent mandatory acceptance matrix

The following 50 acceptance cases are frozen requirements.

Before production implementation, record concrete fixtures,
expected outcomes and independent oracle calculations.

Executable tests must precede their corresponding
production corrections wherever possible.

Do not derive expected results from the implementation
being tested.

Parameterization and reusable fixture helpers are encouraged.

An acceptance case may require multiple assertions or
subcases. Do not equate the number of requirements with
the number of collected pytest tests.

### Group A — Ownership and artifact integrity

T8-01
Valid live preflight and renderer context with an owned,
protected artifact reaches QC.

T8-02
Reject forged, foreign-context, stale or already-consumed
artifact references before publication.

T8-03
Reject missing, empty, unreadable, non-regular or redirected
output artifacts.

T8-04
Reject changed output identity or recorded-size mismatch,
including substitution attempts.

T8-05
Reject unsafe staging ownership or missing required
protection. Verify protection remains held throughout QC.

T8-06
Verify original sources remain unchanged, inspection uses
staged paths only, and repeated occurrences retain their
independent identities.

### Group B — Container, topology and compatibility

T8-07
Valid NUT/FFV1 VIDEO_ONLY and REQUIRE_AUDIO reference
outputs satisfy the approved compatibility checks.

T8-08
Reject wrong, ambiguous or unavailable format identity and
contradictory container header evidence.

T8-09
Reject missing video, multiple video streams and
attached-picture substitution.

T8-10
Reject incorrect audio topology for each audio policy.

T8-11
Reject unexpected subtitle, data, attachment or other
unrequested streams.

T8-12
Reject codec, dimensions, SAR, DAR, pixel format or
required presentation-property mismatch.

T8-13
Reject audio codec, sample rate, channel-count or explicit
layout contradictions. Preserve approved unavailable
disclosures without inventing missing values.

### Group C — Complete decoded evidence and exact timing

T8-14
Valid decoded output has complete evidence and exact
expected output start, frame cadence and cumulative
rational endpoint.

T8-15
Reject missing, invalid or contradictory final-frame
duration and incomplete decoded evidence.

T8-16
Reject duplicate, missing, irregular or incorrect frame
timestamps, including one-tick errors.

T8-17
Reject incorrect frame counts and clip-boundary timestamps
even when metadata duration appears correct.

T8-18
Reject incorrect audio sample count, sample timeline or
effective audio endpoint.

T8-19
Independently verify common-clock A/V mapping. Reject
nonzero relative start, mismatched endpoints and
contradictory packet/frame evidence.

T8-20
Reject corrupt, truncated, malformed or failed decoding
despite successful rendering or plausible metadata.

### Group D — Ordered decoded content identity

T8-21
Verify exact A/B and A/B/A decoded content order using
independent source and output digests.

T8-22
Reject swapped or substituted clips with identical
aggregate durations, dimensions and frame/sample counts.

T8-23
Reject an independently introduced interior video pixel
modification with unchanged timing.

T8-24
Reject a single independently introduced audio-sample
modification with unchanged sample count and timing.

T8-25
Reject a one-sample boundary shift and incorrect
per-occurrence content boundaries.

T8-26
Accept identical canonical PCM under different
packetization while preserving complete timing checks.

T8-27
Verify canonical digest results against independent
hashlib.sha256 calculations over small decoded fixtures.

Cover yuv420p, yuv422p and approved applicable odd geometry.

Reject unauthorized conversion and non-integral slicing.

T8-28
Reject malformed, missing, duplicate, extra, truncated
or wrong-algorithm hash output and unsuccessful hash
subprocess completion.

### Group E — Metadata and chapters

T8-29
Accept independently verified clean structural encoder
metadata with zero chapters and required semantics intact.

T8-30
Reject leaked global metadata.

T8-31
Reject leaked video/audio stream metadata and wrong or
ambiguous stream attribution.

T8-32
Reject chapters, incomplete collection evidence, malformed
or duplicate JSON fields, unexpected metadata and missing
required presentation semantics.

### Group F — Resource limits and deadlines

T8-33
Verify cumulative evidence-byte accounting across preflight,
output inspection and content-hash subprocesses.

Reject exhaustion without resetting accounting.

T8-34
Verify evidence-record count, record-size, applicable queue
and logical memory bounds. Reject oversized evidence.

T8-35
Verify FFprobe and FFmpeg process-time limits use their
correct resource dimensions.

T8-36
Verify original EVIDENCE_JOB_MS continues across stages
without a new evidence deadline.

T8-37
Verify JOB_WALL_MS, cancellation and termination cleanup
behavior before and during QC, including expired-before-
launch cases.

T8-38
Reject missing configuration, logical output/temporary-disk
limit violations and physical disk/operational failures.

Preserve their distinct categories and original causes.

Verify no double-accounting of staged bytes or hash output.

T8-39
Verify shared bounded cleanup timing, primary error
preservation, redacted secondary diagnostics and truthful
reporting of incomplete cleanup.

### Group G — Atomic publication and truthful results

T8-40
Successful QC followed by successful required staging
cleanup produces exactly one verified published destination.

Verify source deletion precedes the publication operation.

T8-41
Reject existing destination files, directories, dangling
symlinks, source aliases and unsafe destination parents.

Preserve existing destination contents.

T8-42
Reject a competing destination created after initial
validation but before atomic publication.

Exercise genuine Windows no-clobber semantics and
applicable POSIX link semantics.

T8-43
Reject unsupported, unsafe or failed same-filesystem
publication. No overwrite, copy or replacement fallback.

T8-44
Exercise cancellation and deadline expiry immediately
before commit and after successful commit.

Verify distinct pre-commit and post-commit outcomes.

T8-45
Exercise post-publication inspection failure, identity
mismatch and destination substitution.

Return a truthful publication state or explicit publication
uncertainty. Never delete competing content.

### Group H — Regression and scope preservation

T8-46
Preserve existing preflight, rendering, staging, process,
evidence and resource contracts.

Task 7 output-size guarantees remain enforced.
No previously accepted timing guard is weakened.

T8-47
Preserve standalone trim and filesystem safety behavior,
including native protection and alias handling.

T8-48
Verify all changed paths are authorized, production
concatenation remains disabled, and no Task 9+, EDL,
AI editing or public capability activation is introduced.

### Group I — Deferred integration cases

INT-T8-01
Execute real protected staged-source inspection, rendering
and QC.

Inject required staged-source cleanup failure.

Assert publication is blocked, primary failure is retained,
safe temporary-output cleanup is attempted and residual
resources are reported.

Exercise native handle and staged-deletion ordering.

INT-T8-02
First prove all required staged-source cleanup succeeded.

Prove atomic publication succeeded.

Inject failure only in a remaining auxiliary cleanup step.

Assert actual published destination and non-empty warnings.

Preserve the successfully published file.

These two cases retain their previously approved IDs.

## 7. Real-media evidence

Use bounded synthetic, deterministic fixtures.

Exercise both VIDEO_ONLY and REQUIRE_AUDIO with:

- At least A/B and A/B/A ordering.
- Approved reference profiles.
- yuv420p and yuv422p.
- Applicable zero and nonzero source timestamp origins.
- Independently known rational frame and sample schedules.
- Independently calculated decoded content oracles.
- Audio repacketization.
- Timing-preserving content corruption.
- Metadata and chapter leakage.
- Native protected source/output reads.

Use actual installed FFmpeg and FFprobe.

Record exact tool versions and relevant fixture-generation
and verification commands.

Freeze expected values before production behavior is used.

Do not infer fixture correctness from encoder options,
command construction or the adapter's own results.

The previous feasibility investigation established promising
Windows 9.1 mechanisms, not complete production acceptance.

Ubuntu FFmpeg 6.1.1 compatibility must be verified through
the existing hosted CI gate after separate publication
authorization.

Do not branch expectations merely on OS or tool version
unless an already approved evidence-driven policy permits it.

Do not skip a mandatory failure, loosen an oracle or add
a silent fallback to obtain green CI.


Fixtures: A/B/A at 25 fps and 48 kHz, three selected video frames and 5760
audio samples per occurrence. Expected boundaries: video 0, 3, 6, 9; audio
0, 5760, 11520, 17280. Output endpoint is 9/25 second. Black/white/black
and +4096/-4096/+4096 PCM are independent content oracles. The known
SHA-256 of ASCII abc is ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad.
Invalid digest shape, field duplication, non-integral boundaries and
no-clobber races independently reject. INT-T8-01 injects staged-input
deletion failure after complete QC. INT-T8-02 injects private directory
deletion failure after all sources are removed and publication succeeds.

## Traceability

Executable chronology is partial. The initial digest/boundary and no-clobber
tests failed collection on absent modules. They passed after implementation.
Most real-media and negative tests followed the first implementation. The
first 5x3 yuv420p fixture failed FFV1 encoder slice initialization. The fixture
was enlarged to 65x49 while preserving odd geometry and independently
calculated raw frame sizes (4835 for yuv420p and 6419 for yuv422p). A synthetic
hash-process fixture needed an escaped newline in its child payload and was
corrected to emit the exact byte with bytes([10]).

| Case | Evidence and limits |
|---|---|
| T8-01 | Real render and QC pass using the disposable filesystem adapter. Native protection remains pending under T8-40. |
| T8-02 | Copied artifact and foreign renderer reject. Reusing the consumed plan and artifact after commit and cleanup rejects. |
| T8-03 | Missing path, non-regular entry, redirection and read denial reject in simulated filesystem faults. An actual zero-length write under the adapter rejects on length. |
| T8-04 | A mismatched open handle and changed length reject. Prior Task 7 tests reject substitution while sealing. T8-45 covers same-size substitution at commit. |
| T8-05 | Missing source and render protection reject. The unaffected native integration and race cases passed their write-exclusion checks. The T8-40 success control needs its native rerun. |
| T8-06 | Original checksums remain unchanged. Actual hash invocations use only distinct staged occurrences and the protected output, in exact A/B and A/B/A order. |
| T8-07 | Real NUT/FFV1 VIDEO_ONLY and NUT/FFV1/PCM REQUIRE_AUDIO outputs pass QC. |
| T8-08 | Wrong, ambiguous and absent formats reject in simulated probe output. A same-size EBML header mutation to the actual render rejects before metadata inspection. |
| T8-09 | Missing, multiple and attached-picture video reject in simulated probe output. |
| T8-10 | Missing required audio and extraneous VIDEO_ONLY audio reject in simulated probe output. |
| T8-11 | Subtitle, data, attachment and unrecognized stream kinds reject in simulated probe output. |
| T8-12 | Wrong codec, dimensions, SAR, DAR and pixel format reject. Existing compatibility tests cover other presentation policies and the new QC collections reject missing DAR. |
| T8-13 | Wrong codec, rate, channel count and contradictory layout reject. Real PCM passes with unavailable layout preserved. |
| T8-14 | Independent FFprobe observations verify the exact zero origin, frame ticks, endpoint and PCM continuity. |
| T8-15 | Missing, zero and contradictory final duration and incomplete decoded evidence reject through the actual QC validators with simulated probe observations. |
| T8-16 | Duplicate PTS and one-tick grid errors reject in QC. Existing decoder tests cover missing and irregular timestamps. |
| T8-17 | Five correctly spaced frames fail the six-frame contract. Wrong clip-boundary ticks reject while the metadata fixture is unchanged. |
| T8-18 | One sample too few, a one-sample gap and a shifted effective interval reject. |
| T8-19 | The real control reconciles packet and decoded clocks. Simulated coherent nonzero audio start and contradictory packet start/end anchors reject. |
| T8-20 | A same-size corrupt file rejects in real FFprobe after successful rendering. Simulated incomplete decoding rejects after valid metadata. Existing decoder cases cover truncation and malformed records. |
| T8-21 | Real A/B and A/B/A pass; production hash slice arguments and independent small raw SHA-256 oracles are checked. |
| T8-22 | Same-timing swapped content binding rejects before commit. Independent raw fixtures confirm different digests at identical size and count. |
| T8-23 | An independent one-bit luma mutation survives lossless re-encoding; unchanged timing is verified by FFprobe and the altered render rejects in QC. |
| T8-24 | Changing one independently selected signed sample preserves count and timing; the altered render rejects in QC. |
| T8-25 | Exchanging the two samples on either side of the exact boundary preserves count and timing but rejects in QC. Nonintegral slicing rejects separately. |
| T8-26 | Real independently remuxed PCM with different packet grouping passes complete QC, including exact timing and decoded content. |
| T8-27 | Raw hashlib oracles cover PCM and odd 65x49 yuv420p/yuv422p. FFmpeg rejects unauthorized forced conversion and the slice validator rejects nonintegral boundaries. |
| T8-28 | Missing, malformed, extra, duplicate, truncated and wrong-algorithm digests reject. A real child prints a complete digest then exits 7; the invocation rejects. |
| T8-29 | Real FFprobe independently confirms clean structural metadata and no source title or chapters with required presentation intact. |
| T8-30 | Simulated leaked global metadata rejects. |
| T8-31 | Simulated leaked video/audio tags and duplicate stream attribution reject. Existing frame and packet tests reject incorrect stream identity. |
| T8-32 | Incomplete/malformed/duplicate JSON, leaked metadata, chapters and missing mandatory DAR reject in simulated probe output. |
| T8-33 | Actual QC retains preflight evidence bytes and increases the same counter for inspection and hashes. A separate bounded child rejects cumulative exhaustion. |
| T8-34 | Logical record count, size and memory bounds reject oversized inputs. A real hash child stays within a one-record queue budget and observes one queued record; shared streaming tests verify bounded delivery. |
| T8-35 | Real children time out under the selected FFprobe or FFmpeg cap with the alternate cap longer. Successful hash execution meters FFmpeg time only. |
| T8-36 | QC retains the live preflight EvidenceJob. Its already-expired original deadline prevents metadata launch. |
| T8-37 | Real bounded children exercise wall expiry and cancellation both before launch and while running. Running children are reaped. The real adapter verifies pre/post commit outcomes. |
| T8-38 | Real QC leaves output charges and staged-disk peak unchanged. Prior render tests cover missing budgets and logical limits. Injected publication ENOSPC now uses the existing disk-full type; ordinary filesystem faults retain their operational category and original cause. |
| T8-39 | Required source deletion failed before publish, with cause retained, secondary notes redacted and residuals reported. Mandatory and fallback cleanup share the same time origin. Native INT-T8-01 passed on the owner-tested revision. |
| T8-40 | Real render and QC publish one verified destination after source removal using the adapter. Native-protected success remains pending. |
| T8-41 | Existing staging/filesystem tests cover existing file/directory, dangling symlink and alias rejection. A replaced parent after cleanup blocks publication. The native hard-link and junction cases passed on the owner-tested revision. |
| T8-42 | Real Windows rename rejects late destination creation in the adapter fixture. The protected Windows race passed on the owner-tested revision. The same test exercises os.link on POSIX when run there; genuine POSIX execution remains a hosted item. |
| T8-43 | Injected EXDEV and EACCES on both branches retain the original failure, attempt exactly one operation and do not fall back. |
| T8-44 | Cancellation and timeout immediately before commit block publication; after successful commit they warn and preserve output. |
| T8-45 | Destination inspection denial and actual same-size replacement after commit yield uncertainty. Replacement bytes are preserved. |
| T8-46 | Historical 666-test affected regression plus focused continuation tests. Task 7 size and timing guards remain in place. |
| T8-47 | Historical affected trim/filesystem selection plus the unaffected native protection and alias passes from the owner-tested revision. |
| T8-48 | Exact ten-file inventory, empty index, disabled production concatenation and preserved scope. |
| INT-T8-01 | Real inspection/render/QC plus injected required deletion failure. Original cause, safe output removal, redacted cleanup notes and truthful residuals verified. The native protected case passed on the owner-tested revision. |
| INT-T8-02 | All sources removed before real atomic commit, then injected auxiliary-only deletion failure. Result identifies the verified destination with warnings and preserves its contents. The native protected case passed on the owner-tested revision. |

## Local execution results

Python 3.14.3, pytest 9.2.0, FFmpeg and FFprobe
9.1-essentials_build-www.gyan.dev. Both
AUTOCUT_REQUIRE_MEDIA_TOOLS and AUTOCUT_REQUIRE_SYMLINKS were set to 1
in subprocess-local environments for the test runs.

```powershell
$files = @(
 'tests/test_media_concat_quality_control.py',
 'tests/test_media_concat_quality_control_ffmpeg.py',
 'tests/test_media_concat_service.py',
 'tests/test_media_concat_command.py',
 'tests/test_media_concat_execution.py',
 'tests/test_media_concat_execution_ffmpeg.py',
 'tests/test_media_concat_preflight.py',
 'tests/test_media_concat_preflight_ffmpeg.py',
 'tests/test_media_concat_schedule.py',
 'tests/test_media_concat_validation.py',
 'tests/test_media_concat_validation_ffmpeg.py',
 'tests/test_media_process_lifecycle.py',
 'tests/test_media_process_streaming.py',
 'tests/test_media_resource_contracts.py',
 'tests/test_media_evidence_contracts.py',
 'tests/test_media_decoded_evidence.py',
 'tests/test_media_decoded_evidence_ffmpeg.py',
 'tests/test_media_staging.py',
 'tests/test_media_staging_ffmpeg.py',
 'tests/test_media_filesystem.py',
 'tests/test_media_trim_execution.py',
 'tests/test_media_trim_service.py'
)
.\.venv-uv\Scripts\python.exe -B -m pytest -ra -p no:cacheprovider @files -k 'not native and not aliases_and_dangling_destination and not real_hard_link_alias and not real_junction_alias and not hardlink_lifetime and not (publication_conflicts_preserve_entries and hardlink)'
.\.venv-uv\Scripts\python.exe -B -m pytest -ra -p no:cacheprovider tests/test_media_concat_quality_control.py tests/test_media_process_streaming.py
.\.venv-uv\Scripts\python.exe -B -m pytest -ra -p no:cacheprovider tests/test_media_concat_quality_control_ffmpeg.py -k 'forged or corrupt'
```

The consolidated selection passed 666 tests, with 30 deselected and zero
skipped, in 200.83 seconds. The type annotation in process.py was corrected
after that process had loaded the module. The second command passed 33 tests
with the correction. The last command passed both added real-media negative
tests. An initial run of those two expected a parser error for a corrupted
render. The observed rejection was FFprobe exit code 1. The final test pins
the structured process error and asserts no destination or staged residue.

The owner-controlled native selection is the complement across staging,
staging FFmpeg, preflight FFmpeg, execution FFmpeg, QC FFmpeg and filesystem.
Collection selected 30 cases: 22 previously deferred staging/preflight/render
cases, T8-40, T8-42, INT-T8-01, INT-T8-02, and four native filesystem cases
covering hard links, junctions and no-clobber publication. Collection is not
actual native execution. No native cases were marked as passed.

The exact real-media argument construction for 64x48 sources is in
tests/test_media_concat_execution_ffmpeg.py (`_fixture`, `_inspect`), as
called by tests/test_media_concat_quality_control_ffmpeg.py. Source fixtures
are 25 fps, three frames, and 5,760 samples per audio occurrence at 48 kHz.
The independent FFprobe command is
`ffprobe -v error -show_format -show_streams -show_frames -show_chapters -of json FILE`.
It observed source origins of 0 and 1/8 s, and exact zero-based output frame
ticks with 6 frames and, where requested, 11,520 samples for A/B, or 9 frames
and 17,280 samples for A/B/A. Decoded A/V endpoints were 6/25 and 9/25 s.
Outputs contained no source title or chapter. Other real-media invocations
in that test module construct raw-video and PCM hash oracles, including
one changed pixel, one changed sample, and different PCM packet boundaries.

Ruff passed for the five new Python files. The shared process module has
29 pre-existing Ruff findings. Targeted mypy found eight diagnostics from
existing evidence.py and discovery.py and none in the eight explicitly
checked Task 8 and shared Python files after the annotation correction.
`git diff --check` passed at the initial checkpoint.

## Acceptance-evidence continuation

The matrix above now includes the continuation evidence. The original frozen
requirements and historical 666-test result are unchanged. The follow-up
assertions were written after the initial implementation. Two failing tests
preceded their production corrections:

- The missing-render-handle fixture reproduced an internal AssertionError in
  Renderer.protected_path. The QC entry point now validates the owned render's
  role, session membership and protection state before requesting its path.
- The ENOSPC fixture reproduced a generic process error on both publication
  branches. Publication now raises the existing StagingDiskFullError with the
  original exception as its cause. EXDEV and EACCES controls retain the
  ordinary process category and cause.

Early synthetic timing-fixture runs needed a finite record-size cap, the
reference video's 1/51200 time base, and explicitly established effective
audio start evidence. Those fixture corrections supplied the intended input
facts to QC. A hash-counter assertion initially shadowed the resource
dimension import and was corrected before the final run.

Both strict flags were set to 1 for the continuation runs. Commands used the
existing interpreter:

```powershell
.\.venv-uv\Scripts\python.exe -B -m pytest -ra -p no:cacheprovider tests/test_media_concat_quality_control.py tests/test_media_concat_service.py tests/test_media_concat_quality_control_ffmpeg.py -k 'not native' --tb=short
.\.venv-uv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider tests/test_media_concat_quality_control_ffmpeg.py -k foreign --tb=short
```

The first command passed 106 tests in 60.55 s, with four native Task 8
instances deselected and zero skips. After the foreign-context fixture was
strengthened to use a separately constructed Preflight, that case passed in
3.90 s. The historical broad regression was not rerun. Ruff passed for the
five continuation Python files. Targeted mypy reported the same eight
diagnostics in unchanged evidence.py and discovery.py.

The content mutation tests use actual FFmpeg and FFprobe with simulated
staging operations. The separate encoder fixture decodes the render to raw
video or PCM, modifies one luma byte, one signed sample, the two samples next
to the plan boundary, or only packet grouping, and independently re-encodes
or remuxes it. FFprobe establishes the same six video frames and 11,520
samples on the same 6/25 s interval before production QC consumes the
alternate render. The test adjusts the simulated producer's artifact length
to the exact alternate file size. Resource assertions use the unmodified
render controls. Timing and malformed-metadata fault matrices inject probe
observations and are simulated contract evidence.

Final native collection across the six deferred suites selected 30 of 150
instances, with 120 deselected. The native set still consists of the 22
previously deferred protected staging/preflight/render instances, four
filesystem safety instances, and T8-40, T8-42, INT-T8-01 and INT-T8-02.
The latter four exercise actual protected source and output access, source
handle release/deletion ordering, Windows no-clobber publication, and
residual-resource reporting under injected deletion faults. Collection does
not establish their results. Genuine POSIX link semantics remain a hosted
verification item. Windows tests exercise actual Windows rename and
simulated link-branch errors.

## Bounded T8-40 correction

The owner ran the 30 selected native cases on Python 3.14.3 with both
strict flags enabled. The retained JUnit report at
`%LOCALAPPDATA%\autocut-t8-native-9a02640074f84c8aaaed894ce5ac23bf\results.xml`
has SHA-256
`0FBB78A7EFF8DFFBAB48FFC334823FFA83F53758AB1F8979D61891F414ACA07C`.
Inspection confirmed 29 passed, one failure, zero errors and zero skips.
INT-T8-01, INT-T8-02 and T8-42 passed. The owner reported that all ten
hashes matched before and after the run and no native fixture directories
or matching processes remained.

Only T8-40 stacked the `ok` occurrence tracer and native write-protection
wrapper. Both closures captured the same `verify` local. Registering the
native wrapper rebound that local to the occurrence tracer, so the tracer
called itself before reaching production QC. A bounded sandbox probe
compiled the two actual wrapper definitions with simulated write denials
and reproduced the RecursionError before the edit. The tracer now captures
the original callback under `verify_without_trace`. The same probe
confirmed the write checks bracketed one original verification call and the
tracer ran once. The real native assertions and production code are intact.

With both strict flags enabled, the two existing real-media `ok` adapter
cases passed in 8.12 s. Their adapter filesystem does not establish native
protection. The 29 native passes remain historical results for unaffected
cases. The only affected native case to rerun is
`tests/test_media_concat_quality_control_ffmpeg.py::test_native_qc_publication[T8-40]`.
The original partial executable test-first chronology remains as recorded
above.

## T8-D08 frozen expectations

The following expectations and executable assertions were prepared before
editing the production inspector.

| Case | Expected result |
|---|---|
| D08-01 | The command explicitly requests programs and preserves the existing probe arguments and requested fields. |
| D08-02 | A valid report with exactly streams, format, chapters and an empty programs list is accepted. |
| D08-03 | A three-collection report missing programs is rejected. |
| D08-04 | JSON null programs is rejected. |
| D08-05 | Object, empty string, zero and false programs are rejected, including these false-valued non-list types. |
| D08-06 | A non-empty programs list with a program metadata object is rejected. |
| D08-07 | An extra top-level collection is rejected even with all four required collections present. |
| D08-08 | A duplicate programs key or nested stream index is rejected as malformed metadata. |
| D08-09 | Missing or malformed streams, format or chapters still reject with an otherwise correct programs collection. |
| D08-10 | Existing chapter, tag, identity, compatibility and malformed-evidence rejection cases still apply. |
| D08-11 | The same tracker and original evidence deadline drive the read; an expired job cannot spawn. The empty programs list contributes bytes and zero program records. |
| D08-12 | A finite child emits the complete payload. Exact cumulative byte, record-size and record-count caps pass; a deficit of one unit fails in each corresponding dimension. |

The pre-fix focused run produced four failures and four passes. It reproduced
the missing command option, erroneous acceptance without programs, rejection
of the correct four-collection report, and rejection before the intended
record-count budget check.

The owner-provided hosted baseline is run 52147992094. Its Windows job
161252057353 passed 1,186 tests on FFmpeg/FFprobe 9.1. Ubuntu job
161252057629 passed 1,144, failed 17 at metadata collection validation, and
skipped 25 Windows-only cases on FFmpeg/FFprobe 6.1.1-3ubuntu5. Those
results and the earlier native runs are historical. The D08 revision still
requires native and hosted verification.

Strict sandbox collection of the native QC module selected exactly
`test_native_qc_publication[T8-40]`,
`test_native_qc_publication[INT-T8-01]`,
`test_native_qc_publication[INT-T8-02]` and
`test_native_qc_publication[T8-42]`. Each invokes production QC before
its publication or cleanup outcome. Earlier native tests for staging,
preflight, rendering and filesystem safety do not call the output
inspector. The four selected cases were collected only in the sandbox.

The consolidated Windows sandbox command below used Python 3.14.3,
pytest 9.2.0 and FFmpeg/FFprobe 9.1, with both strict capability flags set
and restored afterwards. It passed 125 tests in 162.63 s, with four native
cases deselected and zero skips. It exercised the four-collection query
through the actual installed FFprobe in the existing real-media workflow.

```powershell
.\.venv-uv\Scripts\python.exe -B -m pytest -ra -p no:cacheprovider tests/test_media_concat_quality_control.py tests/test_media_concat_quality_control_ffmpeg.py tests/test_media_concat_service.py -k 'not native' --tb=short
```

Targeted Ruff and Git whitespace checks passed. Targeted mypy reported
the same eight pre-existing diagnostics in evidence.py and discovery.py.
All 50 original cases and the partial original executable test-first
chronology are preserved. The D08 assertions preceded the production edit.
