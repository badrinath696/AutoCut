# Verification-driven engineering

This directory records task scope, evidence and blockers. Product and architecture
decisions remain in the [accepted decisions](../docs/12-architecture-decisions.md)
and the relevant specifications. The [current status](../docs/current-status.md)
describes implemented functionality. Use the [baseline](baseline.md) for verified
revisions and the [blocker register](blockers.md) for open decisions and limits.

## Lifecycle

1. Define requirements, acceptance criteria and scope in a [task record](tasks/TEMPLATE.md).
2. Assess architecture and risk. Design independent tests before implementation
   for high-risk behavior. Return unresolved product or architecture choices to
   the human owner.
3. Obtain human authorization for the bounded task. Implement only the approved
   scope and collect local verification evidence.
4. Request [independent review](reviews/TEMPLATE.md) proportional to risk. Return
   failed checks or findings to bounded correction and repeat affected checks
   and review.
5. After approval, obtain authorization for commit and push. Check hosted CI
   against the exact revision. A human accepts the evidence and authorizes merge.
6. Update persistent task, baseline and blocker records with the accepted outcome.

Keep records short. A documentation change can use link, scope and whitespace
checks. The workflow does not require a full local suite for every small change
and does not waive mandatory hosted gates.

## Responsibilities

| Participant | Responsibility |
|---|---|
| ChatGPT | Planning, architecture reconciliation, task definition and evidence assessment |
| Codex | Bounded implementation and local verification |
| Antigravity | Read-only independent review unless separately authorized |
| Gemini Deep Research | Targeted external research when needed and authorized |
| GitHub Copilot | Auxiliary assistance |
| GitHub Actions | Automated verification on the configured events |
| Human owner | Scope and decision authorization, commit/push/merge authorization and final acceptance |

Agents cannot expand scope, authorize dependencies or change accepted architecture.
Implementers report evidence and failures without claiming independent approval.
Reviewers inspect the actual revision and diff, and leave implementation files
unchanged. Never fabricate results, conceal failures or weaken checks to pass.

## Status and evidence

| Status | Meaning |
|---|---|
| `proposed` | Scope is drafted and awaits authorization |
| `approved` | Human owner authorized the stated scope |
| `in_progress` | Authorized implementation is underway |
| `review_required` | Implementation and local evidence are ready for independent review |
| `blocked` | A finding, missing decision or failed required check prevents progress |
| `verified` | Independent review approved the identified revision and required hosted CI evidence is recorded |
| `merged` | Human-authorized merge is confirmed by repository evidence |

Record independent approval and hosted CI separately, with revision, commands,
results and limitations. A local approval alone does not mean verified or
merged. Corrections affecting reviewed behavior invalidate the earlier approval
for that scope. Record the new revision or diff and repeat
affected verification and review. Hosted results apply only to the tested revision.

Normally move from `proposed` to `approved` to `in_progress`, then to
`review_required`. A failed gate or unresolved decision moves the task to
`blocked`. Resume bounded correction after the owner resolves any required
authorization. Advance to `verified` only with independent approval and hosted
CI evidence for the revision, and to `merged` only after the authorized merge.

## Verification by risk

| Change | Expected evidence |
|---|---|
| Documentation | Check links, scope and whitespace, and compare claims with code and recorded evidence |
| Ordinary feature | Focused new and affected tests, relevant regression tests and independent review |
| High-risk production | Independent test design and review, deterministic negative tests, targeted regressions and relevant native-platform and real FFmpeg integration evidence |
| Dependency or architecture | Human approval first, compatibility, license and resource assessment, lock and regression verification as applicable |
| Release candidate | Required full suites and hosted CI, platform and packaging checks, license and release acceptance review |

Filesystem operations, subprocesses, media timing, resource limits, AI-generated
instructions and rendering correctness merit high-risk review. Select tests
for the affected behavior and record unavailable platform evidence. CI keeps its
mandatory test and capability gates. Ruff and mypy remain non-blocking diagnostics
until a separately approved migration policy changes them.

## GitHub conventions

Use a task-specific `codex/` branch and descriptive task-related commit messages.
Link a GitHub Issue to the repository task record when tracking needs it. Use the
[pull-request template](../.github/pull_request_template.md) and identify the
tested revision, review and CI run.
Keep issues and PRs linked to the task record for scope and evidence. Commit,
push and merge only with human authorization. Do not amend or rewrite shared
history without explicit authorization.

Desired future main-branch protections include required Windows and Ubuntu CI
checks, independent review and human-controlled merging. These are proposed
controls. Their repository settings have not been verified here. No settings
changes are made by this workflow document.

## Decision and evidence ownership

The owner sets product scope and authorizes implementation and integration separately. Record the decision, applicable revision, exclusions, independent evidence and any remaining blocker in the task record. Link [approved evolution decisions](../docs/evolution.md) and scope-specific contracts. The newest verified evidence determines implementation status. Escalate contradictions before changing an accepted contract. A model recommendation or CI pass cannot grant approval.
