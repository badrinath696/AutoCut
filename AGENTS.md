# Agent guidance

## Product direction — source of truth

AutoCut is an AI-first editor initially focused on interviews, podcasts and talking-head footage. Automatic first-draft generation is the primary workflow; users review and refine the result.

Users provide main footage and optional supporting assets and may provide a reference video. Reference-guided editing is a core capability, but reference input is optional. Analyze the reference separately into a structured Reference Editing Profile describing observable characteristics such as pacing, cut patterns, captions, transitions, framing and supported audio characteristics. Do not treat reference scenes, dialogue, music or frames as source assets unless separately imported. Do not promise exact creative reproduction.

Processing is local-first hybrid. Local operation remains supported; cloud is optional and never mandatory for the core workflow. Windows desktop first. Eddie AI is the primary workflow reference; CapCut, DaVinci Resolve and Premiere Pro are selective UX and technical references, not feature-parity targets.

Build a focused AI editor, not a complete professional editing suite. Prioritize automatic interview editing, reference-guided editing, draft correction and output reliability. Do not add features merely because another editor has them.

## Architecture and engineering constraints

- Python modular monolith; no microservices without demonstrated need.
- Preserve accepted architecture decisions recorded in `docs/12-architecture-decisions.md`.
- Support the initial 8 GB integrated-graphics system with sequential heavy tasks, bounded sampling, disk cache and configurable models; no GPU requirement or unmeasured speed claims.
- EDL is independent of FFmpeg construction. Validate model output; never execute model-generated shell text.
- Analyze source footage and reference independently; combine structured results only in editing intelligence.
- Reference profiles retain evidence, timestamps and confidence where available.
- Preserve source media. Timeline edits are non-destructive EDL/project changes; do not re-encode source for ordinary trim-boundary adjustments.
- Accurate rendering is the default. Stream-copy or smart-render only when it preserves requested semantics and does not silently weaken accuracy.
- Keep outputs, models and cache out of Git unless explicitly required.
- Do not install or download dependencies or models without an implementation task. Before selecting or adding tools, verify Python and Windows compatibility, maintenance status, dependencies and licenses.
- Review FFmpeg build and codec licensing implications, record provenance, and review before distribution.
- Use type hints, explicit time units, rational/integer authoritative timing, structured errors, adapters and deterministic tests.
- Report exact verification; probe outputs; exit code alone is insufficient. Never claim unverified behavior.
- Documentation-only tasks do not change code, environment, models or FFmpeg configuration; identify open decisions instead of resolving them.

## Coding-agent workflow

The [engineering workflow](engineering/README.md) defines the verification-driven
lifecycle, task records, review outcomes and authorization boundaries. Use its
task-specific checks in proportion to risk. Accepted architecture decisions
remain in `docs/12-architecture-decisions.md`.

### Planning and verification roles

- ChatGPT supports planning, architecture reconciliation, task definition and evidence assessment.
- Gemini Deep Research supports targeted external research when needed and authorized.
- GitHub Copilot provides auxiliary assistance. GitHub Actions runs automated verification.
- The human owner authorizes scope, decisions, dependencies, commits, pushes and merges, and accepts results.
- Codex implements the authorized task and reports local verification. Antigravity independently reviews read-only unless separately authorized.

Agents must preserve accepted decisions and stay within the authorized scope.
Return unresolved product or architecture choices to the owner. Do not fabricate
results, conceal failures, weaken checks or declare your own implementation
independently verified. Independent approval and hosted CI evidence are
separate requirements. See the workflow for correction and status rules.

### Codex — implementation agent

- Implement only the bounded task explicitly assigned by the user.
- Before implementation, read the project overview, product requirements, architecture, roadmap, relevant module responsibilities and data flow, and release acceptance criteria.
- Keep implementation tasks bounded.
- Do not independently expand scope or change accepted decisions.
- Keep changes within the requested module boundary; update tests and documentation when required.
- Report files changed, design choices, commands run, exact test results, limitations and unverified behavior.
- Never claim tests or operations that were not run.

### Antigravity — independent review agent

- Read-only reviewer unless the user explicitly assigns implementation.
- Inspect the actual diff and surrounding code; do not rely only on Codex's summary.
- Check correctness, edge cases, architecture, security, resource use, tests and documentation consistency.
- Run relevant tests independently when possible; state exact command/results or why unable.
- Report findings by severity with file/line, impact, evidence and suggested correction.
- Do not edit files, reformat unrelated code or broaden scope during review.
- Separate confirmed defects from risks, questions and future improvements.

### User decision authority

Product scope, architecture trade-offs, dependencies, cloud use and license-sensitive decisions require explicit user approval. ChatGPT supports learning, design and review; do not claim tools changed or verified files without evidence.

## Documentation writing style

Use clear, natural English and necessary technical terms. Prefer direct, practical explanations. Avoid marketing language, generic AI phrasing, needless jargon and repetition. Explain component purpose and boundaries. Clearly distinguish implemented, tested, planned and undecided functionality. Never invent implementation details, test results, performance claims or capabilities. Keep documentation consistent with code and accepted decisions.

## Handoff after harness acceptance

Read [the engineering baseline](engineering/baseline.md), [blockers](engineering/blockers.md) and [evolution register](docs/evolution.md) together. Check the actual revision before using historical results. A design approval permits planning only. Obtain scope-specific authorization before implementation or experiments. The next candidate is [009 staging](engineering/tasks/AC-HARNESS-009.md). Keep unrelated cleanup and research out of its scope.
