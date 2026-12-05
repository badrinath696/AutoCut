# Trim workflow

`trim_media()` connects tool discovery, source inspection and preflight, command construction, and FFmpeg execution. It renders to a uniquely named file in a private directory under the destination parent, preserving the requested extension. The destination parent must already exist. The temporary output must be a regular, non-empty file before publication; these checks do not validate the media streams or timeline.

Publication uses same-volume `os.rename()` on Windows, where rename fails if the destination exists, and `os.link()` on POSIX, which atomically creates a destination link only when that path is absent. The service probes the relevant operation before starting FFmpeg. POSIX filesystems that do not support hard links are not supported by this publication path; the workflow fails before rendering rather than falling back to an overwrite-capable operation. Both paths keep the temporary and final output on the same filesystem.

If execution, output checks, or publication fail, the service removes its temporary output and directory when possible and preserves the primary error. Cleanup failures are attached as exception notes. After publication, a later cleanup failure is returned as a warning in the successful result. The service does not perform full output FFprobe quality checks.
