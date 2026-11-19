# Remaining Issues

## Open Items

### 1. Frontend ↔ Backend API Connectivity
**Status**: Known gap — not blocking build, but blocking live functionality.

**Issue**: Command Centre UI returns "Could not load FLO data: Failed to fetch" when backend is not running.

**Root cause**: Frontend uses `API_BASE = http://localhost:8000` (dev) or `NEXT_PUBLIC_API_URL` environment variable.

**Impact**: Full end-to-end UI flow not yet demonstrated. Pipeline execution was verified via direct Python calls, not through UI.

**Mitigation**: Backend must be running on port 8000 for UI to function.

### 2. Frontend Production Build — Live API Verification
**Status**: Verified via build, not via live API calls.

**Gap**: Production build passes, but no runtime verification of API responses in browser.

**Next step**: Start backend and frontend together, verify API calls succeed.

### 3. Full E2E via UI
**Status**: Not completed.

**Gap**: No browser-driven E2E test through the actual UI flow (submit → process → review → approve).

**Planned**: Playwright-driven E2E once backend is running.

### 4. Browser Playback Verification
**Status**: Not completed.

**Gap**: Rendered video playback not yet verified in browser via HTML5 video player.

**Planned**: Serve `/tmp/flowhub-renders/` via static file server or backend endpoint, then verify playback.

### 5. Publication Approval Gate — Manual Verification
**Status**: Code review complete, live test pending.

**Gate**: `CLIPPING_PUBLISH_ENABLED=false`.

**Verification**: Should attempt `POST /api/flo/clipping/jobs/{task_id}/approve/{render_id}` and confirm it's rejected when `CLIPPING_PUBLISH_ENABLED=false`.

**Live test pending**: Requires running backend with publish enabled.

### 6. Database Type Mismatch — Production vs Test
**Status**: Resolved for test (SQLite), needs production check.

**Issue**: Migration 022 `approved_by` was initially `String(255)`, fixed to `Integer()` to match model.

**Concern**: PostgreSQL `Integer` vs SQLite — both support `Integer`, but production must confirm.

### 7. PyAV Version Pinning
**Status**: Workaround applied (manual decode), not fixed upstream.

**Issue**: PyAV 19.0.2 rejects `metadata_errors` kwarg used by faster-whisper.

**Mitigation**: `_decode_audio_mono16k()` bypasses incompatible code path.

**Long-term**: Consider pinning faster-whisper version or upgrading PyAV.

### 8. Frontend Dashboard — Candidate Review Flow
**Status**: Backend ready, UI partial.

**Gap**: UI shows stats, but full candidate selection workflow not implemented yet.

**Next**: Implement candidate selection UI with approve/edit controls.

### 9. Render Version History
**Status**: Code present, not fully wired in UI.

**Gap**: Version history (v1, v2, v3) available in backend, UI not yet displays.

### 10. Frontend Tests Missing
**Status**: None written.

**Gap**: No React component tests, no hook tests.

## Resolved Issues

| Issue | Status | Resolution |
|-------|--------|------------|
| PyAV metadata_errors incompatibility | ✅ Fixed | `_decode_audio_mono16k()` manual decode implemented |
| Test video no audio stream | ✅ Fixed | Created `/tmp/test_clip_audio.mp4` with AAC |
| Migration approved_by type mismatch | ✅ Fixed | Migration changed to Integer |
| clipping_tasks datetime hack | ✅ Fixed | Proper imports + naive_utcnow() |
| flo_clipping .nullslast() | ✅ Fixed | Plain order_by |
| clipping.ts Python-style syntax | ✅ Fixed | Rewritten as TypeScript |
| useClipping call<T> missing GET | ✅ Fixed | All calls fixed |
| Backend test failures | ⚠️ Known pre-existing | 6 FK failures in trading (unrelated) |
| Frontend build | ✅ Fixed | Build passes |
| Backend suite | ✅ 163 passed | 6 pre-existing failures |
| E2E pipeline | ✅ All 10 stages passed | /tmp/flowhub-renders verified |
| Command Centre UI load | ⚠️ HTTP 200 | API data unavailable (backend not running) |

## Open Questions

1. Should production publish be enabled after final owner approval? → **Gate**: `CLIPPING_PUBLISH_ENABLED=false`
2. Should we keep clipping output in `/tmp/flowhub-renders` or move to persistent storage? → **Current**: `/tmp/flowhub-renders`
3. Should we pin PyAV version to avoid future faster-whisper incompatibility? → **Current**: Manual decode workaround
4. Should we add Redis/cache layer for job state? → **Future**: Not required for current scope
5. Should we add rate limiting for clipping submissions? → **Future**: Security hardening
