# AC-HARNESS-010-I — Frozen test expectations

The owner supplied T4-01 through T4-48 in the implementation prompt.
The initial implementation preceded complete test mapping and several fixture
oracles. This is a test-first deviation. The following reconciliation is
retrospective and does not establish historical test-first execution. Fixture timestamps
0, 1001, 2002 at 1/30000 seconds yield a direct endpoint of
3003/30000 only with a direct final duration of 1001 ticks. Audio
frames of 1024 and 480 samples at 48000 Hz total 1504 samples.
Apply proven skip/discard once. Ambiguity rejects the endpoint.

The matrix covers framing and escapes (01–08), completeness and process
failure (09–12), timing and phase (13–22), resource bounds (23–30),
cancellation and cleanup (31–37), header/privacy/immutability/observer
(38–41), real media (42–45), and regressions and scope (46–48).
Real AAC expectations must be independently established from the installed
probe and decoded PCM before evaluating the adapter. No CFR policy is inferred.

For the new reconciliation unit oracle, raw samples span [0, 3072) at
48000 Hz. A leading correction of 1024 and trailing correction of 672
give [1024, 2400). An exact raw decode requires correction, an exact
effective decode requires none, and any other interval must reject.
This oracle was added during continuation after the initial implementation.

## Reconciliation against the owner matrix

Names below refer to tests in `test_media_decoded_evidence.py` unless marked
FF (the corresponding FFmpeg test module) or P (the existing process tests).
Partial means the listed assertions do not establish the entire case.

| Case | Fixture and independent expectation | Test and evidence |
|---|---|---|
| T4-01 | Three compact frames, exact sequence | multiple_records_preserve_sequence checks all fields; fragmented_records checks split input |
| T4-02 | Split at every byte including UTF-8 | fragmented_records, compact_escapes_and_utf8 compare decoded fields |
| T4-03 | Escaped pipe, slash, newline, equals | compact_escapes_and_utf8 checks exact text, bad_framing rejects unknown escape |
| T4-04 | Invalid UTF-8, field syntax and decimal PTS | bad_framing, frame_schema_rejections assert errors |
| T4-05 | Missing PTS and duplicate key | frame_schema_rejections, bad_framing reject; optional absence checked by missing_video_duration_and_irregular_pts |
| T4-06 | Unknown type and field | frame_schema_rejections checks unexpected_record |
| T4-07 | Wrong index and kind | frame_schema_rejections checks contradictory_evidence |
| T4-08 | No final newline | bad_framing, empty_truncated_and_sensitive_records reject truncated_record |
| T4-09 | Empty video | empty_truncated_and_sensitive_records checks incomplete_output, valid-looking prefix limitation remains |
| T4-10 | Child exits 7 | P test_nonzero_exit_startup_failure_and_incomplete_consumer checks process_failed and exit 7 |
| T4-11 | Invalid media with real probe | FF test_real_probe_rejects_corrupt_media checks failed outcome and phase |
| T4-12 | Malformed line followed by sleeping child | parser_failure_stops_active_child checks primary malformed_record; P lifecycle tests cover cleanup |
| T4-13 | 0, 1001, 2002 at 1/30000 | video_exact_endpoint_and_observer checks 3003/30000, large_pts_observer_order_and_phase checks large integers and 1001/30000 |
| T4-14 | Missing, duplicate, backward PTS | invalid_video_timestamps rejects; missing_video_duration_and_irregular_pts preserves irregular PTS |
| T4-15 | Last 2002 plus 1001 | video_exact_endpoint_and_observer checks exact endpoint |
| T4-16 | No final duration | missing_video_duration_and_irregular_pts checks absent endpoint |
| T4-17 | 1024 plus 480 at 48000, origin 100 ticks | audio_sample_timeline checks 1504 and 1604/48000 |
| T4-18 | AAC 1024 skip and observed D06 representation (672 explicit discard or 0 discard with untrimmed 3072 decoded) | FF test_real_aac_reconciles_priming_and_padding selects the oracle from independent JSON probes and decoded PCM; positive expects complete/2400/`1/20`, contradictory expects failed/`contradictory_evidence` (`input_preflight`, `error`) |
| T4-19 | Raw [0,3072) to [1024,2400) samples | reconciliation_applies_only_proven_corrections checks exact intervals |
| T4-20 | Partial unknown correction | reconciliation_applies_only_proven_corrections rejects mismatched interval |
| T4-21 | Audio gap and wrong sample rate | audio_sample_timeline and audio_rate_mismatch reject both |
| T4-22 | Both phases, nonzero audio origin and raw video coordinates | adapter_phase_and_sensitive_diagnostics checks both adapter phases; audio_sample_timeline preserves audio origin; large_pts_observer_order_and_phase checks output timeline and exact raw coordinates |
| T4-23 | 9-byte record then overflow | record_limit_and_missing_budget checks inclusive boundary and rejection |
| T4-24 | Shared byte counter | cumulative_records_and_bytes_not_double_charged and evidence_byte_overflow_is_atomic check usage and rejection |
| T4-25 | Two records then overflow | cumulative_records_and_bytes_not_double_charged checks unchanged count |
| T4-26 | Remove each mandatory dimension | each_missing_budget checks structured error and original dimension |
| T4-27 | Byte overflow | resource_error_preserves_cause checks cause, dimension and absent value |
| T4-28 | Shared deadline before and during a child process | shared_deadline_does_not_restart, expired_deadline_never_spawns, mid_process_shared_deadline_chain and mid_process_adapter_preserves_shared_deadline_cause check no restart, no spawn after expiry, and original EVIDENCE_JOB_MS / JOB_WALL_MS resource failures |
| T4-29 | 5000 and 20000 records with fixed buffer | streaming_state_does_not_retain_records and streaming_payload_memory_measurement check buffer and traced Python allocations |
| T4-30 | No spool | parser_creates_no_spool checks empty test directory |
| T4-31 | Pre-set cancellation | P test_timeout_cancellation_and_interruption_reap_children and cancelled_and_failed_child_cannot_complete |
| T4-32 | EOF before child exit | cancel_while_waiting_after_eof checks cancellation, termination and closure |
| T4-33 | Cancel in finalizer | cancel_during_finalization checks cancelled |
| T4-34 | Deadline passes in finalizer or child wait | deadline_after_finalization_rejects_success and deadline_while_waiting_after_eof check timeout |
| T4-35 | Termination escalation | P test_incremental_cleanup_uses_one_deadline_across_readers_and_escalation checks terminate and kill |
| T4-36 | Cleanup expires or fails | P test_incremental_cleanup_with_expired_deadline_does_not_allocate_another and test_cleanup_failure_does_not_replace_primary_consumer_exception |
| T4-37 | Successful EOF, exit and finalization | P streaming test_incremental_delivery_is_bounded_and_accounts_once checks completion flags; valid_output_then_failed_exit_is_not_success checks failure |
| T4-38 | EBML signature and unknown bytes | header_facts_do_not_imply_compatibility checks signature and size |
| T4-39 | Sensitive unterminated record and malformed adapter evidence | empty_truncated_and_sensitive_records checks parser redaction; adapter_phase_and_sensitive_diagnostics checks bounded diagnostic text and absence of sensitive content in serialized outcomes |
| T4-40 | Failure has no value | resource_error_preserves_cause and cancelled_and_failed_child_cannot_complete; existing evidence contract tests |
| T4-41 | Observer receives each PTS | video_exact_endpoint_and_observer and large_pts_observer_order_and_phase check count and order |
| T4-42 | 3 FFV1 frames at 25 Hz | FF test_real_video checks count, 0/80 ticks, 3/25 endpoint and rejects wrong time base |
| T4-43 | 1504 mono PCM samples at 48000 Hz | FF test_real_pcm_exact_samples checks sample count and exact endpoint |
| T4-44 | AAC 0.05 s, 48000 Hz under D06 oracles (explicit-padding 2400 vs. contradictory untrimmed 3072) | FF test_real_aac_reconciles_priming_and_padding verifies exact stream/packet/frame/PCM evidence before asserting complete/2400/`1/20` (positive) or failed/`contradictory_evidence` (negative); unexpected shapes fail |
| T4-45 | FFV1 plus PCM in NUT | FF test_real_pcm_and_video_streams_are_separate checks stream identities and 1920 audio samples |
| T4-46 | Existing resource and process contracts | Existing resource, evidence and P suites |
| T4-47 | Existing metadata, trim and staging | Codex ran suitable media regression files, full suite requires owner native run |
| T4-48 | No production concat or publication | Changed-file inventory and source inspection: changes are confined to the runner, internal adapter, tests and task records; existing production QC callers are unchanged. Owner command rechecks the exact inventory; no duplicate test needed for this scope check |

## D06 AAC oracle reconciliation (frozen before editing test code)

Diagnostic commit `fc5cf6a2e1a690057ba6556b3dd08e611328bf37` on
`codex/ac-harness-010i-aac-diagnostics` (CI run `51371260365`: Windows job
`158716465457`, Ubuntu job `158716465725`) established two representations for
the 0.05 s, 48000 Hz AAC fixture (common stream: `codec_name=aac`,
`sample_rate=48000`, `time_base=1/48000`, `start_pts=0`, `duration_ts=2400`;
packet PTS `(-1024, 0, 1024, 2048)`; frame PTS `(0, 1024, 2048)`; frame
durations `(1024, 1024, 352)`):

- **Positive (`explicit_padding`, observed Windows FFmpeg/FFprobe 9.1):**
  packet durations `(1024, 1024, 1024, 1024)`, per-packet `Skip Samples`
  `(((1024, 0),), (), (), ((0, 672),))` (initial `skip=1024, discard=0`; final
  `skip=0, discard=672`), frame `nb_samples=(1024, 1024, 352)`, PCM `2400`
  (even byte count verified) → `EvidenceJob` must return `complete`,
  `diagnostics=()`, `frame_count=3`, `first_pts=0`, `last_pts=2048`,
  `samples=2400`, `effective_audio_start=0/1`, `endpoint=1/20`.
- **Negative (`contradictory_untrimmed`, observed Ubuntu FFmpeg/FFprobe
  `6.1.1-3ubuntu5`):** packet durations `(1024, 1024, 1024, 352)`, per-packet
  `Skip Samples` `(((1024, 0),), (), (), ())` or
  `(((1024, 0),), (), (), ((0, 0),))` (initial `skip=1024, discard=0`; no
  nonzero trailing discard or unexpected placement), frame
  `nb_samples=(1024, 1024, 1024)`, PCM `3072` (even byte count verified) →
  `EvidenceJob` must return `failed`, `value=None`, one `error` diagnostic with
  `code=contradictory_evidence` and `phase=input_preflight`.
- **Unexpected / invalid probe:** nonzero probe exit codes, non-audio or
  mismatched stream indices, unexpected side-data types/placement, odd PCM byte
  counts, or any other stream/packet/frame/side-data/PCM tuple fail with an
  actionable assertion message. No OS or version branching is used.

These observations do not establish the upstream FFmpeg component or claim
that all FFmpeg 6.x or Linux builds share this behavior. Production code and
all 48 Task 4 requirements remain preserved; the negative real-media path
requires hosted Ubuntu CI verification after separately authorized publication.
Local Windows verification covers the positive real-media path; the historical
observations below are preserved unchanged.

## Observed verification

Probe 2b correction: the new wrapped-resource regression failed first because
cleanup notes were lost. After correction, it and the existing resource-cause
test passed (2 passed, 131 deselected; both strict flags enabled). Translation
retains the identical primary resource cause and one bounded cleanup-count
note, redacting raw secondary exception details. The test includes oversized
sensitive cleanup text. Owner-reported Antigravity verification of 568 tests
predates this correction; final native verification remains pending.

Final bounded corrections: 24 selected evidence tests passed (108 deselected),
and 28 process streaming/lifecycle tests passed. Both strict capability flags
were enabled. The evidence selection was `expired_deadline or header_missing
or header_memory or mid_process or missing_budget or deadline or adapter_phase
or audio_sample_timeline or large_pts_observer`. The full native suite has not
been rerun after these corrections. Earlier suite counts below are historical.
Header tests now assert missing memory/evidence budgets and insufficient memory
reject before opening the file, preserving the original resource exception.

Codex ran the six-file focused command below with both strict flags set.
The final run reported 199 passed, zero failed and zero skipped. An earlier
run failed because the new FFmpeg test lacked a pytest import. The import was
fixed before the final run. The owner has not yet run the full native suite
for this implementation.

```powershell
& .\.venv-uv\Scripts\python.exe -B -m pytest -ra -p no:cacheprovider tests/test_media_decoded_evidence.py tests/test_media_decoded_evidence_ffmpeg.py tests/test_media_process_streaming.py tests/test_media_process_lifecycle.py tests/test_media_resource_contracts.py tests/test_media_evidence_contracts.py
```

The separate media regression run covering tools, validation, trim command,
execution, quality control, trim integration, fixtures, decoded helpers and
capability tests reported 361 passed. Native staging and filesystem tests
remain for the owner. The test suite's native ACL fixtures modify permissions
only on test-created directories under LOCALAPPDATA. Some tests create
links, start child processes or use loopback TCP. The media tests create
small synthetic files under pytest temporary directories.

The FFV1 video fixture has three frames at 25 Hz and endpoint 3/25 seconds.
The PCM WAV contains 1504 mono samples at 48000 Hz. The AAC fixture's
independent JSON probe reports 1024 skipped and 672 discarded samples,
with 2400 decoded presentation samples. Raw PCM is independently decoded
and checked. The NUT fixture has separate video and 1920-sample audio
streams. The streaming allocation test measured 2616 traced Python bytes
at its peak in a separate run. This is not a process memory measurement.

Ruff reports 59 repository findings and zero in the three new Python files.
Mypy with a unique temporary cache reports the existing 16 errors in six
files. Both diagnostics remain nonblocking. No new mypy errors were observed.
