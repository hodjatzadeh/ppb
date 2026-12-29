# PPB 0.8.1 — Windows PowerShell 5.1 smoke test

Extract the new runtime ZIP into a **new directory**. Run commands from that directory; keep your old runtime, virtual environment and projects untouched. The module ZIPs are scoped source handoffs, not independent installs.

## 1. Pick the interpreter

For exports without local synthesis, use your existing Python 3.15 installation (your v0.8 core smoke passed; this patch was not run on Windows). For **one environment with all features**, install Python 3.12 x64 from https://www.python.org/downloads/windows/ and use it instead. `py -0p` lists interpreters; if `py` is unavailable, invoke the selected `python.exe` by its full path.

```powershell
py -3.12 -m venv .venv
$python = '.\.venv\Scripts\python.exe'
& $python -m pip install -e '.[test,media,research,speech]'
& $python -m pip check
```

For a core-only environment replace `py -3.12` with `py -3.15` and omit `speech` from the extras. The pinned [kokoro-onnx 0.5.0](https://pypi.org/project/kokoro-onnx/0.5.0/) declares Python `<3.14`; the marker now skips that dependency on Python 3.14+, rather than failing the entire install. An install that skips it does **not** enable Kokoro. `voice-list`, PPTX, and manual audio exchange do not require the Kokoro engine. Do not force pip to ignore `Requires-Python`.

## 2. Check prerequisites before rendering

```powershell
& $python -m ppb.cli.app module core doctor
```

- **PDF / MP4:** install [LibreOffice](https://www.libreoffice.org/download/). PPB searches the usual Windows program directories and PATH. For a custom install, set the executable explicitly, e.g. `$env:SOFFICE_BINARY = 'D:\Apps\LibreOffice\program\soffice.exe'`. Do not set `PPB_OFFICE_HELPER` for a normal Windows install.
- **MP4, MP3 conversion and timed narration:** obtain a compatible Windows FFmpeg build via the [FFmpeg download page](https://ffmpeg.org/download.html). It must include `ffmpeg.exe` and `ffprobe.exe` and support `libx264` and AAC for MP4 and `libmp3lame` for MP3. Add its `bin` directory to PATH (restart PowerShell if needed), or use `$env:PPB_FFMPEG_DIR = 'D:\Apps\ffmpeg\bin'`. An explicit override applies to all FFmpeg-family binaries; `ffplay` is only for audition.
- **Kokoro:** download `kokoro-v1.0.onnx` and `voices-v1.0.bin` from the [model release](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0). Put them in `$HOME\.ppb\kokoro`, or set `$env:PPB_KOKORO_DIR` to your chosen directory. Compare `Get-FileHash <file> -Algorithm SHA256` to `KOKORO_ASSETS_v1.0.txt`. The engine also needs its phonemizer/eSpeak NG shared library and a working ONNX Runtime; imports/model loading and actual synthesis are checked by the voice test, not by `doctor`.
- **Optional:** Pandoc and OCR tools are only needed for applicable research inputs. Private curated assets are not prerequisites for standard rendering or these smoke commands.

Run `doctor` again after setup. It reports detection and blockers; exit 0 means the report ran, not necessarily that every capability is ready.

## 3. Run feature smoke tests individually

The JSON examples ship in `examples/smoke`. Using files avoids PowerShell 5.1 inline JSON quoting problems. Paths inside the JSON files resolve from the runtime root, not from the JSON directory. PDF uses the output of the PPTX sample; the MP4 sample is standalone and does not need Kokoro. Each command returns a PowerShell `$LASTEXITCODE`.

```powershell
& $python -m ppb.cli.app module authoring author-validate --args 'examples/smoke/authoring.json'
& $python -m ppb.cli.app module pptx pptx-build --args 'examples/smoke/pptx.json'
& $python -m ppb.cli.app module pdf pdf-export --args 'examples/smoke/pdf.json'
& $python -m ppb.cli.app module video media-build --args 'examples/smoke/video.json'
& $python -m ppb.cli.app module narration voice-list
& $python -m ppb.cli.app module narration voice-generate --args 'examples/smoke/voice.json'
```

Expected: authoring reports `required_heading` as a warning with exit 0; PPTX, PDF and MP4 write `demo.*` in `output/module-smoke`; narration writes `voice.wav` on the configured Python 3.12 setup. To complete your own draft without modifying the original: `& $python -m ppb.cli.app apply examples/basic.xml examples/basic.answers.json -o output/ready.json`.

To run regression tests, opt into the real PDF and Kokoro tests **only after** the corresponding prerequisites are present:

```powershell
$env:PPB_TEST_LIBREOFFICE = '1'
$env:PPB_TEST_KOKORO_DIR = "$HOME\.ppb\kokoro"  # replace if configured elsewhere
& $python -m pytest -ra
```

Leave those variables unset if the corresponding dependencies are absent. Skips are not passes or failures. Native Microsoft PowerPoint playback and GUI acceptance are separate from these command-line checks.
