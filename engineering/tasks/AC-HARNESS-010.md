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
