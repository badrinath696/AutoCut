# Privacy and security
Initial processing is local. Do not upload, call remote inference, or add telemetry without reviewed product decision, disclosure and user control. Optional cloud later must preserve local operation.

- Imports are read-only; controlled outputs never overwrite originals. Validate path/streams/size; extension alone is not validation.
- Use explicit executable and argument arrays, not shell invocation. Model output is untrusted; validate/allowlist renderer ops and never execute generated commands/paths.
- Bound resources where supported; malformed media is untrusted input. Avoid logging transcript/private derived data/full sensitive paths by default.
- Record model source/version/checksum/license and dependency provenance. No silent weights download.
- Define deletion, cache purge, transcript retention, backup and recovery. Cache may reveal content; distinguish metadata/generated files/originals.
- Before cloud: define transmitted data, provider, retention, encryption/access, consent, failure behavior and local fallback.

## Before diagnostics leave the application

Paths, command arguments, media-derived text and tool output can identify projects or people. Before enabling persistent logs, specify redaction, retention and deletion. Test with identifiable fixture names and inspect error paths. For any future remote operation, define consent, the minimum data transferred, credentials, cost visibility, retention, result validation and interruption recovery. A failed remote request must preserve accepted local work.
