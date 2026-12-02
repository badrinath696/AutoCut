
# Agent guidance

- Windows, local-first, Python modular monolith. Preserve decisions in docs/12-architecture-decisions.md.
- Support 8 GB integrated graphics: sequential heavy tasks, bounded sampling, disk cache, configurable models; no GPU requirement.
- Read overview, requirements, architecture, relevant modules/data flow and release criteria before implementation. Work in bounded tasks.
- EDL is independent of FFmpeg construction. Validate model output; never execute model-generated shell text.
- Preserve source media. Keep outputs/models/cache out of Git unless explicitly required.
- Do not install/download without an implementation task. Verify Python/Windows compatibility, maintenance, dependencies and licenses.
- FFmpeg build/codecs affect licensing. Record provenance; review before distribution.
- Use type hints, explicit time units, rational/integer authoritative timing, structured errors, adapters and deterministic tests.
- Report exact verification. Probe outputs; exit code alone is insufficient. Never claim unverified behavior.
- Documentation-only tasks do not change code, environment, models, or FFmpeg config. Mark open decisions.

## Documentation Writing Style

- Write project documentation in clear, natural, human-sounding English.
- Use simple, normal English for project descriptions, goals, features, workflows, setup instructions and general explanations.
- Use technical terminology when the subject requires it. Do not avoid important technical terms just to simplify the writing.
- Explain technical concepts when understanding them is necessary. Include their purpose, internal working, or interaction with other components where relevant.
- Do not add unnecessary technical explanations to ordinary sections.
- Prefer direct sentences and practical explanations over complicated vocabulary.
- Avoid generic AI-generated writing, marketing language, unnecessary jargon, repetitive explanations and exaggerated claims.
- Write like a developer documenting a real project they understand and are building.
- Explain what a component does, why it exists, and how it interacts with other components.
- Clearly distinguish implemented, tested, in-progress, planned and undecided functionality.
- Never invent implementation details, test results, performance claims or product capabilities.
- Keep documentation consistent with the actual code and accepted architecture decisions.
- Update related documentation when implementation changes an existing decision, workflow or interface.
- Keep explanations detailed enough to be useful without making them unnecessarily complicated.

The goal is documentation that a developer can understand, trust and maintain, not documentation that merely sounds impressive.
