# AC-HARNESS-011-I — Timing, CFR and compatibility gates

Status: in_progress. Owner-authorized five-file internal validator scope.
Baseline: 852bb8821af382d414fd6b22e730ccd1d340fd05.
Branch: codex/ac-harness-011i-concat-validation (owner-created).
Clean worktree and empty index verified before changes.
No production activation, Tasks 6–10, R7 integration or Git publication.

## 4. Approved consolidated decisions

### T5-D01 — Streaming exact-grid CFR classification

Implement a bounded streaming classifier using the existing
FrameAccumulator observer interface.

Requirements:

- Consume every decoded video-frame record.
- Use exact integer PTS and rational time bases.
- Reject floating-point authoritative timing.
- Require a positive time base.
- Require at least three decoded frames.
- Require strictly increasing timestamps.
- Reject missing, malformed, duplicate or backward timestamps.

For candidate frame rate r and time base tb:

delta = 1 / (r * tb)

Delta is the number of timestamp ticks per frame.

For zero-based frame index k and observed integer PTS t_k,
maintain the minimum and maximum exact rational residual:

residual_k = t_k - k * delta

width = maximum residual - minimum residual

Initial positive CFR acceptance requires:
- Integer-exact candidate period delta.
- Zero residual width across the complete sequence.
- At least three decoded frames.
- Reliable direct final-frame duration.
- Consistent observed duration evidence.
- Exactly one defensible supported candidate.

For competing rate candidates, conservatively retain ambiguity
when their residual width is <= one source tick.

The one-tick envelope is an ambiguity-rejection mechanism.
It is NOT authorization to accept approximate fractional-tick
CFR sequences.

Evaluate all eight approved investigation candidates when excluding
ambiguity, even if some are not eligible for positive acceptance.

A caller-selected supported subset must not remove competing
candidates from the ambiguity assessment.

Do not discard a fractional-period competing candidate merely
because it cannot be positively verified by the initial profile.

Reject when:
- No exact supported candidate exists.
- Another candidate remains observationally plausible.
- A required timestamp or duration is unavailable.
- Evidence is contradictory or incomplete.

Do not claim that observed exact cadence proves historical frame
provenance or excludes every physically indistinguishable source rate.

Do not accept fractional-tick quantized positive sequences in this
initial implementation.

### T5-D02 — Explicit rational candidate set

Use the following finite candidate universe:

24000/1001
24/1
25/1
30000/1001
30/1
50/1
60000/1001
60/1

Use exact reduced rational representations.

Inject supported-rate configuration explicitly.
Do not invent additional production rates.

These rates are validation candidates, not a claim that every
rate and codec combination is production-supported.

Validate configuration and reject malformed, duplicate,
non-positive or unapproved candidate-rate entries.

### T5-D03 — Identical verified input rates

Compare independently classified rational frame rates.

Require exact equality after rational reduction.

Do not compare float approximations.
Do not silently normalize differing rates.

No frame duplication, dropping, blending, resampling or
frame-rate conversion is authorized.

### T5-D04 — Reliable direct final-frame duration

Require complete decoded frame evidence and a directly evidenced
positive final-frame duration.

For the initial integer-exact grid profile, the final decoded
duration must agree with the classified frame period.

Where other decoded frame durations are available, reject
contradictory explicitly reported durations.

Absent optional intermediate duration fields must not be
invented. The complete PTS sequence still governs the grid check.

Reject missing, zero, negative or contradictory final duration.

Calculate:

video_endpoint =
    (final_frame_pts + final_frame_duration_ticks) * time_base

Do not use:
- Previous-frame duration as a fallback.
- Packet duration as decoded-frame duration.
- Stream or container duration.
- Nominal or average frame rate.
- Successful subprocess exit alone.

### T5-D05 — Common A/V timeline mapping

Preserve the exact existing presentation mapping contract.

Use validated rational decoded timestamps.

Require trustworthy evidence that selected audio and video facts
belong to the same source occurrence and common presentation
timeline.

Do not treat an EvidenceTimeline enum label, matching filenames,
a caller boolean, metadata start_time, or the earliest stream
timestamp as sufficient mapping proof.

For the narrow NUT reference path, establish the selected stream
facts from one source context and independently verify the
common presentation-clock mapping.

The internal validator may consume explicitly mapped evidence
from a validated source context, but must not manufacture mapping
proof from unrelated summaries.

Task 6 remains responsible for production staged-source binding,
request preflight and full job orchestration.

Require:
- Complete selected-stream evidence.
- Non-negative mapped presentation starts.
- Exactly equal mapped A/V starts when audio is required.
- A single shared clip origin.
- Positive, reliable effective intervals.

Different rational stream time bases are permitted.

A common non-zero positive source origin is permitted.

For audio, use effective_audio_start and the proven effective
endpoint from Task 4.

Do not use raw audio first_pts in place of the effective
presentation start.

Do not independently reset audio and video origins.
Do not apply AAC skip/discard corrections again.

Standalone trim timing semantics remain unchanged.

### T5-D06 — Exact effective A/V endpoint equality

For this initial profile:

Require identical independently established effective A/V endpoints.

Compute each duration relative to the same validated shared origin.

The exact equal interval becomes the shared clip duration.

Reject any genuine unequal A/V interval, including one
sample of mismatch.

Do not:
- Average endpoints.
- Choose the shorter or longer stream.
- Insert silence.
- Pad, truncate or discard samples.
- Guess an intended interval from the metadata.

If audio is intentionally excluded under the existing VIDEO_ONLY
policy, use the validated video interval alone.

Preserve REQUIRE_AUDIO and reject absent required audio.

Do not expose PRESERVE_IF_PRESENT.

Broader quantized A/V endpoint allowances remain deferred.

### T5-D07 — Reference timing comparison

Provide exact rational expected-versus-observed interval
comparison for the internal engineering reference profile.

Require exact equality for its expected timing.

Reject differences and absent required evidence.

Do not introduce a universal millisecond tolerance or claim
general production output compatibility.

Use the appropriate existing evidence timeline for input or
output comparisons and never silently compare different
coordinate systems.

Do not implement Task 6 cumulative scheduling.
Do not implement Task 8 complete output QC.

This is a reusable exact comparison validator only.

### T5-D08 — Narrow engineering reference compatibility

Use NUT/FFV1/PCM as the initial engineering reference profile.

Candidate audio configuration:
pcm_s16le, 48000 Hz.

Support the existing VIDEO_ONLY applicability and required-audio
applicability within this reference profile.

Keep configuration explicit:
- Container.
- Video codec and selected stream properties.
- Required audio codec, rate and layout where applicable.
- Rational frame rate.
- Required matching dimensions, aspect and pixel properties.
- Applicable presentation semantics.

Use exact unambiguous FFprobe format_name == "nut" for this
reference profile.

The existing header_facts() may return no recognized signature
for NUT. This alone is not a rejection when the format identification
is unambiguous and all mandatory evidence agrees.

Reject contradictory positive header observations.

Reject ambiguous mandatory format identification, including
comma-separated families that cannot establish required compatibility.

Do not implement a general EBML/ISO-BMFF header parser.

Do not claim historical muxer provenance.

Do not infer unsupported presentation properties from metadata
defaults or absent fields.

Where existing metadata models cannot express an applicable
required property, define an explicit internal compatibility-fact
contract and reject missing required evidence.

Synthetic test facts may exercise that contract.
Do not claim that production metadata extraction for those
facts has been implemented.

Task 6 must provide the required trusted source evidence before
using these gates in an operation.

Require matched applicable properties across reference clips.

Do not silently scale, crop, convert pixel formats, resample or
remap channels.

MP4/H.264/AAC remains outside this initially approved reference
profile. Do not describe that exclusion as universal codec
incompatibility.

Engineering reference compatibility does not establish a
production export support matrix or distribution approval.

### T5-D09 — Metadata policy contract

Represent the approved policy of:
- No automatic inheritance of arbitrary source metadata.
- No automatic source chapter inheritance.
- Preservation of required presentation semantics.
- Allowed necessary structural and encoder-generated metadata.
- Rejection when mandatory output metadata behavior is unavailable
  or contradictory.

Do not treat required color, rotation or aspect information as
arbitrary disposable metadata.

Do not claim metadata preservation or metadata stripping from
missing inspection evidence.

Do not introduce mandatory -fflags +bitexact.

Task 7 owns final FFmpeg command construction.
Task 8 owns full independent output metadata inspection.

Do not implement either task here.

### T5-D10 — Bounded infrastructure reuse

Reuse existing:
- FrameAccumulator.
- EvidenceJob.
- EvidenceOutcome and EvidenceTime.
- RationalValue and exact rational arithmetic.
- ResourceBudgetTracker.
- Existing lifecycle, cancellation and error contracts.

Use bounded per-candidate state.
Never retain all decoded timestamps.

Require the complete successful EvidenceJob outcome before a
classifier's observed state can become validated evidence.

Reconcile frame count, first PTS, last PTS, time base, stream identity
and final endpoint with the observer's state.

Partial state must not be reusable as successful classification.

Account for simultaneous classifier state and existing parser/runner
logical memory reservations under the shared injected tracker.

Do not claim measured Python RSS bounds from logical accounting.

Use a finite conservative state allowance derived from bounded
candidate count, timestamp representation and injected record limits.

Do not charge the same parser-observed bytes or records twice.

Preserve resource exception dimensions, original cause chains,
cancellation and cleanup behavior.

Do not introduce spooling, new dependencies, global state, new
subprocess runners or production numeric budgets.


## Implementation evidence and boundaries

Status: review_required (local result only; owner acceptance and hosted CI pending).
The validator retains eight exact residual envelopes and rejects fractional-tick
positive classification and inclusive competing-candidate ambiguity. The owned
video adapter uses the existing EvidenceJob and FrameAccumulator and validates
summary identity, coordinates and direct endpoint before returning a cadence.
Original resource exceptions and secondary cleanup notes propagate unchanged.
The effective-audio adapter never reapplies skip/discard correction.

Common intervals require explicit independent clock anchors and an identical
source-context identity. The MappingEvidence contract is consumed from a trusted
producer; this module does not authenticate or manufacture that producer. Real
fixtures establish independent clock anchors from generation and complete JSON
probe evidence. Production staged binding and trusted source-context production
remain Task 6 requirements. Passing synthetic mapping contracts does not prove
that arbitrary caller-supplied summaries share a source clock.

Compatibility and metadata inspection facts are explicit internal contracts.
Their production extraction is not implemented. Reference compatibility is not
a production support matrix. No codec conversion, timing tolerance, padding,
normalization, metadata stripping command or concatenation operation was added.
Standalone trim, existing production modules and existing tests remain unchanged.
One active classifier traversal per shared tracker is the intended sequential
engineering use; no concurrent job orchestration is introduced.

The test record contains all 46 frozen expectations, coverage mapping, actual red
and green runs and the incomplete executable test-first chronology. Final required
verification: 286 passed, zero skipped. Ruff clean; mypy only unchanged dependency
findings. Full native staging suites were not repeated for this validator-only
scope. Hosted Windows and Ubuntu jobs remain mandatory after separately authorized
publication. Cross-version fixture behavior is unverified here and must fail
rather than changing expected timing. Independent review has not occurred.

## Independent review corrections

- F01 checks required compatibility strings for availability. Whitespace and case
  are used only to detect unavailable markers, and comparisons use the original facts.
- F02 checks exact integer stream identity for both selected intervals and both
  mapping fields. The audio adapter uses the same interval check.
- F03 adds a regression for a missing or invalid final duration after valid
  preceding frames. The existing cadence algorithm already rejects these fixtures.
- F04 enforces absence of selected audio and mapping inputs and of audio
  compatibility fields for video-only validation. Source selection can still
  intentionally omit audio tracks.
- F05 preserves the authoritative outcome and its error code when unambiguous.
  Conflicting codes retain their diagnostics with a generic incomplete code.
  Observer initialization builds the shared resource error with the requested
  phase and original cause. Traversal errors and cleanup notes still propagate.

The existing T5-D01 through T5-D10 decisions, trusted-context boundary and disabled
production concatenation remain in effect. Local evidence is for independent review.
