# AC-HARNESS-014-I: Independent output QC and publication

Baseline: 873b7b2ed055768e84a8ba1c937a0c89667bb7b7. Branch: codex/ac-harness-014i-concat-qc-publication.

## 5. Approved decisions

### T8-D01 — Complete independent output quality control

Require a valid live preflight context and owned,
protected render artifact.

Independently verify:

- Regular, non-empty output.
- File identity and recorded size.
- Approved output-size constraints.
- Unambiguous NUT compatibility and consistent header facts.
- Exactly one eligible non-attached video stream.
- Zero audio streams under VIDEO_ONLY.
- Exactly one selected audio stream under REQUIRE_AUDIO.
- No unexpected additional streams.
- Expected codecs and compatibility properties.
- Required dimensions, SAR, DAR, pixel format and cadence.
- Required audio sample rate, channel count and layout facts.
- Existing explicit unavailable-metadata policies.
- Complete decoded frame and sample evidence.
- Exact rational start, endpoint and final-frame duration.
- Exact cumulative schedule and clip boundaries.
- Independently established packet/frame A/V mapping.
- Zero required relative A/V start offset.
- Exact expected shared A/V interval.

Reuse accepted validators and evidence contracts.

Use CONCATENATED_OUTPUT_PRESENTATION for output timing.

Preserve approved exact rational comparisons.

Do not introduce timing tolerances, infer missing facts,
substitute container duration or accept incomplete evidence.

### T8-D02 — Exact ordered content verification

Use per-occurrence SHA-256 comparison of canonical decoded
video and optional audio.

Independently obtain source-derived expected digests from
each protected staged source occurrence.

Compare them with the corresponding independently decoded
output slices.

Use the approved reference-profile canonical representations:

- Video: rawvideo in the exact required pixel format.
- Audio: pcm_s16le with the exact required sample rate
  and channel semantics.

Use FFmpeg hash muxer with explicit SHA-256 configuration.

Explicitly map one intended stream per hash invocation.

Use exact integer frame boundaries and audio sample
boundaries derived from the accepted rational schedule.

Do not round non-integral boundaries into acceptance.

Preserve:

- A/B/A occurrence order.
- Independent copies and occurrence identity.
- Exact decoded pixel and sample content.
- Audio equality independently of packetization.

Do not compare encoded file hashes as a substitute for
decoded content verification.

Do not use audio framehash/framemd5 equality as proof of
continuous PCM equality.

Do not use perceptual similarity, boundary sampling,
aggregate counts, deduplication or cross-occurrence caching.

Do not introduce scaling, pixel-format conversion,
resampling, channel remapping or synchronization changes.

Require complete subprocess success, EOF, expected
canonical digest syntax and exact record count.

Malformed, missing, extra or truncated digest records
must fail closed.

Preserve all existing decoding, protocol and subprocess
security restrictions.

Use the simplest demonstrated bounded sequential approach.

Do not introduce speculative multi-output filtergraph
optimization.

Repeated output decoding may increase CPU and elapsed time.
Small digest output does not establish total FFmpeg memory
usage or an 8 GB hardware-performance guarantee.

### T8-D03 — Metadata and chapter verification

Independently inspect output metadata using a bounded
FFprobe query covering global tags, stream tags, stream
identities and chapters.

The evaluated query foundation is:

-show_entries format_tags:stream_tags:chapters -of json

Include the additional identity and collection information
necessary to establish complete, unambiguous inspection.

Verify all relevant streams and required presentation facts.

Allow only verified structural encoder metadata under
the approved narrow reference profile.

Reject unexpected global or stream tags, inherited
metadata and chapters.

Do not classify arbitrary fields as structural merely
to obtain a passing validator result.

Do not confuse necessary presentation properties with
inherited descriptive tags.

Reject malformed, duplicate, ambiguous, incomplete or
over-budget inspection output.

Reuse validate_metadata and independently established
compatibility facts.

Preserve T6-D11 through T6-D15.

### T8-D04 — Protected no-clobber publication

Keep staged source handles and the protected render
artifact held through all independent QC.

Use the existing accepted Windows native protection.

Do not introduce the alternative DELETE-access handle
mode or FileRenameInfo publication mechanism.

Verify destination safety, aliases, parent identity,
filesystem compatibility and no-overwrite capability
before rendering where feasible.

Never create missing project/user directories or change
their permissions automatically.

Use same-filesystem publication.

After successful QC and required source cleanup:

- Revalidate destination absence.
- Revalidate trusted parent and private staging ownership.
- Revalidate output identity and size.
- Release the specific output protection handle.
- Immediately attempt atomic no-overwrite publication.

Use the established Windows os.rename approach and
the applicable POSIX os.link no-overwrite path.

Do not use os.replace, overwrite fallback or copy fallback.

Reject competing destination creation atomically.

Preserve the existing documented filesystem concurrency
limitations, including the narrow release-to-rename window.

Do not claim absolute protection against arbitrary hostile
concurrent filesystem replacement.

### T8-D05 — Shared resource and deadline continuity

Use the same tracker and original live job context from
preflight through rendering, QC and publication.

Preserve original job-wall and evidence-job time origins.
Do not reset elapsed deadlines when entering output QC.

Enforce every applicable existing resource requirement,
including:

- JOB_WALL_MS
- EVIDENCE_JOB_MS
- FFPROBE_PROCESS_MS
- FFMPEG_PROCESS_MS
- EVIDENCE_BYTES
- EVIDENCE_RECORD_COUNT
- EVIDENCE_RECORD_BYTES
- Applicable evidence queue limits
- MEMORY_BYTES
- OUTPUT_BYTES
- TEMPORARY_DISK_BYTES
- TERMINATION_GRACE_MS
- CLEANUP_DEADLINE_MS

Use each dimension according to its existing defined scope
and accounting contract.

FFmpeg content-hash subprocesses must receive the
applicable FFmpeg process-time limit while their emitted
hash data consumes evidence budgets.

Do not charge hash text as rendered OUTPUT_BYTES.

Do not double-charge already accounted staged-source bytes.

Inspect the finalized Task 7 runner to establish whether
it supports this combination.

Authorize only a minimally necessary backward-compatible
extension if the existing interfaces cannot represent it.

Keep logical resource accounting distinct from physical
disk exhaustion, operating-system failures and measured RSS.

Preserve original chained resource causes and bounded,
privacy-safe diagnostics.

### T8-D06 — Mandatory source cleanup before publication

Implement the exact previously approved overrides:

INT-T8-01:

Complete QC while all required staged handles remain held.

Release all staged-source handles and remove all required
staged inputs before publication.

If any required staging cleanup fails:

- Block publication.
- Preserve the primary cleanup failure.
- Attempt safe temporary-output removal.
- Perform remaining bounded safe cleanup where possible.
- Report residual artifacts and resources truthfully.

INT-T8-02:

First establish successful mandatory staging cleanup and
successful publication.

Only then inject or encounter a remaining auxiliary
cleanup failure.

Return the actual published destination with cleanup
warnings.

Never postpone required staged-input removal until after
publication.

Distinguish source artifacts, render artifacts and genuine
auxiliary resources through explicit ownership and roles.

Do not blindly rely on list-position assumptions.

Do not reclassify required cleanup as auxiliary to make a
test pass.

### T8-D07 — Publication commit point and truthful reporting

The successful atomic no-overwrite rename/link operation
is the publication commit point.

Before commit:

- Cancellation prevents publication.
- An expired deadline prevents publication.
- Required QC or staging cleanup failure prevents publication.

After successful commit:

- Preserve the truthful publication state.
- Report subsequent cancellation, deadline or auxiliary
  cleanup problems according to the structured result.
- Do not automatically roll back publication merely because
  cancellation or auxiliary cleanup fails.

Verify the actual destination identity after publication.

If the authoritative publication state cannot be
established, report explicit structured publication
uncertainty.

Never claim the destination is absent without evidence.

Never delete an unrelated, substituted or competing file.

Preserve primary errors and secondary cleanup diagnostics.

Do not modify standalone trim publication semantics.


## Implementation and shared-interface changes

- T8-D01: The original preflight and renderer must own the plan and protected
  artifact. Output QC reconciles regular-file size, header, topology, typed
  compatibility properties, every decoded video tick and final duration,
  exact audio sample count, and independent packet-clock evidence. All output
  decoded timing is labeled CONCATENATED_OUTPUT_PRESENTATION.
- T8-D02/D03: Each occurrence is decoded independently and compared with its
  exact frame/sample slice using FFmpeg's SHA-256 hash muxer. Pixel conversion
  and automatic filter conversion are disabled. Metadata inspection validates
  stream identities, encoder tags and chapter absence. It bounds JSON and
  rejects duplicate fields. Output inspection does not add a timing tolerance.
- T8-D04/D06: Owned files are explicitly identified as source or render.
  Staging records the accepted destination parent identity. Mandatory source
  releases and removals complete before parent and render revalidation.
  Windows uses rename and POSIX uses link for atomic no-overwrite commitment.
  An unsuccessful required cleanup leaves the primary error intact. When a
  source release is uncertain, cleanup may still remove an independently
  verified, closed render artifact. It never treats the required sources as
  auxiliary artifacts.
- T8-D05: Preflight retains the existing EvidenceJob rather than constructing
  a fresh evidence job for QC. A separate incremental subprocess mode uses
  FFMPEG_PROCESS_MS with EVIDENCE_BYTES for hash subprocesses. Existing
  FFprobe and render accounting defaults remain. Output byte and temporary
  disk checks retain the existing confirmed-byte ledger and current staged
  bytes. The shared wall, evidence and cleanup clocks are checked before commit.
- T8-D07: A successful rename/link is the commit point. Inspection verifies
  the resulting destination against the original output identity and size.
  If inspection fails, the typed result carries the committed destination,
  verified=false, and a warning. Later cancellation, timeout or auxiliary
  cleanup failure leaves the committed file in place and produces warnings.

The only conditional shared changes are preflight.py (retain its evidence
owner), process.py (FFmpeg evidence accounting mode) and staging.py (file
roles, parent identity and ordered release/removal). No Task 3–7 tests or
records were changed. There is no public registration or production gate
activation. The release-to-rename window and synchronous write limitations
remain. The filesystem adapter tests are not proof of native isolation.

The acceptance follow-up added two narrow corrections. QC rejects a known
artifact whose render protection or ownership can no longer be verified.
Atomic publication classifies physical disk exhaustion with the existing
StagingDiskFullError and retains the underlying OS error. The test record
contains the reproduced failures, the 50-case reconciliation and the
remaining native acceptance requirements. Production concatenation remains
disabled. The owner subsequently ran the deferred native selection. Only
T8-40 failed, in the test's occurrence-tracing wrapper. The bounded fix
preserves all assertions and leaves production code intact. Local acceptance
awaits a native T8-40 rerun. Actual POSIX link behavior remains a hosted
verification item.

## T8-D08 metadata compatibility

The output inspection explicitly requests FFprobe program metadata and
requires exactly four top-level entries: streams, format, chapters and
programs. Programs must be an empty JSON list. The same parser and resource
limits apply on all platforms. Existing stream, container, tag, chapter and
identity validation still applies.

In the accepted diagnostic evidence, the implicit query returned three
collections on Windows FFprobe 9.1 and four on Ubuntu FFprobe 6.1.1-3ubuntu5.
Explicitly requesting programs gave both builds the same four-collection
representation. This correction addresses the observed metadata rejection.
The four native Task 8 QC flows need current-revision results. Corrected
Windows and Ubuntu hosted CI, including the downstream Ubuntu media cases,
genuine POSIX link publication, races and cleanup, remain pending.
