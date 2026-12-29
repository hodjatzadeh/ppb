# PPB v0.8.1 — Windows smoke-test follow-up

- [x] Reviewed the Windows report, v0.8 package generator, version/dependency declarations, export paths, and v0.1 draft/export boundary. No architecture change.
- [x] Fix shipped strict export samples without changing the intentional draft.
- [x] Add interpreter-aware speech guidance and offline prerequisite checks; do not auto-install drivers, binaries, or models.
- [x] Linux Python 3.12 regression: 51 passed, 1 skipped (Kokoro assets not configured). CLI smoke produced a five-page 960 × 540 pt PDF and H.264/AAC MP4 from the corrected fixture.
- [ ] Windows acceptance: run the clean-install commands, exports, and configured Kokoro synthesis; native PowerPoint playback remains separate.

Implementation checkpoint: strict XML sample added; speech marker and interpreter guidance in place; discovery is shared by MP4 and the new core doctor. Next: document and validate the regenerated handoff.
- [x] Strict samples, portable regressions, PowerShell guide, and rolling histories updated during the patch. Optional OS prerequisites remain opt-in.
