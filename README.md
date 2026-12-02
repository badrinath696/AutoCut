# AutoCut AI

Planned Windows desktop application that turns raw footage, B-roll, narration and optional reference video into a reviewable, editable first draft. Local-first, human-reviewed, and built as a Python modular monolith.

**Status:** documentation foundation only; application behavior is not claimed. See [current status](docs/current-status.md).

Deterministic media tools own probing, time calculations, validation and rendering. Speech/vision models provide evidence; rules, scoring and optional LLM reasoning propose decisions. A validated, versioned EDL separates editorial decisions from FFmpeg execution. Preserve originals and support hardware without requiring a GPU.

## Repository
`app/` future source; `data/{input,output,cache,models}/` local ignored data; `docs/` specifications; `scripts/` utilities; `tests/` future tests.

Read [overview](docs/00-project-overview.md), [requirements](docs/01-product-requirements.md), [architecture](docs/02-system-architecture.md), [technology evaluation](docs/03-technology-decisions.md), [v0.1 criteria](docs/versions/v0.1-media-foundation.md), and [v0.2 criteria](docs/versions/v0.2-audio-and-speech.md). Follow [AGENTS.md](AGENTS.md).

Do not install dependencies based on this documentation. Python 3.14.3 exists but project interpreter choice awaits Windows dependency/packager compatibility. Keep it installed. Project license is undecided; public distribution needs license review, including FFmpeg build/codecs and model weights.
