# AC-HARNESS-009-T • independent test design

Design only. No case has a recorded 009-I result. The [approved contract](AC-HARNESS-009.md) controls. The rows below preserve the earlier design inputs and alternatives with spacing normalized. Resolve alternatives by the cause under D01. In particular a verified mismatch is INVALID_OUTPUT, unsupported locking is TOOL_UNAVAILABLE and actual lock acquisition failure is PROCESS_FAILED.

## Coverage added by the approved contract and safety review

| Check | Observation required |
|---|---|
| Limits | Omit each of the six dimensions in turn. Expect rejection before copying. Exercise exact limits and one-unit overflow with independent accounting. |
| Time | Expire JOB_WALL_MS during copy and during locked rehash. Observe timeout with no unverified path exposed. Cancel separately during rehash. |
| Capacity | Simulate insufficient initial free space and exhaustion after a successful check. Inspect partial-write accounting and cleanup. |
| Identity | Stage A, B, A and valid aliases in order as independent copies. Reject destination aliases and changed opened-file identity. |
| Isolation | Reject unsupported storage, unsafe root permissions and unsafe reparse paths. Replace the owned directory during cleanup and verify unrelated files survive. |
| Disposal | Force close failure and deadline expiry. Attempt remaining safe releases, report incomplete cleanup and preserve the primary failure. |

## Approved decision overrides and failure precedence

Use this table with 009-D when deriving test expectations. The historical rows below preserve earlier alternatives for traceability. Each assertion must select the outcome for the injected cause.

| Historical case | Controlling expectation |
|---|---|
| T3-RES-03, T3-CLN-01 | Cancellation during copy or protected rehash → CANCELLED. Expiry of JOB_WALL_MS or primary expiry of CLEANUP_DEADLINE_MS → TIMEOUT. Record incomplete cleanup and remaining resources. An ordinary primary filesystem cleanup failure → PROCESS_FAILED. If another failure already occurred, keep its category and attach the cleanup failure or expiry as a secondary diagnostic. |
| T3-STG-03 | A completed comparison proving a digest mismatch → INVALID_OUTPUT. A filesystem failure preventing comparison → PROCESS_FAILED. Neither exposes an unverified path. |
| T3-STG-04 | Proven invalid source identity → INVALID_ARGUMENT. An operational filesystem failure → PROCESS_FAILED. Do not infer absence from an inspection error. |
| T3-STG-05 | An interrupted write, short write or disk-full I/O failure → PROCESS_FAILED. A completed staged copy with a proven digest mismatch → INVALID_OUTPUT. Preserve the first failure during cleanup. |
| T3-RES-01, T3-RES-02 | Omit each mandatory dimension separately. Preserve ResourceNotBudgetedError at the resource boundary. Missing configuration and invalid input are distinct from measured byte overrun → OUTPUT_LIMIT. For clip count, test one extra occurrence, never one extra byte. Preserve resource-limit semantics and settle any unspecified public translation before implementation. |
| T3-XPL-01, T3-WIN-02 | Unsupported mandatory locking → TOOL_UNAVAILABLE. Supported native mechanism fails to acquire protection → PROCESS_FAILED. No advisory fallback. |

### Deferred integration overrides

The approved concatenation design controls the two historical integration cases. Neither belongs to Task 3 implementation.

- **INT-T8-01** — Complete QC, release all staged handles and remove required staged inputs before publication. If required staging cleanup fails, block publication, attempt safe temporary-output removal and report any residual resources. Keep the primary cause.
- **INT-T8-02** — First confirm successful required staging cleanup and publication. Inject failure only in a remaining auxiliary cleanup operation. Assert a warning and the actual published destination. The historical phrase “final staging cleanup fails” must never be used to postpone mandatory staged-input removal until after publication.

## Historical 009-T matrix • 22 Task 3 cases and two deferred integration cases

#### **Mandatory Task 3 acceptance tests**

| Test ID | Spec / Ref | Initial Conditions | Operation | Expected Result | Failure Classification | Method | OS | Proposed Module |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `T3-VAL-01` | Plan T3 / Design Req | 2+ valid regular readable media files, nonexistent destination under valid dir | Stage inputs with injected budget | Staged paths returned; sources untouched | `—` | Unit / real FS | All | `tests/test_media_staging.py` |
| `T3-VAL-02` | Design Req (`>=2`) | `0` or `1` source path | Validate/stage request | Rejects before copying/mkdir | `INVALID_ARGUMENT` | Unit | All | `tests/test_media_staging.py` |
| `T3-VAL-03` | Design Input Val | Missing source path | Attempt staging | Rejects before temp staging copy | `MEDIA_NOT_FOUND` | Unit / FS | All | `tests/test_media_staging.py` |
| `T3-VAL-04` | Design Input Val | Empty (`0` B), directory, FIFO/special source | Attempt staging | Rejects before copying | `INVALID_ARGUMENT` | Unit / FS | All | `tests/test_media_staging.py` |
| `T3-VAL-05` | Design Lifecycle | Existing file/dir/dangling symlink at `output_path`; missing/non-dir `output.parent` | Attempt staging | Fails closed; destination untouched | `INVALID_ARGUMENT` | FS + symlink gate | All (symlink gated) | `tests/test_media_staging.py` |
| `T3-VAL-06` | Design Lifecycle | Relative/abs/Unicode/space paths; case variants; hard-link/symlink/junction aliases | Validate source vs destination alias | Alias detected & rejected; valid Unicode/spaces accepted | `INVALID_ARGUMENT` | Real FS (junction/link gated) | All / Win | `tests/test_media_staging.py` |
| `T3-VAL-07` | AC-HARNESS-005B pattern | `stat()`/`lstat()`/`samefile()`/`normalize_path` raises `PermissionError` or unexplained `ENOTDIR` | Attempt path/identity validation | Fails closed (never treats error as "different" or "missing") | `INVALID_ARGUMENT` | Fault injection | All | `tests/test_media_staging.py` |
| `T3-STG-01` | Design Safe Lifecycle | Multi-chunk source (`> 2x` copy chunk size), known SHA-256 | Streamed copy + handle rehash | Staged bytes & exposed digest match independent SHA-256 | `—` | Unit / real FS | All | `tests/test_media_staging.py` |
| `T3-STG-02` | Design Plan T3 | Multiple clips sharing identical filename (`a/clip.mp4`, `b/clip.mp4`); two concurrent/sequential sessions | Stage both; inspect dirs | Unique per-job staging dirs & non-colliding staged filenames via `xb` | `—` | Unit / real FS | All | `tests/test_media_staging.py` |
| `T3-STG-03` | Design Integrity | Staged file corrupted/altered between copy completion and handle rehash (fault hook) | Acquire lock & verify digest | Rejects digest mismatch; staged path never exposed; temp cleaned | `INVALID_OUTPUT` / `PROCESS_FAILED` | Fault injection | Win | `tests/test_media_staging.py` |
| `T3-STG-04` | Design Integrity | Source replaced/deleted between preflight & copy open (`st_ino`/identity mismatch) or staged file missing/swapped before lock | Attempt copy / lock acquisition | Fails closed; unverified path never exposed | `INVALID_ARGUMENT` / `PROCESS_FAILED` | Fault injection | All / Win | `tests/test_media_staging.py` |
| `T3-STG-05` | Design Failure Paths | Partial copy interrupted (`OSError`, short write, simulated `ENOSPC`), mid-list failure on source #2 | Stage multi-clip batch | Primary error preserved; partial staged #1 & #2 & dir cleaned; sources untouched | `PROCESS_FAILED` / `INVALID_OUTPUT` | Fault injection | All | `tests/test_media_staging.py` |
| `T3-STG-06` | Design & Plan T3 | External source bytes modified *during* copy in simulated external-race test | Documented contract assertion | Verify staged bytes match *copied* SHA-256 without falsely claiming original source locking | `—` | Unit / contract | All | `tests/test_media_staging.py` |
| `T3-WIN-01` | Plan T3 Windows Lock | 2+ staged clips on NTFS | Acquire `CreateFileW` read-shared locks; attempt `open(rb)`, `open(r+b)`, `open(wb)`, `unlink`, `rename`, `os.replace`, raw `GENERIC_WRITE`, hard-link sibling write | Concurrent reads succeed; all writes/truncates/deletes/renames fail (`Errno 13` / `WinError 32` / `5`); multi-handles coexist | `WinError 32` / `5` | Native Windows | Windows | `tests/test_media_staging.py` |
| `T3-WIN-02` | Plan T3 Fail-Closed | File already opened with write access (`open("r+b")`) or lock helper fails | Attempt lock acquisition | Fails closed; staged path not exposed; staged file cleaned | `PROCESS_FAILED` | Native Windows | Windows | `tests/test_media_staging.py` |
| `T3-WIN-03` | Plan T3 Release | Locked staged files held by session | Close/exit staging session | All handles closed first; `unlink` & `rmdir` succeed afterward | `—` | Native Windows | Windows | `tests/test_media_staging.py` |
| `T3-FFM-01` | Design & Task 15 | 2 deterministic synthetic lavfi fixtures staged & locked under `CreateFileW` | Run real `ffprobe` & `ffmpeg -f null -` against staged paths while concurrent write/unlink tested | Tools exit `0` with expected streams; concurrent write/unlink denied; SHA-256 unchanged; cleanup succeeds after release | `—` | Real FFmpeg/FFprobe (`AUTOCUT_REQUIRE_MEDIA_TOOLS=1`) | Windows | `tests/test_media_staging_ffmpeg.py` |
| `T3-RES-01` | Plan T1 & T3 | Injected `ResourceBudget` missing required dimension (`STAGED_SOURCE_BYTES` / `AGGREGATE_STAGED_SOURCE_BYTES` / `CLEANUP_DEADLINE_MS` / etc.) | Attempt staging | Fails closed before copying (`ResourceNotBudgetedError` mapped/raised) | `INVALID_ARGUMENT` | Unit | All | `tests/test_media_staging.py` |
| `T3-RES-02` | Design Inventory | Exact-limit vs limit `+ 1` byte (per-clip, aggregate staged, clip count, peak temp disk) | Stage matching & 1-byte-over clips | Exact passes; `+1` fails *before* exceeding disk write budget; counters remain consistent | `OUTPUT_LIMIT` / `INVALID_ARGUMENT` | Unit | All | `tests/test_media_staging.py` |
| `T3-RES-03` | Design Bounded Cancel | `cancel_event` set between copy chunks, or `CLEANUP_DEADLINE_MS` expired during cleanup | Stage / cancel / clean | Cancellation halts before next chunk & cleans up; cleanup expiry emits structured error/note with remaining-resource state | `CANCELLED` / `PROCESS_FAILED` | Unit / fault injection | All | `tests/test_media_staging.py` |
| `T3-CLN-01` | Plan T3 Cleanup | Fail during copy #2, lock, digest, or cancellation + simultaneously fail handle `CloseHandle` or `unlink` / `rmdir` | Abort session & inspect error + disk | Releases remaining handles first; preserves primary error with cleanup diagnostics (`__notes__`); zero deletes outside staging dir | Primary error + notes | Fault injection | All | `tests/test_media_staging.py` |
| `T3-XPL-01` | Cross-Platform Safety | Non-Windows host or forced POSIX lock check without approved non-Windows lock policy | Attempt staging | Fails closed rather than falling back to advisory `flock` | `PROCESS_FAILED` / `TOOL_UNAVAILABLE` | Unit / monkeypatch (`sys.platform`) | All | `tests/test_media_staging.py` |

#### **Later concatenation integration tests (out of Task 3 implementation scope, deferred to Tasks 6–8)**

| Test ID | Integration Target | Condition & Operation | Expected Result |
| --- | --- | --- | --- |
| `INT-T8-01` | Task 8 Pre-pub Cleanup | FFprobe/FFmpeg/QC run on locked staged paths; staging cleanup fails *before* no-clobber publication | Publication is blocked, temporary output removed, destination remains absent, primary cleanup error raised |
| `INT-T8-02` | Task 8 Post-pub Warning | Publication succeeds after QC & lock release; final staging cleanup fails | Result reports published destination truthfully with non-empty cleanup warnings (never claims destination is absent) |


The two INT-T8 cases belong to downstream integration. They must not expand the staging implementation scope.
