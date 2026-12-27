# AC-HARNESS-012-I: preflight and scheduling

Status: in progress. Owner-authorized baseline 361b8b11fd3bdd8c03c7a43549540be424a4f159.

## 6. Approved Task 6 decision register

T6-D01 — Strict typed and immutable contracts

Use typed request models and deeply immutable execution-plan
data.

Require explicit source paths, destination, stream selection,
audio policy and output configuration.

Reject:

- Missing mandatory fields.
- Invalid or coercible-but-incorrect types.
- Boolean stream indices.
- Unsupported request fields.
- Unsupported normalization profiles.
- Arbitrary FFmpeg command text.
- Unsupported execution strategies.

Preserve ordered source occurrences.

Require at least two sources.

A validated plan must not be constructed from arbitrary
unverified caller-supplied evidence.

A preflight result must not claim a completed render.

T6-D02 — Trusted live job and staged-source binding

Use one internally owned job context and protected
staging lifecycle.

Bind source evidence to:

- The owning job.
- The ordered source occurrence.
- The protected staged path.
- Verified staged-file identity and digest.
- Selected stream identities.
- Applicable presentation timeline.

Preserve repeated source occurrences independently.

A, B, A remains three ordered staged occurrences.

Do not deduplicate or cache occurrences.

Reject stale, cross-job, substituted or mismatched evidence.

Do not consider a filename, digest, caller boolean or public
identifier alone sufficient proof of live ownership.

Execution-plan data must be immutable.

The live job owner must enforce use-time validity.

A plan may not escape its staging context as an apparently
usable rendering capability.

Do not expose protected staged paths as a public long-lived
rendering contract.

Verify that all operational media-content inspection after
staging uses protected staged paths.

T6-D03 — Concatenation-specific stream selection

For every source:

- Require exactly one eligible actual video stream.
- Exclude attached pictures from eligible video selection.
- Reject zero or multiple eligible video streams.
- An explicit index cannot override the cardinality rule.
- Invalid explicit selection must not fall back to AUTO.
- Preserve approved deterministic AUTO selection behavior.
- Reject unhandled subtitles, data, attachments and other
  unsupported stream types.

Under REQUIRE_AUDIO:

- Require one valid selected audio stream per source.
- Reject additional unhandled audio streams.
- Reject absent audio.

Under VIDEO_ONLY:

- Intentionally omit audio from all sources.
- Report the omission.
- Reject supplied audio selection.
- Do not require selected-audio evidence or audio mapping.

Reject PRESERVE_IF_PRESENT.

Do not change standalone trim selection behavior.

T6-D04 — Trusted compatibility-fact extraction

Extract mandatory compatibility facts from the verified,
protected staged source.

Collect the exact required:

- Container identity and applicable header evidence.
- Selected video codec.
- Width and height.
- Sample and display aspect ratios.
- Pixel format.
- Field order.
- Color space.
- Color transfer.
- Color primaries.
- Color range.
- Rotation.
- Verified rational CFR.
- Required audio codec, sample rate and channel layout.

Use bounded processing and existing resource-aware
subprocess infrastructure.

Do not introduce unbounded metadata buffering.

Reject unknown, absent, malformed, contradictory or
unavailable mandatory facts.

Do not silently invent presentation defaults.

Do not conceal invalid raw values through type coercion.

Preserve the approved Task 5 NUT reference-header rule.

An unavailable recognized NUT header signature is not
automatically contradictory when the exact unambiguous NUT
identification and all other mandatory facts agree.

Do not expand the shared MediaMetadata model unnecessarily.

T6-D05 — Independently established common-clock mapping

Implement the approved narrow identity-clock mapping path
only where actual evidence establishes it.

MappingEvidence must be produced by a trusted source-context
adapter using independently established clock relationships.

Do not manufacture anchors from already matching decoded
summary endpoints.

Do not treat a common path, digest, context object,
timeline label, metadata start_time or matching intervals
alone as sufficient clock proof.

Different exact stream time bases may be accepted.

A shared nonzero source origin may be accepted.

Reject:

- Missing or insufficient clock evidence.
- Contradictory mappings.
- Negative mapped starts.
- Genuine relative A/V offsets.
- Unsupported non-identity mappings.

Use Task 4 effective_audio_start and verified effective
endpoint.

Do not apply AAC corrections twice.

Independent packet, stream or container evidence may support
clock mapping, but must never replace required decoded-frame
duration evidence.

Establish a genuine evidentiary basis for positive real-media
acceptance.

If the installed tools and approved reference representation
cannot establish the required independent evidence, report
the blocker rather than fabricating a mapping.

Synthetic contract tests do not establish production
clock-mapping feasibility.

T6-D06 — Exact cumulative schedule

Use Fraction or equivalent exact rational/integer arithmetic.

For each validated clip:

duration = verified_end - verified_start

Suppress no evidence and introduce no normalization.

Use one validated shared origin per clip.

Initialize the cumulative output cursor at rational zero.

Place each clip consecutively:

output_start = previous cumulative cursor
output_end = output_start + exact clip duration

The next clip starts exactly at the prior output endpoint.

Preserve clip order and occurrences.

Reject zero, negative and unavailable durations.

Do not use floating-point authoritative timing.

Do not insert gaps, overlaps, independent audio movements,
padding, resampling or frame-rate conversion.

Do not alter the EDL schema.

T6-D07 — Resource ownership and accounting

Reuse one immutable job resource budget and shared
ResourceBudgetTracker.

Inventory all existing resource dimensions and record
their enforcement owner and applicability.

Preserve existing staging and decoded-evidence charges.

Do not double-count source occurrences, staged bytes,
evidence records or evidence bytes.

Check source dimensions and pixel bounds at metadata
preflight before unrestricted decoded evidence traversal.

Reconcile decoded selected-stream properties before
acceptance.

Check configured output dimensions independently.

Check each accepted clip duration using the mathematical
ceiling of its exact duration in microseconds.

Calculate aggregate duration from the exact rational sum
of accepted clip intervals, then apply the mathematical
ceiling once at the aggregate budget boundary.

Do not double-count matching video and audio durations.

Do not accumulate rounded per-clip times as authoritative
schedule data.

Preserve the resource contract's inclusive value limits.

Keep logical accounting distinct from actual process RSS,
physical disk availability and hard disk reservations.

Keep heavy work sequential.

Use explicit injected engineering test budgets.

Do not invent production numeric limits.

Classify required limits before applicable side effects.

Do not silently treat missing mandatory limits as unlimited.

Record later-stage enforcement responsibilities for output
growth, FFmpeg execution and final output QC.

A configuration field or counter is not evidence that its
physical enforcement has been implemented.

No new evidence-spooling implementation is authorized.

T6-D08 — Shared deadlines, cancellation and cleanup

Use one authoritative enclosing job wall-clock origin and
absolute deadline.

Staging time must count toward the overall job deadline.

Do not reset JOB_WALL_MS when moving into metadata collection,
decoded evidence or scheduling.

Preserve the separately scoped evidence-processing deadline
and per-process limits.

Do not restart the evidence deadline for individual
traversals.

Use the remaining applicable time at every subprocess
boundary.

Ensure expired work rejects before starting new work.

Propagate one consistent cancellation context.

Preserve bounded termination, reaping and cleanup.

Use one shared deadline for final job-failure cleanup rather
than granting a fresh complete job-cleanup budget to each
owned resource.

Preserve existing child-process lifecycle guarantees.

Do not confuse a successful process's local drain deadline
with an unlimited extension of the enclosing job deadline.

Preserve primary failures and original resource causes.

Attach bounded secondary cleanup diagnostics.

Report uncertain resource release truthfully.

Any necessary shared-interface extension must be minimal,
backward-compatible and independently regression-tested.

T6-D09 — Engineering reference boundary

Preserve the existing narrow Task 5 reference:

- NUT container.
- FFV1 video.
- PCM s16le audio when required.
- 48000 Hz audio sample rate.
- Explicit compatible dimensions and aspect ratios.
- Explicit pixel format and presentation facts.
- Explicit supported rational-rate subset.

No hidden output configuration defaults.

Do not invent a general production export support matrix.

Do not broaden to MP4/H.264/AAC.

Do not infer support from an installed encoder or muxer alone.

Actual build-specific rendering compatibility and output
semantics remain subject to later acceptance.

Task 6 does not implement FFmpeg rendering command construction.

Any capability evidence used here must be trustworthy and
appropriately scoped to the existing engineering reference.

Preserve the unresolved output-size enforcement decision.

Do not substitute post-execution size checking for the
existing strict write-time requirement without separate
owner approval.

T6-D10 — Structured preflight results and failures

A complete result must describe a validated plan only.

Distinguish:

- Invalid request.
- Unsupported configuration.
- Media rejection.
- Incomplete or contradictory evidence.
- Missing resource configuration.
- Logical resource-limit breach.
- Physical disk exhaustion.
- Timeout.
- Cancellation.
- Operational failure.
- Cleanup failure.

Preserve original resource exception identity and cause
chains where applicable.

Do not expose raw sensitive media contents, unchecked
command text or unbounded diagnostics.

Do not suppress mandatory failures to produce a plan.

Cleanup must preserve the primary error.

No rendering, publication or successful-output result
is authorized.

## 3. Established feasibility evidence

Two independent Antigravity investigations have been completed.

The reported Windows FFmpeg/FFprobe installation is:
9.1-essentials_build-www.gyan.dev

The investigations established that:

- NUT/FFV1/PCM supports the required exact rational timing
  on the investigated fixtures.
- Real NUT/FFV1 media omits certain presentation properties
  or reports them as unknown.
- NUT/pcm_s16le may report channel count without explicit
  channel layout.
- JSON output may omit unavailable metadata while compact
  output explicitly reports "unknown".
- Missing rotation metadata is not observed zero rotation.
- Decoded interlacing flags do not positively distinguish
  progressive picture structure from unknown picture structure.
- A bounded NUT stream-and-packet inspection can independently
  supply clock anchors for the investigated reference fixtures.
- Existing run_process_incremental and CompactRecords
  successfully processed the investigated packet records.

Independent packet controls demonstrated:

A. Equal A/V intervals [0, 1/5).
B. Equal A/V intervals [5, 26/5).
C. Genuine positive audio offset.
D. Unequal audio and video endpoints.
E. Genuine positive video offset.
F. Muxer-shifted negative input offset resulting in a genuine
   relative presentation offset.

The positive controls used different exact stream time bases:
video 1/51200 and audio 1/48000.

These are feasibility results, not proof that Task 6 implementation
already exists or that hosted cross-version compatibility is complete.

Retain the existing evidence boundaries.

Do not repeat the completed container comparison, broad metadata
investigation, architecture research or independent feasibility study.

## 4. Approved T6-D11 — Profile-scoped compatibility evidence

Refine T6-D04, T6-D09 and applicable T5-D08 requirements.

Retain:
- NUT container.
- FFV1 video.
- PCM s16le audio when required.
- 48000 Hz audio sample rate.
- Existing eight-rate candidate universe.
- Exact rational CFR, dimensions, SAR/DAR and pixel requirements.
- Existing unambiguous NUT identification and header rule.

Preserve existing strict compatibility validation as the default.

Introduce a separate, explicitly selected internal engineering
reference policy for Task 6.

Do not automatically select this policy for ordinary callers.
Do not expose it as an unrestricted user-controlled bypass.

Distinguish:

1. Explicitly observed and valid evidence.
2. Explicitly recorded profile-scoped unavailable evidence.
3. Malformed or contradictory evidence.
4. Missing mandatory evidence outside the authorized exception.

Only the following presentation properties may be represented
as unavailable under the approved narrow reference policy:

- Color space.
- Color transfer.
- Color primaries.
- Color range.
- Stream-level field order.
- Rotation when genuinely absent.

Audio layout and decoded picture structure are governed by
T6-D12 and T6-D13 below.

For applicable unavailable properties:

- Require explicit unavailable classification.
- Preserve the original evidence distinction.
- Require consistent declared output configuration.
- Compare unavailable status consistently between sources
  and expected reference configuration.
- Reject observed-versus-unavailable mismatches.
- Reject contradictory observed properties.

Handle demonstrated FFprobe omission and documented unavailable
markers through the bounded trusted extraction adapter.

Do not reinterpret arbitrary malformed strings as unavailable.

Never manufacture:
- bt709 or other color values.
- Progressive field order.
- Mono layout.
- Zero rotation.
- Any other unobserved fact.

Do not permit unavailable mandatory dimensions, aspect ratios,
pixel format, codec identity, exact timing, stream identity,
sample rate or channel count.

Preserve the existing prohibition against implicit transformations.

A successful internal reference plan must explicitly disclose
unverified presentation properties.

It must not claim full presentation-metadata preservation,
general production compatibility or completed rendering.

Do not weaken the existing output metadata QC contract.

## 5. Approved T6-D12 — Audio channel evidence

Represent channel count independently from channel layout.

Require an independently observed positive integer channel count.
Reject boolean, malformed, missing and contradictory values.

For the approved internal NUT/pcm_s16le reference policy:

- Permit channels == 1 with explicitly unavailable channel layout.
- Never substitute the string "mono" for unavailable layout.
- Preserve the unavailable-layout limitation in the plan.
- Reject channels >= 2 when layout is unavailable.
- Validate and compare explicit available channel layouts and
  applicable channel counts.
- Reject contradictory audio properties.

Preserve existing strict layout requirements for ordinary callers.

Under VIDEO_ONLY:

- Preserve intentional audio omission.
- Reject supplied audio selection.
- Do not introduce required audio mapping or compatibility facts.

## 6. Approved T6-D13 — Rotation and picture-structure evidence

Preserve distinct rotation states:

- Absent/unavailable.
- Explicit zero.
- Explicit nonzero.
- Malformed or contradictory.

Do not convert absent rotation into an observed zero.

Validate explicit rotation evidence without lossy coercion.
Reject contradictory Display Matrix versus rotate-tag evidence.

Required rotation semantics must not be treated as arbitrary
disposable metadata.

For decoded picture structure, distinguish observations of:

- interlaced_frame=1, top_field_first=1.
- interlaced_frame=1, top_field_first=0.
- interlaced_frame=0, top_field_first=0.
- Contradictory or malformed flags.

The third case means not_interlaced_flagged.
It does not establish positively verified progressive structure.

Under this narrow engineering reference path:

- Accept the consistent not_interlaced_flagged observation
  subject to the other approved evidence requirements.
- Preserve the uncertainty explicitly.
- Reject positively interlaced and mixed-structure clips.
- Reject missing/malformed required decoded flag observations.
- Reject contradictory combinations such as a non-interlaced
  frame reporting top-field-first.

Check the relevant decoded frames through bounded processing.
Do not inspect only the first frame and assume all are identical.

Prefer reusing the existing decoded-evidence traversal with
a minimal backward-compatible extension where justified.
Avoid unnecessary additional decoding traversals.

Do not introduce a custom FFV1 parser.

This restriction applies only to the initial engineering
reference profile and is not a permanent product limitation.

## 7. Approved T6-D14 — Trusted packet-derived clock mapping

Implement the demonstrated bounded stream-and-packet evidence
producer for the existing NUT/FFV1/PCM identity-clock path.

Do not introduce a custom NUT parser or broader clock transformations.

Bind all evidence to:
- The owning live job.
- The specific ordered staged source occurrence.
- Verified staged identity and digest.
- Actual selected stream identities.
- Exact stream time bases.
- The applicable presentation timeline.

Use bounded FFprobe stream and packet inspection through the
existing resource-aware subprocess infrastructure.

Collect and validate applicable:

- Actual stream indices and codec types.
- Exact rational time bases.
- Integer packet PTS.
- Integer packet DTS.
- Positive packet durations.
- Applicable packet side-data observations.
- Stream start_pts where explicitly available.

Require successful subprocess completion, complete output
consumption, finalized parsing and no reported decoding/probe
errors.

For the approved reference A/V mapping:

- Require at least one valid packet per selected stream.
- Require exact valid integer timestamps.
- Require DTS == PTS for this narrow reference path.
- Require strictly contiguous packet intervals.
- Reject gaps, overlaps, missing durations and unsupported
  or contradictory side data.
- Reject unexpected stream evidence.
- Cross-check available stream start_pts against the first
  packet presentation timestamp.

Construct exact independent packet anchors:

first = first_packet_pts * stream_time_base

end = (last_packet_pts + last_packet_duration) * stream_time_base

The trusted producer supplies identity-clock anchors using
these independently collected packet intervals and the verified
NUT source context.

Reconcile them through the existing MappingEvidence and
common_interval() contracts with the independently decoded
effective intervals.

Do not manufacture anchors from decoded summary endpoints.

Do not substitute format.duration, nominal frame rate,
stream duration, common filename, digest equality or matching
decoded timestamps for independent mapping evidence.

Reject:
- Negative mapped starts.
- Genuine relative A/V offsets.
- Unequal endpoints, including one-sample differences.
- Packet-versus-decoded contradictions.
- Non-identity mappings.
- Invalid or substituted source-context evidence.

Accept independently established equal nonzero origins.

Preserve direct decoded final-frame duration requirements.
Packet duration evidence must not replace required decoded
duration evidence.

Preserve Task 4 effective-audio timing and AAC correction behavior.

Do not apply audio corrections twice.

Under VIDEO_ONLY, do not introduce unnecessary A/V mapping.

Keep packet processing incremental with bounded per-stream state.
Do not accumulate unbounded packet histories.

Charge all actual new inspection work through the shared tracker.
Do not double-charge records or bytes already charged by the same
processing layer.

Preserve one enclosing job deadline, evidence deadline,
cancellation context and bounded cleanup behavior.

## 8. Approved T6-D15 — Minimal file-allowlist extension

Retain the original Task 6 allowlist.

Authorized new production files, only as needed:

app/media_tools/concatenation/__init__.py
app/media_tools/concatenation/models.py
app/media_tools/concatenation/preflight.py
app/media_tools/concatenation/schedule.py
app/media_tools/concatenation/compatibility.py

Authorized new tests:

tests/test_media_concat_preflight.py
tests/test_media_concat_schedule.py
tests/test_media_concat_preflight_ffmpeg.py

Authorized task records:

engineering/tasks/AC-HARNESS-012.md
engineering/tasks/AC-HARNESS-012-tests.md

Original conditional shared-interface extensions:

app/media_tools/staging.py
app/media_tools/decoded_evidence.py
app/media_tools/process.py

These remain conditionally authorized only where required by
the approved ownership, resource, deadline, cancellation,
cleanup or decoded-frame observation contracts.

Newly authorized existing compatibility validator:

app/media_tools/concat_validation.py

Modify only the compatibility interfaces and validation
behavior necessary for T6-D11 through T6-D13.

Preserve existing strict behavior and all unrelated functionality.

Directly affected existing tests may receive necessary additions:

tests/test_media_concat_validation.py
tests/test_media_concat_validation_ffmpeg.py

Prefer new Task 6 test modules where appropriate.
Do not duplicate equivalent real-media verification across files.

Do not remove or weaken original strict-policy regression assertions.

Keep app/media_tools/ffprobe.py, app/media_tools/models.py,
resource contracts, evidence contracts, standalone trim,
dependencies and workflows unchanged.

Prefer a bounded Task 6-specific metadata extraction adapter
rather than expanding shared metadata models.

Do not modify other files without separate owner authorization.

Do not create every allowlisted file merely because it is listed.
Use the smallest coherent implementation.


## Implementation and resource boundaries

The Task 6 modules define typed immutable input and plan data, own the live
staging context and read staged sources through the existing FFprobe runner.
The output cursor and both duration limits use exact Fraction arithmetic.
The Task 5 strict compatibility validator remains the default for its existing
callers. Task 6 compares its own explicit reference facts, records unavailable
properties, checks every selected video frame's dimensions, pixel format and
picture flags, and reconciles independent NUT packet intervals with Task 4
decoded effective intervals through the Task 5 common-interval validator.

The job passes one wall origin to staging and evidence. Evidence has a separate
start and a non-restarting deadline across the stream, packet and frame reads.
One lazy failure-cleanup clock is shared between subprocess and staging cleanup.
The existing strict runner and staging contracts keep their default behavior
when the new optional cleanup hooks are omitted. No renderer is wired in.

| Resource dimensions | Owner and applicability |
|---|---|
| SOURCE_CLIP_COUNT, STAGED_SOURCE_BYTES, AGGREGATE_STAGED_SOURCE_BYTES, TEMPORARY_DISK_BYTES | Existing staging session. Counts occurrences and checks logical staged bytes and temporary disk. Physical exhaustion is a distinct staging error. |
| SOURCE_WIDTH_PX, SOURCE_HEIGHT_PX, SOURCE_PIXEL_COUNT | Task 6 metadata gate before decoding. Decoded video properties are reconciled during traversal. |
| OUTPUT_WIDTH_PX, OUTPUT_HEIGHT_PX, OUTPUT_PIXEL_COUNT | Task 6 output configuration check before staging. |
| SOURCE_DURATION_US, AGGREGATE_DURATION_US | Task 6 schedule checks the mathematical ceilings. The schedule retains exact rational values. |
| EVIDENCE_BYTES, EVIDENCE_RECORD_COUNT, EVIDENCE_RECORD_BYTES | Shared incremental runner and parser account for payload and records. Task 6 counts its bounded stream/format JSON records separately. |
| MEMORY_BYTES, EVIDENCE_QUEUE_RECORD_COUNT | Existing logical runner/parser and cadence accounting plus bounded metadata collection. No measured RSS or physical reservation. |
| JOB_WALL_MS, EVIDENCE_JOB_MS, FFPROBE_PROCESS_MS | Shared wall origin, evidence origin, and per-process runner ceiling. |
| TERMINATION_GRACE_MS, CLEANUP_DEADLINE_MS | Existing subprocess teardown and staging cleanup with the shared failure origin. |
| CONCURRENT_JOB_COUNT | This preflight admits one sequential job per owner. Host-wide scheduling is outside this implementation. |
| EVIDENCE_SPOOL_BYTES | Inapplicable. Inspection does not spool. |
| OUTPUT_BYTES, FFMPEG_PROCESS_MS | Later rendering stage. No hard output enforcement is implemented here. |

The window for native protected integration remains unverified in this sandbox.
Strict output-size enforcement, production numeric budgets, and publication
acceptance remain separate gates.

## Bounded independent review corrections

F01 validates the disposition object and its flag values before selecting a
stream. Rotation extraction requires a tag object and a list of typed side
data records whenever present. The adapter rejects malformed explicit values
and preserves absence of optional rotation evidence. Model validation details
that could include raw probe fields are excluded from the public evidence error.

F02 rejects padded presentation strings in both configuration and extraction.
Source and destination validation rejects whitespace-only paths while preserving
spaces in legitimate names. F03 restricts reference-video mode to video
accumulators. F05 moves the unavailable multichannel-layout check into Output
and retains the request-level policy. Task 5 strict validation is unchanged.

### Final audio consistency correction

Output validates an explicit layout against the channel count in the installed
FFmpeg 9.1 standard layout decompositions (ffmpeg -hide_banner -layouts).
This verifies names and counts without parsing custom layouts, assigning a
layout to unavailable evidence, or changing the format support policy.
The trusted probe adapter constructs Output and therefore uses the same check.
An unknown layout name, an absent count for an explicit layout, or a
contradiction fails validation. Video-only and unavailable single-channel
PCM retain the existing policy.
