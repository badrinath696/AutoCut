# Engineering blockers and limitations

Use the [concatenation design](../docs/versions/v0.1-concatenation-design.md)
and [implementation plan](../docs/versions/v0.1-concatenation-implementation-plan.md)
for the detailed decision register and task dependencies. Production
concatenation remains disabled until its required decisions and gates are
implemented and verified.

| Classification | Item | Next action or boundary |
|---|---|---|
| Blocker | Production resource limits | Owner approves finite values and enforcement for each required dimension |
| Blocker | Private staging and Windows write-denying handles | Plan Task 3 implements and verifies staged-byte integrity and lock lifetime |
| Blocker | Production decoded-evidence adapters | Plan Task 4 implements bounded parsing and complete evidence. Test helpers do not supply it. |
| Blocker | Timing, CFR, endpoints and compatibility | Approve unresolved policies and implement fail-closed validators under Plan Task 5 |
| Blocker | Concatenation execution and output QC | Plan Tasks 6–9 require approved policies, staging and complete evidence |
| Release blocker | FFmpeg distribution and codecs | Review build provenance and licenses before distribution |
| Accepted limitation | Subprocess trees | Cleanup is bounded. Descendants retaining handles can outlive it. OS-level containment needs a separate decision. |
| Accepted limitation | Filesystem concurrency | Rollback identity check and unlink can race with external replacement. Arbitrary adversarial mutation is unsupported. |
| Engineering debt | Static diagnostics | 59 Ruff findings and 16 mypy errors in six files at the [baseline](baseline.md). Keep visible until an approved migration. |
| Environment limitation | Platform tools | Windows symlinks need privilege. Ubuntu FFmpeg packages and hosted images can change. |

Track approved resolutions in the relevant task record and update this register
when evidence changes. Concatenation Plan Task 3 is the next application
implementation candidate after AC-HARNESS-008, subject to separate human
authorization. This register does not authorize implementation or resolve policy.

## Follow-up work and boundaries

The [Task 3 design](tasks/AC-HARNESS-009.md) settles the staging dimensions and native platform policy. Implementation, native verification and production numeric limits remain open. Before production evidence adapters, investigate cancellation near EOF, process waiting and finalization. Treat those windows as review findings pending reproduction. Evaluate trim result overlap before adding callers. Consider lifecycle and publication reuse under separate regression-tested tasks. Keep all of this maintenance outside 009.

The project tree snapshot in `project_structure.txt` is historical and incomplete. Use actual tracked paths. Decide separately whether to refresh or retire that snapshot.
