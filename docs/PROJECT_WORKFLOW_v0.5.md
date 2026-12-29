# PPB v0.5 — local project workflow

## Start on Windows

Extract the private handoff. Run from its root in PowerShell. Python 3.10+ is required. For narration install FFmpeg, FFprobe and (for audition) FFplay on PATH. For PDF, install LibreOffice. Do not upload the private ZIP to GitHub.

```powershell
py -m pip install -e ".[test]"
py -m ppb.desktop
ppb --help
```

Click **Local projects & narration**. Create an empty project folder or open an existing one. PPB creates `project.sqlite3`, `assets/curated/`, `media/`, `templates/`, `exchange/`, and `output/`. Back up the whole folder, not just SQLite; MP3 bytes and templates exist beside the database. A context-managed SQLite transaction controls metadata and input edits. Media and template files are separate; removing a registry entry does not remove an asset. Apps do not query a hosted service.

## Baseline content and staged authoring

Approve audience, desired decision, strategy, section rationale, order, tone and required evidence before broad research. Read the persuasion guides once while choosing strategy. After approval, pass only the compact brief to research. Use Basic Formats XML for initial titles/bodies and preserve missing headings until approved. `ppb prepare FILE --visuals --scripts` writes canonical JSON, human data-request JSON and an AI prompt. `ppb apply` imports by stable ID. AI prepares data; PPB builds on the local PC. `ppb capabilities` returns field constraints and presentation rules. The chapter on curated shapes below gives an explicit, non-destructive choice rather than asking AI to remove already-approved copy.

## CLI parity and edits

```powershell
ppb project MyDeck create --source examples/basic.xml
ppb project MyDeck fields
ppb project MyDeck slide --help
ppb project MyDeck section list
ppb project MyDeck slide list --section sec_001
ppb project MyDeck slide edit sld_001_001 --section sec_001 --json-file slide-patch.json
ppb project MyDeck template add base --json-file template.json
ppb project MyDeck theme add steel --json-file theme.json
ppb project MyDeck export-input draft.json
ppb project MyDeck build --template base --theme steel --pdf MyDeck/output/deck.pdf
```

`slide-patch.json`: `{"heading":"Confirm pilot scope"}`. `template.json`: `{"path":"templates/Template.pptx"}`. `theme.json`: `{"dark_color":"20242A","light_color":"FFFFFF","fonts":{"title":"Cambria","heading":"Cambria","body":"Calibri"},"sizes":{"slide_title":24}}`. `add`, `edit`, `delete` and `list` operate on sections, slides, themes and templates. `edit` is a shallow top-level patch; a new `fonts` object replaces the previous `fonts` object. Slide writes require the parent section ID. Known IDs are stable and independent of PowerPoint slide numbers. `export-input` exports semantic input, not the bilingual SQLite tables or MP3s. For automation, project command payloads are UTF-8 JSON. `0` = completed (possibly warnings); `1` = fatal operation error; `2` = output PPTX written with errors or requested PDF failed on the project path. The PPTX remains readable when a localized slide fails. Bad whole-file JSON/XML, unavailable templates and fatal I/O are not recoverable per-slide. `--strict` on the project build opts out of recovery.

## Notes, translation and VoiceGen handshake

1. In **Bilingual speech**, paste the whole speech. Save a mapping prompt for that language, or request Persian-to-English. This exports a prompt only. Paste into your chosen service or pass its structured result directly from an external tool. No credentials/API integration or background polling here.
2. Import the result as `{"language":"en","slides":[{"slideId":"sld_001_001","text":"On this slide we focus on the pilot."}]}` (or `fa`). To retain both languages, import each separately. Notes and translated notes are stored independently. JSON keys identify slides; explicit slide numbers must not appear in speech. A pattern check catches common forms; review the script for contextual references as well.
3. Choose `fa` and export text parts into an exchange folder. PPB prefers whole scripts, splits an oversized slide only at a blank line between paragraphs and reports a single paragraph over 4,950 characters for editing. Length counts Unicode code points, including separators; check any stricter provider count externally. The manifest includes filenames, order, language and stable IDs; only paste the part TXT into VoiceGen, not the manifest.
4. Return MP3 files with exact names `part_001.mp3` and so on. **Join manifest parts** produces one MP3 stored in that language. Or import any MP3 directly. For a folder with one recording per slide, **Scan folder by slide ID** expects `<slide-id>.mp3`; rescan after files arrive.
5. In **Recordings & ranges**, select language, recording and slide. Set start/end in seconds (CLI uses integer milliseconds), play range, adjust and assign. Leave end blank to use the recording end. Store separate assignments for `en` and `fa`; a recording can serve multiple slides in its own language.
6. Build separately for each narration language (default `en`). PPB clips the selected ranges and embeds MP3s while retaining both source tracks in storage. PowerPoint is configured for on-slide autoplay at zero delay. The package/timing was verified with silent fixtures; first test audible slideshow playback on your target Microsoft PowerPoint installation. PDF does not contain playable audio. The slide bodies are not auto-translated.

```powershell
ppb project MyDeck speech-prompt speech.fa.txt prompt.en.txt --translate-to-english
ppb project MyDeck speech-import response.en.json --language en
ppb project MyDeck voice-chunks MyDeck/exchange/fa --language fa
ppb project MyDeck voice-join passage MyDeck/exchange/fa/manifest.json returned_mp3s
ppb project MyDeck voice-play passage --start-ms 750 --end-ms 12000
ppb project MyDeck voice-assign sld_001_001 passage --language fa --start-ms 750 --end-ms 12000
ppb project MyDeck build --language fa --template base
```

## Curated shapes: editable proof of concept

Copy the `.xlsx` catalog and matching PPTX into `MyDeck/assets/curated/`, or pass `--curated-dir` for file builds. `ppb catalog DIRECTORY` distinguishes the 50 catalog entries from the three supported trial variants. The renderer fits a native group into layout `Slide`'s body box, resolves scheme colors against the destination master and applies its font roles (or explicit family overrides). It does not promise custom theme-palette rewriting or all variants. Only `PROCESS` with 4 items, `TIMELINE` with 4 sorted four-digit `year` strings, and `GENERAL` with 3 items are supported; each editable item needs `title` (≤20 characters) and `body` (≤70). The curated block is the only body block on the slide. See `examples/curated.demo.json`. Percentage graphics, variant switching, count reduction and gallery-wide QA remain open. Do not substitute a fixed-size graphic or label for true percentage geometry.

## Trace and handoff

- `ppb/storage/project.py`: project folder, SQLite schema, entity and resource edits.
- `ppb/application/narration.py`: speech interchange, chunking, MP3 join/scan/ranges; no UI or PPTX code.
- `ppb/application/project_build.py`: select one language and collect temporary clips.
- `ppb/application/build.py`: validation and `.diagnostics.json`; `ppb/rendering/pptx_renderer.py`: slide isolation, physical numbering, badges and notes.
- `ppb/rendering/curated.py`: optional named-slot adapter; `.pptx` rendering details do not leak into semantic input.
- `ppb/cli/project.py` and `ppb/desktop_project.py`: input adapters for the shared services.
- Run `py -m pytest -ra`. Asset-specific tests skip without private files; FFmpeg and LibreOffice tests need their respective binaries. Before public release, replace or obtain redistribution rights for template/curated assets, run CI remotely, and test Windows fonts, Tk playback and actual PowerPoint slideshow autoplay.
