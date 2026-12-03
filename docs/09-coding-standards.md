# Coding standards
These standards apply to maintained and new implementation code. They do not imply that every capability described in the project documents has been implemented.
- Type public interfaces and external/persisted schemas.
- Name units (`*_frame`, `*_pts`, `*_samples`, `*_seconds`); use integer/rational authoritative timing.
- Keep domain independent of UI, FFmpeg strings, and model SDKs; put I/O behind adapters.
- Cohesive functions, explicit errors, safe diagnostics, structured job/stage logs; avoid sensitive content logs.
- Validate explicit configuration; no hidden network activity. Version persisted schemas.
- Preserve sources; separate generated output. Never run arbitrary/model-produced shell/code.
- Justify dependencies and record licenses; avoid speculative frameworks.
- Update docs/tests with behavior; state only verification performed.

Formatter/linter choices and exact style limits await environment selection.
