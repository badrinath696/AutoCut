# AutoCut development environment

This guide records the verified Windows development setup for this repository. The tested baseline is CPython 3.14.3 x64 and uv 0.13.15. The project manifest pins Pydantic 2.14.4 at runtime and pytest 9.2.0, Ruff 0.17.7, and mypy 2.4.1 in the `dev` dependency group. `.python-version` records the tested interpreter baseline; it does not install or upgrade Python.

## Windows setup

Use a verified uv executable by absolute path. Do not add it to the persistent `PATH`. The commands below assume uv is already available at `$uv` and Python is installed at `C:\Python314\python.exe`.

```powershell
$uv = 'C:\path\to\verified\uv.exe'
$python = 'C:\Python314\python.exe'
$env:UV_PROJECT_ENVIRONMENT = Join-Path $PWD '.venv-uv'
$env:UV_PYTHON = $python
$env:UV_PYTHON_DOWNLOADS = 'never'
$env:UV_CACHE_DIR = Join-Path $env:LOCALAPPDATA 'AutoCut\uv-cache'
$projectPython = Join-Path $env:UV_PROJECT_ENVIRONMENT 'Scripts\python.exe'

& $uv lock --check --python $python --no-managed-python
& $uv sync --locked --no-build --python $python --no-managed-python --group dev
```

`UV_PROJECT_ENVIRONMENT` must point to `.venv-uv` before every uv project command. Keep the cache outside the repository. Avoid bare `uv sync` or `uv run` commands because they can select a default project environment. The explicit project environment and interpreter above keep this setup separate from the pre-existing `.venv`. uv managed Python downloads are disabled.

Run tests through Python's module entry point from the repository root:

```powershell
& $projectPython -m pytest -q
```

For test diagnostics, include skip reasons with `-rs`. To require installed media tools, set and later restore the flag for that command:

```powershell
$previous = $env:AUTOCUT_REQUIRE_MEDIA_TOOLS
try {
    $env:AUTOCUT_REQUIRE_MEDIA_TOOLS = '1'
    & $projectPython -m pytest -q -rs
}
finally {
    if ($null -eq $previous) { Remove-Item Env:AUTOCUT_REQUIRE_MEDIA_TOOLS -ErrorAction SilentlyContinue }
    else { $env:AUTOCUT_REQUIRE_MEDIA_TOOLS = $previous }
}
```

FFmpeg and FFprobe are external executable dependencies; they are not Python packages in this project manifest. Media-tool capability tests can skip when the executables are unavailable. Windows symlink tests can also skip when the process lacks the required privilege. The strict media flag does not grant symlink privilege. Set `AUTOCUT_REQUIRE_SYMLINKS=1` for a run that must verify symlink support; if Windows denies the operation, that run fails instead of counting the capability as verified.

## Ruff and mypy

Run diagnostics without applying fixes:

```powershell
& $projectPython -m ruff check .
& $projectPython -m mypy app
```

The repository has existing Ruff and mypy findings. Their current output is diagnostic evidence, not a clean lint/type-check gate. This configuration does not enable strict mypy, add suppressions, or apply automatic fixes.

## Lockfile and platform evidence

`uv.lock` pins direct and transitive Python packages and records artifact hashes from the configured package registry. `uv lock --check` checks consistency with the manifest; `uv sync --locked --no-build` requires the checked-in resolution and installs from wheels rather than building source distributions.

The lock can be resolved for Windows x64 and Linux x86_64 using uv's platform selection. Resolution alone does not establish runtime compatibility. The [hosted CI run](https://github.com/badrinath696/AutoCut/actions/runs/49536974904) exercised both platforms at `d772ebae187a0458f315c23c44a9d71bdae19c2f`. See [Current Development Status](current-status.md) for counts and limitations.
