# AutoCut — Project Overview

## What is AutoCut?

AutoCut is a video editing application designed to turn raw footage into an editable first draft with the help of AI.

Users can provide main footage, B-roll, voice-over, background music and an optional reference video. AutoCut analyses the available material and helps create an initial edit based on the content, narration and visual context.

The generated edit is not a final, unchangeable video. Users should be able to review the result and make adjustments before exporting.

## Main Goals

- Reduce the time spent manually selecting and arranging clips.
- Match relevant footage with different parts of the narration.
- Use B-roll where it improves the story.
- Create a coherent first cut with suitable pacing.
- Generate and edit subtitles.
- Improve audio and manage background music.
- Use reference videos to understand editing styles.
- Allow users to refine the generated timeline and editing decisions.

AutoCut is not intended to be a complete replacement for professional video editing software. Its main focus is automating the initial editing process while keeping the result editable.

## How It Works

The planned workflow is:

1. Import footage, B-roll, narration and optional reference material.
2. Inspect and validate the imported media.
3. Analyse audio, speech, scenes and visual content.
4. Identify narration segments and relevant visual material.
5. Select and arrange suitable clips.
6. Generate an editable timeline.
7. Render a reviewable first draft.
8. Allow users to adjust the edit and export the result.

## Development Approach

AutoCut is being developed as a Python application using established media-processing tools and open-source components.

Traditional algorithms, speech and vision models, and editing rules will work together to analyse media and propose editing decisions.

The application will keep editing decisions separate from video rendering so that generated edits can be reviewed and modified before export.

The original media files must remain untouched during editing.

## Project Scope

The initial development focuses on reliable media handling, audio and speech analysis, scene detection, editing decisions, timeline generation and video rendering.

Advanced capabilities such as object removal, video upscaling, dubbing and complex visual effects may be considered in later versions.

## Development Status

AutoCut is under active development. Implemented functionality and remaining work are documented in [Current Status](current-status.md).
