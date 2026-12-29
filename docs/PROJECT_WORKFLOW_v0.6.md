# PPB v0.6 — local speech, evidence and timed media

## Install and launch

From the extracted private handoff folder, use Python 3.10+ (3.12 used for verification). Install FFmpeg/FFprobe, plus FFplay for audition; install LibreOffice for the PPTX-to-PDF step. Pandoc is required for EPUB/ODT/RTF. Optional scanned-PDF ingestion uses `pdftoppm` and Tesseract with the English language pack.

```powershell
py -m pip install -e ".[speech,media,research,test]"
py -m ppb.desktop
ppb workbench capabilities
```

For Kokoro, obtain `kokoro-v1.0.onnx` and `voices-v1.0.bin` from the [model-files-v1.0 release](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0). Place them in `%USERPROFILE%\.ppb\kokoro` or pass `ppb voice --model-dir PATH …` / set `PPB_KOKORO_DIR`. The desktop uses that environment variable. Model files are not in the handoff and are not auto-downloaded. Verify assets against your trusted provider; reference checksums from the download used for QA are in `KOKORO_ASSETS_v1.0.txt`.

## Standalone or project VoiceGen

```powershell
ppb voice list
ppb voice generate --voice af_heart --source speech.txt -o speech.mp3
ppb voice generate --voice bm_fable --text "A local narration sample." -o sample.wav
ppb voice project MyDeck --voice bf_emma
ppb voice project MyDeck --slide-id sld_001_001 --voice am_michael --replace
```

Kokoro exposes all 28 v1.0 English voice identities: 11 American female, 9 American male, 4 British female, 4 British male, and a speed range of 0.75–1.35. Accent determines English phonemizer; there is no separate emotional-style dial. Non-Latin scripts and non-English voice IDs are rejected; the engine does not identify Latin-script languages automatically. The spoken text should not include absolute slide numbers. Project mode saves English assignments and skips an existing one by default. Persian scripts, imported MP3, range assignments, and the 4,950-character manual workflow remain unchanged. The model does not produce Persian speech.

## Research pipeline

Use the approved strategy brief, turn analytical questions into targeted keywords, then ingest local source files:

```powershell
ppb evidence MyDeck/evidence.sqlite3 add source.pdf --uri https://example.org/document.pdf
ppb evidence MyDeck/evidence.sqlite3 search "redemption reserve liquidity" --limit 6
ppb evidence MyDeck/evidence.sqlite3 save "Redemption evidence" "redemption reserves" --pick 17 --pick 28
ppb evidence MyDeck/evidence.sqlite3 sections
```

Omit `--pick` to keep the top eight by BM25. Use citations and verify quotations against the original; a ranking is not a fact-check. PDF locators are one-based physical pages (not the book's printed numbering); plain text has lines, DOCX has body block positions, XLSX has sheet/row, PPTX has slide, EPUB/RTF/ODT have **converted** text lines. Ingestion supports PDF, DOCX, PPTX, XLSX, EPUB, ODT, RTF, HTML, TXT, Markdown, RST, CSV and TSV. Input limit 256 MiB / 200,000 passages per source; convert legacy `.doc`/`.ppt`/`.xls`, MOBI or DjVu first. PDF sparse-page OCR is English and opt-in. Tables, figures and layout in PDFs are not semantically reconstructed. Very large Office/HTML packages are not always streamed; split them if memory is limited. Keep selected excerpts in a research-only local database: they are never implicitly included in slides, prompts, exports or notes.

## Timed shows: handshake

Use this inside a single-column slide's `attributes` object. Events use elapsed milliseconds from slide entry, cue points use elapsed milliseconds from the event start. Author or adjust times while listening to the chosen MP3. The clip must end before the narration (or default page length on a silent slide). Adjacent shows may touch but not overlap. A fresh PPTX build is required after changing text, events, photos or narration.

```json
{
  "temporaryShows": {
    "schemaVersion": 1,
    "events": [{
      "plugin": "terminal", "startMs": 1200, "endMs": 4200,
      "transition": "fade", "transitionMs": 240,
      "data": {"title": "Inspect the result", "cues": [
        {"atMs": 0, "text": "load comparison"},
        {"atMs": 1250, "text": "read pilot result"}
      ]}
    }]
  }
}
```

| Plugin | Required content | Notes |
|---|---|---|
| `terminal`, `blackboard`, `tv`, `turntable` | `title`, ordered `cues` | Terminal is display-only. TV shows supplied messages, not actual TV footage. Turntable rotates and can show supplied lyrics/captions; it does not generate, download, or mix a song. |
| `globe` | `earth`, `region`, `label` | Local images under `--assets`; optional normalized crop focus. Uses a zoom plus dissolve, not a geographic projection or mapping engine. |
| `album` | `photos` array: `asset`, `caption` | Local images, crossfades, translucent side panel. |
| `chart-zoom` | `labels`, zero-based `focus`, `explanation`; optional `values` and `units` | Draws a bar chart from supplied values or a labeled-node diagram; focuses a selected element with an explanation. Not arbitrary existing PowerPoint chart tracing. |

Use `ppb workbench capabilities` for exact schemas. For a trusted extension, define a Pydantic data model, then register `Plugin(schema, prepare, description)` in a registry supplied to `compile_timeline`. `prepare(data, Context)` validates/loads assets once and returns synchronous `render(elapsed_ms, progress) -> PIL.Image.Image` in RGB. That function must be deterministic, I/O-free and fast. Do not load Python plugins from input files. An integration example is each entry in `REGISTRY`.

```powershell
ppb media-build --source input.json --template templates/Template.pptx --voice-dir voices --assets assets --pptx output/deck.pptx --mp4 output/deck.mp4 --pdf output/deck.pdf
ppb media-build --project MyDeck --language fa --pptx output/deck.fa.pptx --mp4 output/deck.fa.mp4
```

PPTX: ordinary editable slide content + one overlay movie and one MP3 where applicable; native timings set to autoplay. Slide changes are manual in PowerPoint. MP4: timed using actual selected clips, plus 550 ms after speech; silent pages use `--default-ms`. PDF: static, exact page sizes, no sound or overlays. Report JSON reports missing tracks and localized show issues. Supported PowerPoint slideshow playback requires a native desktop test; MP4 is the portable reference. `--strict` disables recovery; project/source corruption, missing templates and unavailable renderers can still fail the build.

## API and automation

```powershell
$env:PPB_API_TOKEN = (py -c "import secrets; print(secrets.token_urlsafe(32))")
ppb serve --port 8766 --workers 2
```

Use HTTP on the same machine only. `GET /v1/capabilities` returns operations; `POST /v1/jobs` receives `{"action":"voice-generate","args":{"text":"Hello from PPB.","output":"hello.mp3"}}`; poll `GET /v1/jobs/<jobId>`. Include `Authorization: Bearer …` and `Content-Type: application/json` for POST. Results can have domain-level review errors even when the job ran to completion. API paths are local to the owner; the token grants access to operations as that user. Do not port-forward the server or give the token to untrusted code. Completed records are bounded and not persisted. For OpenCode or other local automation, CLI `ppb workbench OPERATION --args config.json` or `Workbench.run()` avoids a server entirely. Existing project CRUD is available via `project-command` with a project argument array; `author-prompt` writes the standard request and prompt. Local FFplay is not exposed over HTTP.

## Recreate the included example

```powershell
py examples/crypto/demo.py --model-dir C:/path/to/kokoro --output output/demo
```

Fifteen physical pages: cover, index, two dividers, ten content slides, and references. Covers all seven plugin types and both chart/diagram branches; standalone voice samples use the same adapter. Source datasets and claim references are distinct from hypothetical pilot values. See `examples/crypto/assets/CREDITS.md` and `PPB_Project_Backlog_v0.6.md`. Do not submit private handoff assets to a public repository until their rights and appropriateness are checked.
