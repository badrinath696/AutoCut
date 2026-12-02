# Test media fixtures

These fixtures are present in the local working tree and are not currently tracked by Git. Their original source, creator, license, and redistribution permission are undocumented; do not commit or redistribute the media until permission is verified.

The test suite uses them only for local FFprobe integration checks. If a fixture is absent, those integration checks skip; unit tests use small synthetic metadata payloads and temporary files.

## Observed files

| File | Size | Observed characteristics | SHA-256 |
|---|---:|---|---|
| `normal_video.mp4` | 7,944,920 bytes | H.264, 848×478, 30 fps, approximately 39.8 seconds; video and AAC audio streams. | `F6524E80B828448B59AE22B38DF39EB45E0B7E33C13808F059CB72B479766158` |
| `normal_pts.txt` | 25,670 bytes | Timestamp text file; relationship to source is not documented. | `1D4F64313D333B9825D9B24984CEE36CAFCAE185D7A482C90A49D5CBE9371E20` |
| `smartphone_video.mp4` | 13,179,615 bytes | HEVC, 3840×2160; video stream time base 1/90000, start PTS 1116, duration ticks 364451; nonuniform frame timestamp intervals observed. | `E504EC4F83C87493A2AB0B6F61CFD285A05E27B8468716E766019C53E64A1FA5` |
| `smartphone_pts.txt` | 4,802 bytes | Timestamp text file; relationship to source is not documented. | `DF1D4D1C91E4D6FF9A5A61B268B29F5ABF1DFC09BBE9B76962673735900DAA42` |

Characteristics were inspected locally with FFprobe 9.1. They are descriptive observations, not provenance or license claims. Keep local media untracked until its source and redistribution terms are established.
