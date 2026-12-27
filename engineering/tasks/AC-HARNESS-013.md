# AC-HARNESS-013-I: Bounded concatenation execution

Baseline: 109c24c565c3d1de63224c6c5d606b6c6b1b1961.
Branch: codex/ac-harness-013i-concat-execution.

## 5. Objective

Implement the internal rendering stage that consumes an
authentic, validated Task 6 plan and produces a private,
bounded, context-owned temporary rendering artifact.

Implement:

- Deterministic FFmpeg argument construction.
- Explicit source stream and output mapping.
- Fixed REENCODE concat-filter execution.
- Exact rational timestamp handling.
- Strict output-byte enforcement.
- Combined temporary-disk accounting.
- Shared subprocess lifecycle integration.
- Private temporary output ownership.
- Structured execution failures.
- Internal artifact handoff suitable for future Task 8 QC.

Task 7 must not publish final output.

Successful execution is not equivalent to complete output
QC, production concatenation readiness or release approval.

## 6. Approved consolidated decisions

### T7-D01 — Strict logical output-size enforcement

Use:

-f nut pipe:1

Stream encoded binary stdout into a parent-controlled,
private temporary output file.

Before each file write, calculate:

prospective_output_bytes =
    successfully_written_bytes + incoming_chunk_length

Reject the write if prospective_output_bytes exceeds
the configured OUTPUT_BYTES limit.

Requirements:

- Exact-limit acceptance.
- Zero logical file-size overshoot.
- No partial consumption of rejected chunks.
- No buffering of the entire output in memory.
- Bounded binary chunks and bounded queueing.
- Separate stderr collection.
- No text decoding or newline conversion of binary media.
- Correct handling of short writes and write failures.
- Verify actual completed file length against accounted bytes.
- Reject empty or incomplete execution artifacts.

Do not use any of the following as substitutes for the
strict write-time mechanism:

- FFmpeg -fs.
- Periodic output-file polling.
- Post-execution size checks alone.
- Administrative filesystem quotas.

A final file-size check is supplementary verification,
not the primary enforcement mechanism.

Distinguish logical file bytes from physical filesystem
allocation and physical disk capacity.

Do not claim strict physical NTFS allocation enforcement.

### T7-D02 — Resource ownership and accounting

Reuse the existing job-owned ResourceBudgetTracker.

Require explicitly configured finite applicable limits.

Use FFMPEG_PROCESS_MS for the rendering subprocess.

Do not charge rendered output against EVIDENCE_BYTES.

Preserve the existing distinction between cumulative,
individual-value and peak resource dimensions.

OUTPUT_BYTES is not currently a cumulative dimension.

Use the existing check_value contract with the
prospective output-file length.

Do not simply replace consume(EVIDENCE_BYTES, chunk_size)
with consume(OUTPUT_BYTES, chunk_size).

Before every write, also enforce:

live_staged_bytes
+ other applicable live temporary artifacts
+ prospective_output_bytes

against TEMPORARY_DISK_BYTES.

Use the existing peak-accounting contract.

Do not double-count staged bytes.

Do not use historical peak usage as though it were
current live usage without establishing equivalence.

Preserve distinctions between:

- Missing resource configuration.
- Logical output-size breach.
- Logical temporary-disk breach.
- Physical disk exhaustion.
- Short write or operational I/O failure.
- Timeout.
- Cancellation.
- Cleanup failure.

Preserve original resource exception identity and chaining.

Do not invent production numeric resource limits.

Use injected finite engineering test budgets.

### T7-D03 — Authentic live execution context

The renderer must consume only the genuine plan owned
by its active Task 6 preflight context.

Verify:

- Plan identity.
- Internal context ownership.
- Active protected staged-source session.
- Ordered occurrence-to-path binding.
- Correct selected video and audio stream indices.
- Shared tracker and applicable deadlines.
- Existing cancellation state.

Reject:

- Fabricated or substituted plans.
- Plans from another preflight context.
- Expired or closed contexts.
- Substituted source paths.
- Arbitrary caller-provided FFmpeg arguments.

The current Task 6 Plan does not retain individual
selected-stream time bases needed by the proposed
timestamp construction algorithm.

Authorize the smallest immutable plan extension needed
to retain independently verified source timing facts.

An equivalent exact mapping approach is acceptable only
if independently demonstrated without weakening the
approved timing contract.

Never reconstruct missing authoritative facts from
nominal frame rate, container duration or caller defaults.

Preserve independent repeated source occurrences.

Maintain staged-source protection throughout rendering
and the eventual Task 8 output QC.

Do not prematurely release native protected handles.

### T7-D04 — Exact timestamp configuration

Preserve all approved Task 5 and Task 6 timing semantics.

Use exact Fraction/integer arithmetic for authoritative
timing calculations.

Preserve the validated common input origin explicitly.

Use -copyts and subtract the validated source origin
exactly once.

Do not add an independent timestamp reset that could
shift the video or audio timeline a second time.

Construct an exact intermediate filter time base capable
of representing applicable source timestamps and
the validated presentation origin.

For audio, account for the sample clock as applicable.

Check FFmpeg rational-component and integer representability
limits before command execution.

Guard applicable setpts/asetpts expression values against
loss of exact integer precision, including relevant
start and end bounds.

Use the established exact arithmetic patterns from the
existing trim command builder where applicable.

Preserve:

- Clip-local presentation start at zero.
- One shared origin for selected audio and video.
- Exact cumulative clip placement.
- Exact accepted frame cadence.
- No implicit A/V padding or truncation.
- No frame duplication or dropping.
- No implicit resampling.

Use explicit post-concat video time-base handling and
passthrough synchronization.

Initial candidate:

post-concat settb=expr=<1/rate>
-enc_time_base:v:0 filter
-fps_mode:v:0 passthrough

The selected final configuration must be independently
verified on the actual tool build.

Do not silently substitute alternative encoder timing
settings merely to obtain passing tests.

The eight previously approved validation candidates are:

24000/1001
24/1
25/1
30000/1001
30/1
50/1
60000/1001
60/1

They are not automatically proven rendering-supported.

The final real-media verification must establish the
supported engineering rendering subset.

Do not introduce arbitrary timestamp tolerances.

If an otherwise accepted input cannot be represented
exactly by the approved rendering configuration,
fail closed and report the limitation.

### T7-D05 — Explicit reference encoding

Preserve the initial engineering reference profile:

- Container: NUT.
- Video encoder: FFV1.
- Explicit FFV1 level 3 candidate.
- Initial pixel-format allowlist:
  yuv420p and yuv422p.
- Optional audio encoder: PCM s16le.
- Audio sample rate: 48000 Hz.
- Explicit compatible dimensions and aspect ratios.
- Independently verified compatible stream properties.

Do not infer that every combination within the
candidate set is automatically supported.

Verify the selected combinations using actual encoded
and independently decoded output.

Support:

VIDEO_ONLY:
- Explicitly omit all audio outputs.
- Do not synthesize audio.

REQUIRE_AUDIO:
- Require the selected compatible audio stream.
- Preserve exact independently established sample timing.
- Respect T6-D12's channel-count and layout policy.

Preserve the explicitly unavailable layout exception
for single-channel PCM reference inputs.

Do not manufacture an observed mono layout.

Reject unverified multichannel layout semantics.

Do not broaden to MP4, H.264, AAC or a commercial
production export support matrix.

### T7-D06 — Metadata and transformation policy

Preserve T5-D09 and T6-D11 through T6-D13.

Use explicitly scoped metadata and chapter policies,
including:

-map_metadata -1
-map_chapters -1

Do not automatically inherit arbitrary source metadata.

Permit necessary structural and encoder-generated
metadata according to the approved contract.

Do not silently discard required presentation semantics.

Preserve distinctions between:

- Observed presentation properties.
- Explicitly unavailable properties.
- Contradictory or malformed properties.

Task 6 does not universally reject explicit nonzero
rotation.

Do not assume that it does.

Reject configurations whose required rotation, color,
field-order or other presentation semantics cannot be
preserved by the approved rendering configuration.

Use -noautorotate as an appropriate explicitly scoped
input option.

Use fail-closed format-selection controls.

Investigate and verify:

- Explicit supported pixel-format allowlist.
- +pixel-format selection.
- Disabling automatic conversion filters.

For example:

-pix_fmt +yuv420p

Do not silently convert rgb24 to bgr0.

Do not permit implicit scaling, pixel-format conversion,
rotation, audio resampling, downmixing, channel remapping
or cadence transformations.

Correct filter negotiation must not be confused with
proof that required source presentation metadata was
preserved.

Do not weaken existing strict validators.

### T7-D07 — Shared execution lifecycle

Extend existing shared process infrastructure minimally.

Do not create an independent duplicate process manager.

The existing incremental process runner is currently
oriented toward FFprobe evidence processing.

Provide an explicitly bounded rendering-output mode
or equivalent narrowly scoped integration.

Preserve existing FFprobe defaults and behavior.

Preserve:

- Argument-array execution with shell=False.
- Bounded binary reading.
- Bounded stderr collection.
- Existing child termination and reaping.
- Prompt cancellation checks.
- FFMPEG_PROCESS_MS.
- Continuing JOB_WALL_MS.
- TERMINATION_GRACE_MS.
- Shared CLEANUP_DEADLINE_MS.
- Existing primary-error preservation.
- Sanitized, bounded secondary cleanup diagnostics.

Do not allow a blocking writer or callback to silently
disable deadline/cancellation enforcement.

Verify the ownership and limitations of synchronous
file writes.

If a hard lifecycle guarantee is unavailable under the
approved mechanism, disclose the limitation and do not
claim that guarantee.

Use -xerror where applicable.

A subprocess that emits partial output and then exits
nonzero must fail.

Never retain that partial output as a successful artifact.

Do not retry with weaker rendering settings.

### T7-D08 — Private execution artifact handoff

Create an exclusive, private temporary NUT output on
the destination filesystem.

Reuse existing safety principles and applicable trusted
filesystem mechanisms.

Reject unsafe path replacement, redirection, aliasing
or unverifiable private-output ownership.

Never automatically modify existing user/project
directory permissions.

Do not overwrite an existing destination.

The final destination must remain untouched.

On successful execution, return a typed internal
rendering artifact bound to the same live job context.

The artifact must retain sufficient information for
future independent Task 8 QC, including:

- Owned temporary file identity/path.
- Verified written-byte count.
- Successful execution result.
- Bounded sanitized diagnostics.
- Relevant validated plan/context binding.
- Applicable expected output timing information.

Prevent use of a stale or substituted execution artifact.

Preserve temporary-file ownership through explicit
context-managed cleanup and future Task 8 handoff.

On failure:

- Terminate and reap subprocesses where possible.
- Close owned output resources.
- Remove owned partial temporary output safely.
- Preserve the primary error.
- Attach bounded secondary cleanup diagnostics.
- Report uncertain cleanup truthfully.

Do not implement complete output QC or publication.

## 7. Established feasibility evidence

Reuse Antigravity's Task 7 feasibility investigation.

Its Windows probes reported:

- FFmpeg -fs overshoot.
- Periodic file-size polling overshoot.
- Successful zero-overshoot bounded binary writing.
- Readable NUT pipe output.
- Pipe/direct-file byte identity in three tested cases.
- Successful exact-limit and minus-one boundary cases.
- Bounded write failure and partial-output failure probes.
- Eight candidate rates passing revised timing fixtures.
- A microsecond time-base configuration failing six rates.
- Metadata/chapter inheritance unless explicitly disabled.
- Silent rgb24-to-bgr0 conversion.
- Unavailable presentation metadata in NUT/FFV1.
- Missing stereo layout evidence.
- Nonzero FFmpeg exit after partially emitting output.

Do not repeat the rejected -fs and polling investigations.

Treat these as feasibility evidence, not verification of
the new production integration.

Do not claim that all eight rates were independently
tested with every final pipe/encoder option combination.

Hosted Ubuntu execution remains a mandatory later gate.

## 8. Exact file allowlist

New production files:

app/media_tools/concatenation/command.py
app/media_tools/concatenation/execution.py

New test files:

tests/test_media_concat_command.py
tests/test_media_concat_execution.py
tests/test_media_concat_execution_ffmpeg.py

New engineering records:

engineering/tasks/AC-HARNESS-013.md
engineering/tasks/AC-HARNESS-013-tests.md

Conditionally permitted existing files:

app/media_tools/concatenation/models.py
app/media_tools/concatenation/preflight.py
app/media_tools/staging.py
app/media_tools/process.py

Existing focused regression test modules may be modified
only when necessary to verify an authorized shared-interface
extension, within these paths:

tests/test_media_concat_preflight.py
tests/test_media_concat_preflight_ffmpeg.py
tests/test_media_process_streaming.py
tests/test_media_process_lifecycle.py
tests/test_media_staging.py

Justify each conditional modification.

Prefer adding focused new tests over changing existing
expectations.

Do not change existing accepted test outcomes.

Do not modify:

- app/media_tools/resources.py
- app/media_tools/concat_validation.py
- app/media_tools/decoded_evidence.py
- app/media_tools/trim/*
- Dependency manifests or lockfiles.
- CI workflows.
- General architecture or roadmap documentation.
- Application name.

If a genuinely necessary change falls outside the
allowlist, stop and request owner approval.


## Implementation and limitations

- D01/D02: The renderer writes binary NUT pipe chunks through a prospective
  OUTPUT_BYTES check and a combined TEMPORARY_DISK_BYTES peak check. The staged
  byte total is current live allocation from StagingSession, without replaying
  its cumulative charges. File length is checked on the owned handle before
  and after switching to read protection. Only bytes confirmed by the write
  are treated as written. Resource checks preserve their original exception.
- D03/D04: Task 6 retains selected-stream time bases in Clip. Protected paths
  are revalidated against the existing owned handles and ordered paths. The
  command subtracts the common origin once, uses a rational filter tick and
  rejects unrepresentable bounds. The microsecond concat filter erases some
  fractional precision before the output clock snaps back to the verified
  grids. The guard reserves three microseconds per occurrence for rescaling,
  interval estimation and boundary accumulation, and rejects if that bound
  can reach half an output tick. This restricts the engineering subset rather
  than claiming exact support for arbitrarily long schedules.
- D05/D06: Use FFV1 level 3, NUT, passthrough sync, disabled automatic
  conversion and scoped mappings. Pixel formats are yuv420p/yuv422p. The
  verified audio configuration is single-channel PCM at 48 kHz with unavailable
  layout. Required explicit layout and presentation-metadata preservation
  are not established and the command rejects them. Explicit zero rotation
  remains distinct from absent rotation. No output chapters or arbitrary
  tags were inherited by the tested combinations.
- D07: Process rendering mode retains the existing binary reader, bounded
  queue, stderr tail, cancellation and cleanup. It uses FFMPEG_PROCESS_MS
  without consuming EVIDENCE_BYTES. Writes are synchronous. The owner checks
  cancellation and clocks around them, but cannot preempt a blocked Windows
  WriteFile. OS operations and cleanup are bounded at call boundaries.
- D08: The owner creates an exclusive output inside its pinned private job
  directory, verifies the destination-volume GUID and protects the sealed
  handle through handoff. The rendering artifact is identity checked and
  carries the original plan, exact schedule, confirmed bytes and bounded
  diagnostic summary. Failures invalidate and clean the owning job. Task 8
  QC and publication are out of scope. The final destination is never written.

The four existing-file changes retain timing (models/preflight), revalidate
protected occurrence handles (preflight), add explicitly scoped rendering mode
(process), and reuse pinned private Windows ownership for the output (staging).
Native Task 7 integration and affected security regression evidence are pending.

## Final bounded allocation correction

F01: a destination parent lost after preflight previously raised a raw
FileNotFoundError from output allocation. Allocation filesystem failures now
use PROCESS_FAILED with the original cause. ENOSPC and Windows disk-full
errors use the existing StagingDiskFullError subtype. The primary message
does not include the destination path. Validation errors for existing or
unsafe destinations retain their category. The volume check attempts both
handle releases and preserves the primary exception if release also fails.
It attaches a bounded diagnostic which reports release uncertainty without
exposing the underlying path. The existing renderer still invalidates the job
and invokes bounded staging cleanup after allocation failure.

This correction does not change frame timing, output-byte limits, or native
ACL policy. The historical 450 sandbox passes and owner-reported 22 native
passes apply to the earlier artifact revision. Both native protected pipe
render cases need a focused rerun for the revised allocation path.
