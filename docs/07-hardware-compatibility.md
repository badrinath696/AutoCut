# Hardware compatibility
Owner-provided setup: Windows 11, Dell Vostro 3420, i3-1115G4, 8 GB RAM, Intel UHD, ~34 GB free C: at setup, Python 3.14.3, Git 2.52, FFmpeg/FFprobe 9.1. `.venv` exists; NumPy/Pydantic/Pytest reportedly installed. Not benchmarked/independently verified here.

No GPU requirement. Use CPU options, sequential heavy stages on constrained profile, bounded workers/frame batches, configurable model/sampling, disk cache and no whole-video RAM. Detect hardware/capability and permit override. Model downloads must be explicit with source/size/license. Provide cache location/cleanup; never silently delete deliverables.

| Policy profile (not measured spec) | System | Policy |
|---|---|---|
| Constrained | 8 GB CPU/iGPU | smaller/quantized models, serial heavy stages, conservative sampling |
| Standard | 16 GB, stronger CPU/modest GPU | optional larger models, bounded parallel decode |
| Accelerated | 32 GB + supported GPU | accelerate only when detected/memory allows |

Set minimum specs only after tests. Matrix: CPU-only, integrated/dedicated GPU when supported, low disk/memory, missing tool/model, mixed formats. Performance reports state machine/settings/fixtures.
