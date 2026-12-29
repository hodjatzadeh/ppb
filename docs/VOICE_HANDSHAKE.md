# PPB ↔ voiceGen handshake v0.1

Implemented path: local files. No provider is configured or called.

1. PPB emits `voice_manifest.json` on demand. A track carries `slideId`, `script` (or null), `filename`, local `path`, `startAfterMs: 0`, and `autoplay: true`. `voiceGen.status` is `waiting` or `files_detected`; the latter confirms file presence/nonempty bytes, not an audio decode.
2. Use the stable slide ID as the filename, e.g. `sld_001_001.mp3`. IDs used for narration filenames are limited to ASCII letters, digits, hyphens and underscores. After canonicalization, retain IDs; do not regenerate them from edited/reordered basic XML. Avoid stale audio: replace the MP3 when its script changes. An external producer should write a temporary file and atomically rename it once complete.
3. Scan the folder manually from GUI or CLI. Export embeds MP3 bytes and audio timing on that content slide. With `--require-voices`, any missing file aborts export. Without it, missing slide IDs are reported and those slides have no audio. Special pages have no narration in this version. Slide advancement is manual.
4. Desktop acceptance test: open in Microsoft PowerPoint without repair, copy the PPTX away from its MP3 directory, start slideshow, enter each narrated slide, confirm immediate audible playback, navigate away/back, and check playback stops/restarts as designed. Test MP3 from the intended voice provider. LibreOffice visuals and ZIP inspection do not establish autoplay compatibility.

## Reserved protocol, native API and long recordings (not implemented)

- A future opt-in voiceGen adapter accepts one selected track or many (`jobId`, `presentationId`, `slideId`, `script`, `voiceProfile`, `scriptRevision`); it returns `accepted`, then per-slide `ready` or `failed` with an artifact path. Polling/button events must use the same readiness checks. Do not put provider secrets in the manifest. API transport, job persistence, timer and retry policy are pending.
- Long recording assignment proposal: `{recordingId, localPath, segments:[{slideId,startMs,endMs}]}`. Store assignments locally, validate `0 <= startMs < endMs <= duration`, let users audition ranges before confirming, then export one `<slide-id>.mp3` per confirmed range. Waveform/timeline, trimming and timestamp validation are not implemented. A completed external cut can already enter the normal folder flow.
