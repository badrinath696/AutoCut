# AC-HARNESS-007 — Verification-driven agentic SDLC

## Scope

- Status `review_required`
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

Implementation is in the current working-tree diff. Local documentation
verification is recorded below. Independent review and hosted CI for these
changes are pending. The [baseline](../baseline.md) covers the prior checkpoint.

- `git diff --check` passed. Separate untracked-file checks found no trailing
  whitespace or missing final newlines.
- Local Markdown link validation checked 55 targets with no missing paths or
  anchors. All 12 baseline commit IDs exist in the local repository.
- All five historical media hashes and both virtual-environment configuration
  hashes matched the recorded values. Package inventories were inspected
  without installing or changing packages.
- The [hosted run](https://github.com/badrinath696/AutoCut/actions/runs/49540905154)
  verified the starting commit only. Full pytest was not rerun for this
  documentation change.
- Remaining work is independent review and separately authorized publication.
