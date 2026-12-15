# Development Roadmap

Directional roadmap for automatic interview editing, core reference-guided editing with optional reference video input, local-first hybrid processing and Windows desktop. It is not a guaranteed schedule. Detailed acceptance documents are maintained for [v0.1](versions/v0.1-media-foundation.md) and [v0.2](versions/v0.2-audio-and-speech.md); milestones should be reassessed as evidence becomes available. Standalone trim is implemented. Concatenation and general rendering remain separate v0.1 work; see the [concatenation plan](versions/v0.1-concatenation-implementation-plan.md) for gates.

| Release | Objective |
|---|---|
| v0.1 | Media foundation: tool discovery, metadata, individual media validation, supported media operations and QC |
| v0.2 | Audio extraction, local ASR, timestamped transcript and pause observations |
| v0.3 | Scene/frame analysis, visual catalogue and B-roll index |
| v0.4 | Interview content understanding, narrative segments, highlight selection and explainable evidence |
| v0.5 | Reference video analysis and a versioned Reference Editing Profile for pacing, cut patterns, captions, transitions, framing and supported audio observations |
| v0.6 | Editing intelligence, source/reference/instruction fusion, candidate ranking, decisions and EDL validation |
| v0.7 | Automatic interview rough-cut generation and reference-guided editing |
| v0.8 | B-roll matching and placement, captions, basic audio/music and supported transitions |
| v0.9 | Editable timeline, preview, essential manual corrections, rerender and recovery |
| v1.0 | Windows desktop workflow from import through automatic draft, reference guidance when provided, refinement and verified export |
| v1.x | Improve edit quality, profile controls, reliability, performance, accessibility and UX |
| v2.x | Evaluate translation/dubbing, advanced audio cleanup, stabilization, upscaling, object removal, advanced effects and multicamera |
| v3.x | Evaluate optional cloud inference, sync/accounts or collaboration only if validated user needs justify them; local mode remains supported |

## Milestone principles

- Reference video input is optional, reference-guided editing is a core capability, and the application must work without a reference video.
- Analyze source footage and reference independently; combine structured results only in editing intelligence.
- Profiles describe observed characteristics and confidence; do not promise exact reproduction.
- Prioritize automatic first drafts over broad manual-editor parity.
- Build only the manual tools needed to correct generated interview edits.
- Preserve originals; timeline edits are non-destructive.
- Keep EDL independent of FFmpeg and validate before rendering.
- Local processing remains the default; cloud is optional and requires disclosure and consent.
- Every release needs bounded requirements, measurable acceptance, tests and risk, license and resource review.
- Planned milestones are not implementation claims. See [Current Development Status](current-status.md).
