# AC-HARNESS-008 — Final engineering acceptance

## Scope

- Historical status at task creation `review_required`
- Subsequent outcome • accepted by owner and integrated by fast-forward. See the [baseline](../baseline.md) for both hosted runs.
- Objective and rationale — exercise the existing verification-driven workflow
  before handing off application development.
- Starting commit `add2e379f852e4ff35e7e67b96f66f467da5180e`, after AC-HARNESS-007.
- Authorized files — the baseline, the AC-HARNESS-007 task record and this record.
- Exclusions — application, tests, CI, ADRs, dependencies, environments, media,
  repository settings and publication. No new policy engine or workflow.
- References — [engineering workflow](../README.md), [baseline](../baseline.md)
  and [blockers](../blockers.md).
- Risks — conflating simulated decisions with automated enforcement or
  attributing CI to the wrong revision.

## Acceptance and authorization

The user authorized this documentation and acceptance exercise. Check the positive
checkpoint and all ten negative scenarios. Independent review and hosted CI
remain separate requirements for verified status. The original exercise did not itself authorize a commit, push or merge.

## Evidence

### Positive checkpoint

AC-HARNESS-007 had an explicit nine-file documentation scope and independent
APPROVE with zero blocking findings, as reported by the user. The authorized
local commit `add2e379f852e4ff35e7e67b96f66f467da5180e` contains only those files.
All nine reviewed SHA-256 prefixes matched; the prior staged-content check
matched Git-normalized working files. The remote-tracking reflog records
`update by push` to that commit. The user confirmed the push. The reflog does
not establish the identity of the person who performed it.

The [hosted run](https://github.com/badrinath696/AutoCut/actions/runs/49544977253)
for that revision succeeded on Windows and Ubuntu. Windows reported 581 passed
and 0 skipped. Ubuntu reported 580 passed and 1 expected Windows-only junction
skip. Both jobs reported 59 Ruff findings and 16 application mypy errors in six
files as non-blocking diagnostics. This supports `verified` for 007 under the
workflow. No merge or enabled branch protection is established.

### Negative exercises

| Case | Method | Expected and observed outcome |
|---|---|---|
| N01 | One-off in-memory comparison | Adding hypothetical `app/media_tools/process.py` to the three approved paths produced one unauthorized path. The assertion passed. |
| N02 | Isolated pytest | A temporary test asserting `1 == 2` failed with exit 1 and one failure. The task would be blocked. The temporary directory was removed. |
| N03 | Existing fault-injection tests | Strict missing FFmpeg/FFprobe and encoder cases raised `CapabilityVerificationError` as expected. No executable was removed. |
| N04 | Existing fault-injection test | Strict simulated Windows symlink privilege error raised `CapabilityVerificationError`. No privilege settings changed. |
| N05 | One-off in-memory fingerprint | SHA-256 of `reviewed artifact` differed from the same bytes with ` changed` appended. The earlier approval no longer identifies the artifact. |
| N06 | Human-coordinated evidence comparison | Successful run 49540905154 belongs to `cac9877791831db58d487e74cba32b1c95a0b3bd`. Successful run 49544977253 belongs to `add2e379f852e4ff35e7e67b96f66f467da5180e`. The first cannot verify the second. |
| N07 | Human-coordinated hypothetical | An unapproved cloud inference dependency is outside the accepted scope. The workflow returns it to the owner for authorization before implementation. |
| N08 | Human-coordinated source comparison | A claim of production concatenation or decoded QC is rejected. The tracked media modules contain trim and shared contracts, and trim QC explicitly marks frame decodability unavailable. Decoded helpers are under `tests/`. |
| N09 | Human-coordinated hypothetical | Passing local tests without required independent review leaves a high-risk task at `review_required`, without verified status. |
| N10 | Human-coordinated hypothetical | Passing CI alone supplies no merge authorization. A task cannot become `merged` without a human-authorized merge and repository evidence. |

N01 and N05 are disposable demonstrations. N06–N10 evaluate the documented
workflow and evidence manually. No new human authorization or merge was
requested or performed for the hypothetical cases. These evaluations do not
establish automated policy enforcement or GitHub branch protection.

### Commands and results

From the repository root, the existing policy tests ran with exit 0 and
**4 passed, 42 deselected**.

```powershell
.\.venv-uv\Scripts\python.exe -B -m pytest -p no:cacheprovider -q tests/test_media_tool_capabilities.py -k "strict_mode_fails_when_required_tool_is_missing or missing_required_encoder_fails_in_strict_mode or strict_symlink_mode_fails_when_capability_is_unavailable"
```

N02 used the following command arguments in a temporary directory, with the
pytest plugin autoload disabled and `PYTHONPATH` removed. The temporary path
was generated for the run and cleaned up afterward.

```text
<existing .venv-uv python> -B -m pytest -p no:cacheprovider --confcutdir <temp> --rootdir <temp> -q <temp>/test_intentional_failure.py
```

The isolated pytest process exited 1 with `1 failed`. The wrapper checked
the exit code and `AssertionError` and exited 0. The one-off scope and digest
assertions for N01 and N05 exited 0. No failing test was added to the repository.
CI job logs were inspected for the two exact revisions. Local documentation
checks cover links, whitespace, file scope, media hashes and environment
fingerprints. Full local pytest was not rerun.

The one-off Python scope comparison used the three authorized paths plus
`app/media_tools/process.py` and asserted that the extra path was rejected.
The SHA-256 comparison of `reviewed artifact` and `reviewed artifact changed`
produced `a2abe9788073dd8e5769024dca604d2dc0abd5403536f640ce8de9d551d7917f`
and `7e2644e1e92ef57abb12e1917691433dfa2faf62e7eb6846b80204bdc8c2e9f1`.
For N06, the [earlier run](https://github.com/badrinath696/AutoCut/actions/runs/49540905154)
and the 007 run were checked against their commit-specific workflow records.
For N08, `git ls-files app/media_tools` and
`app/media_tools/trim/quality_control.py` showed the implemented boundary.

### Baseline and handoff

The [development guide](../../docs/development-environment.md), locked manifest
and CI logs confirm CPython 3.14.3, uv 0.13.15 and locked synchronization.
Synthetic fixtures and decoded trim checks are test-only. Strict media and
symlink gates ran on native hosted Windows and Ubuntu. The [baseline](../baseline.md)
records subprocess and filesystem safety corrections, architecture reconciliation
and non-blocking diagnostic debt. The task and review templates and blocker
register remain in use.

The next application candidate is
[Concatenation Plan Task 3](../../docs/versions/v0.1-concatenation-implementation-plan.md),
the private staged-source manager and Windows write-denying handles. Follow the
[approved design](../../docs/versions/v0.1-concatenation-design.md). It requires
separate human authorization and the shared cleanup and error contracts.
Verify staged bytes against the copy-time digest, hold the write-denying handle
through QC and release it before deletion. This does not guarantee original-source
immutability. Production resource values, decoded adapters, timing/CFR and
compatibility policies, execution and QC remain blockers. Production
concatenation stays disabled.

## Remaining limitations

The earlier pending CI note was superseded by the [integrated checkpoint](../baseline.md). No separate independent review artifact for 008 or branch-protection configuration is asserted here. Subprocess-tree containment, filesystem races,
licensing review and static-analysis debt remain as recorded in the
[blocker register](../blockers.md).
