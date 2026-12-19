# AI, technology and computing evolution

**Owner-approved planning policy, 19 December 2026; candidates are not adopted dependencies.** See [existing technology decisions](03-technology-decisions.md), [development environment](development-environment.md), [hardware](07-hardware-compatibility.md), [architecture decisions](12-architecture-decisions.md) and [evolution register](evolution.md).

## Retained baseline and compatibility

The verified development baseline is CPython 3.14.3 x64, uv 0.13.15, Pydantic 2.14.4, pytest 9.2.0, Ruff 0.17.7 and mypy 2.4.1. FFmpeg and FFprobe are external tools, not Python manifest dependencies. Preserve the locked wheel-only procedure and existing non-blocking diagnostics; no package upgrade, interpreter change, native build or model download is authorized. CPython 3.14 package availability is encouraging, not application compatibility.

Historical R7.4 public artifact inspection found Windows x64 wheels for [PyTorch 2.16.0](https://pypi.org/project/torch/2.16.0/), [ONNX Runtime 1.32.0](https://pypi.org/project/onnxruntime/1.32.0/), [CTranslate2 4.8.3](https://pypi.org/project/ctranslate2/4.8.3/) (standard cp314, not only free-threaded), and a stable-ABI wheel/compatible Python metadata for [PySide6 6.12.1](https://pypi.org/project/PySide6/6.12.1/). These are time-stamped examples, not pins, provenance approval, benchmarks or adoption evidence. Indexed support documentation may disagree with registry artifacts; revalidate exact versions, full transitive resolution, standard interpreter ABI, platform and runtime, execute a bounded test in an isolated environment, then test packaging. A future incompatible model may justify a controlled separate inference worker, not an automatic rewrite or downgrade.

## Responsibilities and technology candidates

Retain a Python modular monolith and controlled media adapters; place new responsibility where a concrete consumer needs it, not in empty packages. Keep evidence, proposals and accepted decisions distinct. Deterministic code owns identity, timing, paths, operation capabilities, constraints, validation, rendering and QC; models may produce inspectable evidence and proposals only. Neither a successful inference nor schema-valid JSON proves editorial correctness. Never execute unchecked model-generated command text.

| Responsibility | Candidate(s) and direction | Decisive test / boundary |
|---|---|---|
| Media foundation | Retain FFmpeg/FFprobe; selective PyAV frame/PTS evaluation, GStreamer or Qt Multimedia interactive evaluation if needed; native acceleration only after profiling | Existing exact timing, safety and verified media contract; avoid redundant engines |
| Speech (v0.2) | Preferred whisper.cpp; compare faster-whisper/CTranslate2, reference Whisper and Vosk as relevant | Same licensed fixtures: WER/CER, mapping/timing, silence hallucinations, language/error cases, CPU/RAM and cancellation; no vendor benchmark alone |
| Speech observations | Deterministic quiet-span/DSP baseline; Silero VAD, pyannote.audio diarization, independent alignment candidates | Observations not deletion; diarization does not infer real-world identity; weights/gating/telemetry review |
| Scenes and frames (v0.3) | PySceneDetect conventional baseline, OpenCV/NumPy; compare TransNetV2 if necessary | Annotated boundaries, fast motion/fades, bounded decoding, quality and resource measurements |
| Retrieval and narrative | OpenCLIP visual embeddings, Sentence Transformers text embeddings, simple feature/ranking rules first | Relevance and false retrieval against annotations; similarity is not meaning equivalence or proof |
| Optional textual reasoning | llama.cpp with suitable Qwen/Gemma/Llama/Mistral family model candidates, Transformers/PyTorch for evaluation | Structured-output contract, factual source links, instruction conflicts, uncertainty, memory/context cost; compare rules |
| Multimodal reasoning | Qwen vision-language family or other video/vision models; optional Gemini video API after remote approval | Labelled actions/events and visual reasoning; sampled content is not frame-accurate verification; no provider lock-in |
| Portable inference | ONNX Runtime for suitable exports, OpenVINO or vendor backends where warranted; PyTorch for research; future vLLM GPU serving candidate | Test operator coverage, numerics, fallback semantics, resource use and deployment, not just export success |
| Optimization | Rule scores, dynamic programming, beam search, graph algorithms, OR-Tools CP-SAT candidate | Explicit hard/soft constraints, rational-to-integer time domain where applicable, infeasible/unknown/timeout distinguished; independent candidate validator |
| Storage | SQLite leading candidate for project metadata; filesystem media/models/cache; versioned structured EDL and revision records | Transactions, migration, concurrency, recovery, portable archive and relinking; no large media blobs or remote service requirement; WAL/backup implications |
| Desktop UI | PySide6 leading candidate (Qt Widgets vs QML); compare native UI/webview only when needed; packaging evaluation | Synchronized preview, virtualized timeline, accessibility/keyboard, resource use, Qt deployment and license; UI cannot own domain logic |
| Professional interchange | OpenTimelineIO and individually evaluated FCPXML/FCP7 XML/AAF/CMX or target adapters | Target build round-trip fidelity and supported-property report; canonical EDL retained, missing identity means uncertainty |
| Multilingual | IndicConformer, IndicTrans2 and alternatives versus multilingual Whisper | Native/script and code-switch fixtures, timing, meaning, consent; language coverage alone is not superiority |
| Audio restoration | FFmpeg DSP, RNNoise, Demucs baseline and maintained alternatives, beat analysis | Artifact and sync evaluation; research maintenance/weight review |
| Visual enhancement | Conventional stabilization/color/reframe; OpenColorIO evaluation, SAM 2, Real-ESRGAN and maintained alternatives | Temporal consistency, original preservation, resource limits, distinguish generated/modified content and consent where relevant |
| Connected services | FastAPI, PostgreSQL, object storage, managed queues/auth, optional React review, containers/monitoring only if justified | Stable versioned interfaces, no required service for core editing, security/consent, cost, sync/recovery and independent result validation |

All entries other than previously accepted tools are candidates, not implementation selections. No new model, numerical limit, provider, license or dependency version is selected here. See [FFmpeg filters](https://ffmpeg.org/ffmpeg-filters.html), [whisper.cpp](https://github.com/ggml-org/whisper.cpp), [faster-whisper](https://github.com/SYSTRAN/faster-whisper), [PySceneDetect](https://www.scenedetect.com/docs/latest/api/detectors.html), [OpenCLIP](https://github.com/mlfoundations/open_clip), [llama.cpp grammar](https://github.com/ggml-org/llama.cpp/tree/master/grammars), [OR-Tools CP-SAT](https://developers.google.com/optimization/cp/cp_solver), [Qt for Python](https://doc.qt.io/qtforpython-6/), [OTIO adapters](https://opentimelineio.readthedocs.io/en/latest/tutorials/adapters.html), [SQLite WAL](https://www.sqlite.org/wal.html) and [FFmpeg licensing](https://www.ffmpeg.org/legal.html) for starting references. Recheck primary sources before adoption. A solver's sufficient conflicting assumptions do not automatically prove inclusion-minimal conflict.

## Computing policy

The current 8 GB integrated-graphics Windows machine is an initial through-v1 development target, not a permanent constraint, measured minimum, or reason to reject future value. Candidate 16 GB standard, 32 GB accelerated and larger workstation profiles are example evaluation environments only. Later local GPU, CPU/GPU hybrid, consented remote inference/rendering and dedicated training resources are possible. Assess specific workloads and supported hardware (CPU, CUDA, suitable ROCm, Vulkan, OpenVINO, Windows ML/DirectML, future Metal) through capability-aware adapters; do not promise universal support. DirectML documentation describes sustained engineering and directs new Windows inference development toward WinML; verify at adoption ([official reference](https://onnxruntime.ai/docs/execution-providers/DirectML-ExecutionProvider.html)).

A job planner should measure and enforce the declared memory/disk/time budget, sequence heavy work, manage model availability without silent downloads, cache by versioned identity and retain deterministic output validation. An unexpected backend failure must not silently change semantics or upload local footage. Before optional remote service use, review transmitted fields, credentials, consent, cost estimates and limits, provider retention, training/use terms, access, interruption recovery, local alternative and result-validation contract. These are future requirements, not an authorization to deploy.

## Training and data policy

Reuse suitable pretrained models, structured instructions, retrieval and ranking before evaluating fine-tuning. Compare against simpler methods on representative independent fixtures. Training or original model development requires a separately justified research question and permissions. Separate training, validation and held-out tests; record source rights, provenance, human annotations and accepted/rejected decisions. No automatic customer footage collection, provider training, preference learning beyond controlled editable settings or voice cloning is authorized.

## Technology acceptance gates

| Gate | Evidence required before adoption |
|---|---|
| TECH-G01 | Maintenance, provenance, exact versions and hashes |
| TECH-G02 | Code, binary, codec, weight, data and distribution/license rights; appropriate review before public packaging |
| TECH-G03 | Complete compatible wheel/native/runtime/driver requirements |
| TECH-G04 | Separately authorized isolated install; no silent runtime downloads or dependency changes |
| TECH-G05 | Independent functional and malformed-input correctness tests |
| TECH-G06 | Representative task accuracy, uncertainty and baseline comparison |
| TECH-G07 | Named hardware/profile, peak memory, storage, wall time, cancellation latency and actual cost if remote |
| TECH-G08 | Failure, timeout, interruption, cleanup and recovery evidence |
| TECH-G09 | Integration, regression and packaging/distribution evidence as applicable |
| TECH-G10 | Independent review, bounded owner approval and recorded adoption rationale |

Do not claim a stage passed merely from a published wheel, paper benchmark or tool exit code. Compare actual behavior before setting thresholds. No production license clearance, minimum hardware requirement or model benchmark is certified by R7.4.
