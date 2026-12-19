# Hardware Compatibility

## Compatibility Goals

AutoCut is intended to support a range of Windows desktop systems, including systems without a dedicated graphics card.

The application should not require a GPU for its basic media-processing functionality.

AI-assisted features should consider the available CPU, memory and graphics capabilities before selecting models or starting resource-intensive operations.

## Resource Management

The application should:

- Support CPU-based processing where possible.
- Avoid loading entire videos into memory.
- Process video frames in controlled batches.
- Limit concurrent resource-intensive operations.
- Allow configurable model selection and processing settings.
- Use disk caching where appropriate.
- Provide visibility into storage and processing requirements.
- Avoid downloading large models without user approval.
- Preserve original media and completed exports during cache cleanup.

## Hardware Profiles

The following are development policy profiles, not verified minimum system requirements.

| Profile | Example hardware | Processing approach |
|---|---|---|
| Constrained | 8 GB RAM, CPU or integrated graphics | Smaller models, sequential processing and limited frame sampling |
| Standard | 16 GB RAM, stronger CPU or modest GPU | More processing flexibility and optional parallel decoding |
| Accelerated | 32 GB RAM and supported dedicated GPU | Optional hardware acceleration and larger models where supported |

Actual model compatibility and performance will depend on the software, model, video resolution and available resources.

## Compatibility Testing

Testing should cover:

- CPU-only systems.
- Integrated graphics systems.
- Supported dedicated GPUs.
- Limited available memory.
- Low disk space.
- Missing media tools or AI models.
- Different video resolutions, frame rates and codecs.
- Long videos and resource-intensive operations.

## System Requirements

Minimum and recommended system requirements have not yet been established.

They will be documented only after testing representative workflows on different hardware configurations.

Performance claims must include the tested hardware, software versions, media characteristics and processing settings.

## Hardware through v1 and beyond

Use the 8 GB Windows machine without a dedicated GPU as the initial v1 target. Report tool versions, fixture properties, peak memory, temporary disk usage, processing time, cancellation latency and relevant preview behaviour. An unmeasured capability remains unverified. Keep resource budgets configurable. Later evaluation can use larger memory, local GPU acceleration or separately approved remote compute. Never silently move a local job to a remote provider.
