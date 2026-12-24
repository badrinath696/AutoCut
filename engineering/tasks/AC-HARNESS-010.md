# AC-HARNESS-010-I — Incremental decoded evidence

Owner authorized Task 4 on the accepted Task 3 revision. Status: in progress.
The approved D01–D05 contract and T4-01–T4-48 matrix are recorded in the
owner implementation prompt. Keep Task 5 timing policy, production limits,
spooling, concatenation and INT-T8-01/02 outside this task.

Use the shared incremental process runner and immutable resource contracts.
EVIDENCE_BYTES and EVIDENCE_RECORD_COUNT are job cumulative counts.
EVIDENCE_RECORD_BYTES bounds a single framed record. FFPROBE_PROCESS_MS
bounds one process. EVIDENCE_JOB_MS and JOB_WALL_MS use original job start
times. TERMINATION_GRACE_MS and CLEANUP_DEADLINE_MS bound termination and
one cleanup interval. MEMORY_BYTES and EVIDENCE_QUEUE_RECORD_COUNT track
logical buffer and queue peaks. No spool is created and spool and temporary
disk contracts remain unchanged. No production numeric limits are supplied.

## Implementation and decisions

* D01 uses the existing runner. It checks cancellation and the effective
  deadline while waiting for the child and before and after finalization.
  Reader joins share one cleanup deadline. Synchronous callbacks cannot be
  interrupted forcibly. A callback must return before the next check.
* D02 reads compact records through the shared pipe runner. A separate
  bounded stream metadata pass verifies the selected time base and identity.
  Audio also requires a packet pass. All passes share byte and record counters.
* D03 uses injected budgets. Record size is checked while accumulating bytes.
  The adapter reserves logical pipe payload space and accounts for parser
  payload copies. This does not measure Python object overhead or process RSS.
  The job owns the original monotonic start and the runner receives its deadline.
* D04 retains raw presentation ticks and rational time bases. A video endpoint
  needs the last decoded duration. Audio requires packet corrections and an
  exact match to either the raw or corrected interval. Ambiguity rejects.
* D05 delivers each frame to an optional observer. The adapter retains
  summaries rather than timestamp arrays. Header signatures are observations
  only. They do not establish format compatibility or CFR.
* D06 applies evidence-driven AAC compatibility verification in the real-media
  test without changing D01–D05 or production reconciliation. Diagnostic branch
  `codex/ac-harness-010i-aac-diagnostics` commit
  `fc5cf6a2e1a690057ba6556b3dd08e611328bf37` (CI run `51371260365`, Windows job
  `158716465457`, Ubuntu job `158716465725`) established two distinct outputs
  for the same 0.05 s, 48000 Hz synthetic AAC fixture:
  - Explicit-padding representation (Windows FFmpeg/FFprobe 9.1): packet
    durations `(1024, 1024, 1024, 1024)`, `skip_samples=1024`,
    `discard_padding=672`, decoded frame samples `(1024, 1024, 352)`, PCM
    `2400` samples → `EvidenceJob` must return `complete`, `2400` samples,
    start `0/1`, endpoint `1/20`.
  - Contradictory untrimmed representation (Ubuntu FFmpeg/FFprobe
    `6.1.1-3ubuntu5`): packet durations `(1024, 1024, 1024, 352)`,
    `skip_samples=1024`, `discard_padding=0`, decoded frame durations
    `(1024, 1024, 352)`, decoded frame samples `(1024, 1024, 1024)`, PCM
    `3072` samples → `EvidenceJob` must return `failed`, `value=None`,
    `contradictory_evidence` (`error`) in `input_preflight`.
  - Any other representation fails the test. This does not isolate the
    upstream FFmpeg component or claim all FFmpeg 6.x or Linux builds behave
    identically, and does not implement general cross-version AAC compatibility.

## Strengthened SDLC application (D06)

- Evidence boundaries: verified Windows 9.1 and hosted Ubuntu `6.1.1-3ubuntu5`
  observations are recorded separately without generalizing across builds.
- Independent oracle verification: test selection uses JSON stream/packet/frame
  probes and decoded `s16le` PCM before invoking `EvidenceJob`.
- Dependency compatibility assessment: version-sensitive AAC discard behavior
  is characterized per observed representation without OS or version branching.
- Adversarial assumption review: the original test assumed `discard_padding=672`
  unconditionally; D06 challenges that assumption and rejects unexpected shapes.
- Risk-based verification: test-only correction runs focused real-media checks
  locally without repeating unrelated suites unnecessarily; hosted Ubuntu
  verification of the negative path remains mandatory after publication.

## Verification boundary

The final bounded corrections reject expired shared deadlines before spawning
and pass a job resource check through each incremental traversal. Mid-process
shared deadline failures retain the original resource exception as the adapter
error cause. Header evidence validates memory and evidence budgets before opening
the file and translates missing budgets at its supported boundary. Existing
job construction and parser reservations already enforce memory budgets before
their corresponding work. No other reachable memory validation defect was found.
Focused correction checks passed; complete native verification remains pending.

The owner previously ran the six-file native baseline with 145 passes and
zero skips outside the sandbox. Codex ran the new tests and suitable existing
regressions inside the sandbox. The complete native suite for this working
tree remains owner controlled. See the test record for individual cases.
No staging, commit, publication or integration is authorized.

The initial test-first record was incomplete. Later reconciliation and new
oracles do not establish that all tests preceded implementation. The wrong
time-base test reproduced an acceptance defect before stream verification
was added. The lifecycle reproduction also showed success after cancellation
in finalization before the completion checks were added.
