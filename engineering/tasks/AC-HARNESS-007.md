# AC-HARNESS-007 — Verification-driven agentic SDLC

## Scope

- Status `verified`
- The objective is bounded implementation, independent review and evidence tracking.
- Starting commit `cac9877791831db58d487e74cba32b1c95a0b3bd`.
- The task depends on accepted AC-HARNESS-006 documentation reconciliation.
- Authorized scope includes `AGENTS.md`, `engineering/` Markdown, the PR template
  and a minimal README link.
- Exclude application code, tests, CI, dependencies, accepted ADRs, environments
  and private media. No external mutations or Git publication.
- Architecture follows the [accepted decisions](../../docs/12-architecture-decisions.md).
- Risks include conflicting rules and unsupported verification claims. Keep the
  workflow proportional and defer unresolved decisions to the owner.

## Acceptance and authorization

- Document roles, lifecycle, status transitions and correction rules.
- Provide complete task and review templates, baseline evidence and blocker links.
- Check scope, links, traceability and whitespace. Request independent review
  before any separately authorized commit.
- The owner authorized this documentation scope. Commit, push and merge require
  separate authorization.

## Evidence

Implementation was committed as
`add2e379f852e4ff35e7e67b96f66f467da5180e` after independent APPROVE with
zero blocking findings. The user authorized the commit and confirmed the push.
The remote-tracking reflog records an update by push to that revision.
All nine reviewed SHA-256 prefixes matched before commit, and staged blobs
matched Git-normalized working-tree content.

- `git diff --check` passed. Separate untracked-file checks found no trailing
  whitespace or missing final newlines.
- Local Markdown link validation checked 55 targets with no missing paths or
  anchors. All 12 baseline commit IDs exist in the local repository.
- All five historical media hashes and both virtual-environment configuration
  hashes matched the recorded values. Package inventories were inspected
  without installing or changing packages.
- The [hosted run](https://github.com/badrinath696/AutoCut/actions/runs/49540905154)
  verified the starting commit. Full pytest was not rerun locally for the
  documentation change.
- The [hosted run for the committed revision](https://github.com/badrinath696/AutoCut/actions/runs/49544977253)
  passed on Windows with 581 passed and 0 skipped, and Ubuntu with 580 passed
  and 1 expected Windows-only junction skip. Ruff reported 59 findings and
  application mypy 16 errors in six files on both jobs.
- The user accepted AC-HARNESS-007. Merge and branch protection are not
  established by this evidence.
