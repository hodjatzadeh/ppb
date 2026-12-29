# PPB v0.6 architecture delta — private preview

The supplied v0.1 baseline is unchanged. Existing v0.5 projects open without a migration. No prior build command changes its static rendering behavior. New rendering, speech and research operations are opt-in. The project code is being prepared for public distribution, not represented as a public GitHub release or audited production system.

| Layer | Implementation | Reason |
|---|---|---|
| Application service | `advanced/service.py` | Python callable registry shared by argparse, Tkinter and JSON jobs; old CLI CRUD delegates to the existing project adapter. |
| Local processing | `advanced/runtime.py` | Bounded `ThreadPoolExecutor`, up to four workers, one speech lane and one video lane per workbench, two FFmpeg/ORT compute threads and atomic output replacement per file. |
| Narration | `advanced/speech.py` | Kokoro v1.0, ONNX Runtime CPU and bundled eSpeak NG phonemizer via `kokoro-onnx`; no network in synthesis. Keep bilingual SQLite assignment model and manual Persian VoiceGen. |
| Evidence | `advanced/evidence.py` | SQLite FTS5/BM25, pypdf and existing Office libraries; Pandoc for selected ebook formats and Poppler/Tesseract for opt-in English OCR. Explicit locators, shortlist and provenance. |
| Visual choreography | `advanced/shows.py` | Pydantic schemas, small versioned data records, deterministic Pillow rendering. Explicitly trusted plugin factories; no evaluation of slide-supplied code. |
| Export | `advanced/movie.py` | Approved PPTX layout → LibreOffice static PDF → PDFium frame/slot crop. FFmpeg silent H.264 body overlays and H.264/AAC MP4; PPTX retains editable static content and packages timed overlays + independent MP3. |
| Interfaces | `cli/advanced.py`, `advanced/desktop.py`, `advanced/http.py` | Shared names, capability discovery and JSON responses. Bounded loopback-only API for a trusted OS user. No remote hosting, CORS bridge or shell endpoint. |

## Boundaries

`slide.attributes.temporaryShows` is a versioned opt-in extension, not arbitrary shape geometry or an addition to Basic Formats XML. Keep the authoring strategy, source negotiation, selected evidence and display semantics separate. Media timings are local to a slide, not based on page numbers. The body shows may replace the PDF-rendered body briefly and then restore it; because their input snapshot is based on the saved static deck, editing a built PPTX does not update its packaged overlay. Rebuild via PPB.

In JSON media output reports, `pages` maps physical order to stable IDs; generated pages use `@cover`, `@index`, `@section:<id>`, `@references`, `@final`. Evidence groups are research-only, not PowerPoint's `hidden` flags. Never commit private source books, SQLite, template rights-restricted assets or model weights by accident.

Remaining design decisions: native cross-player media acceptance, word-level alignment, timeline scrubber and authoring, configurable theme remapping and font resolution, semantic retrieval/RAG optional ranking, legacy input adapters, an opt-in provider for Persian TTS, concurrent process-level scheduling and persistent jobs. See the release backlog.
