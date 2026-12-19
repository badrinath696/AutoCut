# Technology decisions and evaluation
This is a technology evaluation. The [development guide](development-environment.md) and `uv.lock` record the tested Python 3.14.3 and uv 0.13.15 environment. Recheck platform support, wheels, maintenance, dependencies and licenses when adopting additional tools.
| Candidate | Role / alternatives | Trade-off/status |
|---|---|---|
| Python | Application / C#, C++ | Chosen; CPython 3.14.3 tested in development and CI. Packaging remains open. |
| FFmpeg/FFprobe | Media / GStreamer, OS codecs | Chosen direction; build/codecs affect license. |
| whisper.cpp | ASR / faster-whisper, Vosk | Preferred candidate only; CPU quantization possible; model memory/latency vary; audit model terms separately. |
| PySceneDetect | Scenes / OpenCV heuristics, TransNetV2 | Candidate; BSD-3-Clause, docs currently say Python >=3.10. |
| OpenCV | Frames / Pillow, imageio, FFmpeg | Candidate; native package size and conflicting wheel variants. |
| NumPy | Numerics / built-ins | Reported installed; verify wheel support. |
| Pydantic | Schemas / dataclasses, jsonschema | Chosen for current contracts; pinned in the lockfile. Persisted-schema migration policy remains open. |
| SQLite | Project metadata / JSON, other DB | Chosen direction; no service, migrations/concurrency needed. |
| Pytest | Tests / unittest | Chosen for the locked development environment. |
| PySide6 | UI / WPF, Tk, webview | Evaluate only; Qt; Community LGPL/GPL options require packaging compliance. |
| FastAPI | Future API / Flask/no API | Deferred until API need. |
| React | Future web UI / Qt | Deferred; separate JS toolchain. |

Select Python compatible with complete Windows dependency/packager set, not just global interpreter. Record versions and tested range upon adoption. Maintain notices/SBOM for code, binaries, codecs, weights. FFmpeg default is LGPL but optional components may be GPL; inspect build. PySide6 Community offers LGPL/GPL and commercial terms. PySceneDetect states BSD-3-Clause. This is not legal advice; public binaries require review.

Sources: [FFmpeg legal](https://www.ffmpeg.org/legal.html), [Qt licensing](https://doc.qt.io/qtforpython-6/commercial/index.html), [PySceneDetect requirements/license](https://www.scenedetect.com/download/), [whisper.cpp](https://github.com/ggml-org/whisper.cpp).

## Development and distribution decisions

The current development baseline verifies CPython 3.14.3 with uv 0.13.15. Recheck wheels, native runtimes, licensing and packaging for each proposed model or desktop stack. No database, UI toolkit, ASR model, LLM or cloud vendor is selected by the evolution decisions. Compare candidates on a representative fixture with failure behaviour and resource costs recorded.
