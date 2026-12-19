# Accepted engineering baseline

## Integrated harness checkpoint • 15 December 2026

The owner fast-forwarded main from `03112689aedd18d6e3393a459851718232ed1f88` to [b874898](https://github.com/badrinath696/AutoCut/commit/b8748989b3fedee2926181e90defeb2dba6995cc). The owner reported a clean working tree. The acceptance branch [run](https://github.com/badrinath696/AutoCut/actions/runs/49548802477) and [main run 7](https://github.com/badrinath696/AutoCut/actions/runs/49549645440) succeeded at that revision.

| Main job | Tests | Non-blocking diagnostics per job |
|---|---|---|
| [Windows 2025](https://github.com/badrinath696/AutoCut/actions/runs/49549645440/job/152560105586) | 581 passed | 59 Ruff findings, 16 mypy errors across six application files |
| [Ubuntu 24.04](https://github.com/badrinath696/AutoCut/actions/runs/49549645440/job/152560106215) | 580 passed, one Windows junction skip | 59 Ruff findings, 16 mypy errors across six application files |

Required tests and media and symlink capability checks remain blocking. The owner accepted the harness. These results apply only to the linked revision. They do not certify later documentation, staging or general rendering.

## Earlier checkpoints

The accepted documentation checkpoint is
`cac9877791831db58d487e74cba32b1c95a0b3bd`. The
[hosted CI run](https://github.com/badrinath696/AutoCut/actions/runs/49540905154)
completed successfully for that revision. Windows reported 581 passed, 0 skipped.
Ubuntu reported 580 passed, 1 expected Windows-only junction skip. Both jobs
reported 59 Ruff findings and 16 mypy errors in six application files as
non-blocking diagnostics. Required tests and media/symlink capability gates remain
blocking. The local Windows baseline of 575 passed, 6 symlink-privilege skips
belongs to `d772ebae187a0458f315c23c44a9d71bdae19c2f`.

AC-HARNESS-007 was independently approved and committed as
`add2e379f852e4ff35e7e67b96f66f467da5180e`. The
[hosted run](https://github.com/badrinath696/AutoCut/actions/runs/49544977253)
passed on that revision. Windows reported 581 passed, 0 skipped. Ubuntu reported
580 passed, 1 expected Windows-only junction skip. Ruff reported 59 findings
and application mypy reported 16 errors in six files. Both diagnostics remain
non-blocking. The remote-tracking reflog records an update by push to this
revision. The user confirmed the push and acceptance. No merge is recorded here.

The [008 task record](tasks/AC-HARNESS-008.md) retains the local exercise. See the integrated checkpoint above for subsequent hosted evidence.

## Accepted checkpoints

| Area | Revision | Evidence and boundary |
|---|---|---|
| Repository hygiene | `c2b156865cad192f6fd580441293a63d678b31f7` | Generated root media untracked and ignored. Local copies preserved. |
| Resource and evidence contracts | `03112689aedd18d6e3393a459851718232ed1f88` | Shared contracts and accounting, with injected limits |
| Locked environment | `216a855f8a0d1b8fb45554c0b85b81eb20ecc101` | CPython 3.14.3, uv 0.13.15 and locked wheel-only setup |
| Strict capability policy | `cd0cb20f374d8dcd08f625c69c108c754a0b4d75` | Media and symlink verification policies |
| Synthetic fixtures | `06036b244695b1479476bf14e5a35b10ef807f79` | Deterministic test fixtures and contracts |
| Subprocess lifecycle | `7acce9e9ce6cc99b4c8f7407219dcb13da1fa1b9` | Bounded cleanup, primary errors and reader ownership |
| Decoded trim tests | `505ac298538e4691bd2a03199d8d9148aab1d1e7` | Test-only decoded verification helpers |
| Filesystem verification | `b00af1d6a707a2d48187f321997f81c11cd35108` | Real identity and publication tests |
| CI automation | `50a189f5f271513a44720f99482101b13494401d` | Pinned actions, checksums and mandatory capability gates |
| Audio test correction | `433b510d484d45b5c1da61a5ae6932b5f5a3ad3b` | Cross-build tone analysis correction |
| Trim path safety | `d772ebae187a0458f315c23c44a9d71bdae19c2f` | Fail-closed path validation and rollback |
| Architecture reconciliation | `cac9877791831db58d487e74cba32b1c95a0b3bd` | Documentation reconciliation |
| Engineering governance | `add2e379f852e4ff35e7e67b96f66f467da5180e` | Independent approval and hosted CI recorded above |

These revisions identify changes, and their individual tests are not inferred
from the latest run. See the [CI guide](../docs/ci-verification.md) and
[environment guide](../docs/development-environment.md) for commands and gates.
