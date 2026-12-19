# AutoCut — Project Overview

## What is AutoCut?

AutoCut is an AI-first video editing application that aims to turn existing raw footage into an editable first draft. Its initial focus is interviews, podcasts and talking-head videos. Automatic editing is the primary workflow; users review and refine the generated draft.

Users provide main footage and may add optional B-roll, voice-over, music, images and other supporting media. A reference video is optional. Source footage and reference material are analyzed separately.

## Product direction

- Initial content: interviews, podcasts and talking-head footage.
- Primary workflow: automatic first draft followed by user review and refinement.
- Reference-guided editing: a core capability that works with an optional reference input.
- Processing: local-first hybrid; cloud is optional and not required for core functionality.
- Platform: Windows desktop first.
- Eddie AI is the primary AI-editing workflow reference. CapCut, DaVinci Resolve and Premiere Pro are selective UX and technical references, not feature-parity targets.
- AutoCut is a focused AI editor, not a complete professional NLE.

## Inputs

1. Main footage: source material to be edited.
2. Supporting assets (optional): B-roll, voice-over, music, images and other user-provided media.
3. Reference video (optional): editing-style guidance, analyzed separately. Its scenes, audio and content are not output assets unless separately imported.
4. Editing instructions (optional): target duration, intended structure, preferences and constraints.

## Main goals

- Reduce time spent manually selecting and arranging clips.
- Match relevant footage with parts of the narration.
- Use B-roll where it improves the story.
- Create a coherent first cut with suitable pacing.
- Generate and edit subtitles.
- Improve audio and manage background music.
- Let users refine the generated timeline and editing decisions.

AutoCut is not intended to replace professional editing software. Its initial focus is automating the first draft while keeping the result editable and reviewable.

## Planned workflow

1. Import interview footage and optional supporting assets or reference material.
2. Validate and inspect the assets without modifying originals.
3. Analyze source speech, scenes, speakers and visual content.
4. Analyze an optional reference separately and create a structured Reference Editing Profile with observations and confidence.
5. Select useful content and match suitable shots or B-roll.
6. Generate explainable editing decisions and a versioned EDL.
7. Validate, preview, review and refine the timeline.
8. Render and independently inspect the output.

This workflow describes the product direction; it does not claim those analysis and editing capabilities are implemented. See [Current Status](current-status.md) for implementation status.

## Development approach

AutoCut is being developed as a Python application using established media-processing tools and open-source components. Traditional algorithms, speech and vision models, and editing rules are intended to work together to analyze media and propose editing decisions.

Editing decisions remain separate from video rendering so a proposed edit can be reviewed and changed before export. Original media files must remain untouched during editing.

## Scope boundaries

Advanced color grading, compositing, object removal, upscaling, dubbing and complex motion graphics are future possibilities, not initial requirements. AutoCut does not target feature parity with professional editing software.

## What a first draft should let an editor do

An editor should be able to start with footage alone, inspect why an excerpt was chosen, change one selection and regenerate the result without losing unrelated accepted work. Interviews provide the initial test material. Other footage remains within the longer-term product direction. The [release gates](release-acceptance.md) describe how to assess progress.
