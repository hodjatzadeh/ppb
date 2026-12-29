# PowerPoint Builder — v0.4 development preview

PPB builds templates and media into PowerPoint locally. Use AI for editorial work if needed; PPB does not call AI or download slide assets.

## Start on your PC

Install Python 3.10+ and Tk (part of the standard Windows Python installer). Use the extracted directory as the working directory. Install LibreOffice if you need PDFs.

```powershell
py -m pip install -e .
py -m ppb.desktop
```

Open `site/index.html` for the offline HTML guide and strategy/research/request prompt dashboard. It does not launch Python or send your data anywhere.

Desktop: choose XML or JSON → **Prepare input & prompt** → complete request yourself or use the paired prompt → **Apply responses** → **Export PowerPoint**. Use **Request visuals** after the slide body exists; **Request missing scripts** handles narration text independently. Choose the assets folder for photos; choose the MP3 folder for narration; use **Also export PDF** to preserve the slide size. Draft preview is not strict final validation.

## Reproduce the visual demo

```powershell
py -m ppb.cli.app prepare examples/basic.xml -o output/input
py -m ppb.cli.app apply output/input/basic.canonical.json examples/basic.answers.json -o output/ready.json
py -m ppb.cli.app prepare output/ready.json --visuals -o output/enrich
py -m ppb.cli.app apply output/enrich/ready.canonical.json examples/visual.answers.json -o output/demo.json
py -m ppb.cli.app build output/demo.json -o output/demo.pptx --pdf output/demo.pdf
```

`ppb pdf source.pptx -o output.pdf` converts an existing file separately. The adapter verifies the page count and checks the exact slide width/height to within 0.0001 pt of PDF serialization. It is not a visual fidelity guarantee across engines. Visual limits and implementation differences are in `docs/ARCHITECTURE_DELTA_v0.4.md`.

Narration: run `ppb voice-plan output/demo.json --voice-dir voices`, then place `<slide-id>.mp3` files in that folder and use `ppb build output/demo.json --voice-dir voices --require-voices -o output/narrated.pptx`. Actual PowerPoint playback is still subject to desktop acceptance testing. See `docs/VOICE_HANDSHAKE.md`.

## Developer handoff

`python -m pip install -e '.[test]'`, then `python -m pytest -ra`. See `docs/VALIDATION.md`, `PPB_Resource_Usage_Guide.txt` and the latest backlog. The supplied template is a private handoff asset; confirm rights or replace it before publishing. No license is chosen or granted by this handoff.

## v0.5: persistent projects and bilingual narration

Open **Local projects & narration** from the desktop, or run `ppb project PROJECT_FOLDER --help`. See [local workflow and CLI](docs/PROJECT_WORKFLOW_v0.5.md) and the latest backlog for details, examples, verified capabilities and limits. For the curated demo, use the original private PPTX/XLSX as described in that guide; those two assets are not bundled for public distribution.

## v0.6: Kokoro, evidence and timed media

Install `pip install -e ".[speech,media,research,test]"`. Then read the [v0.6 workflow](docs/PROJECT_WORKFLOW_v0.6.md) for model assets, private evidence, JSON cue schemas, loopback API and the reproducible 15-page Future of Crypto demo. This is a private development handoff. MP4 playback has been verified in the development environment; native PowerPoint autoplay and interactive Windows UI still need acceptance testing. See [the delta](docs/ARCHITECTURE_DELTA_v0.6.md) and release backlog before changing architecture or publishing private assets.

## v0.7: native rehearsal and supervised authoring

See [the corrective handoff](docs/PROJECT_WORKFLOW_v0.7.md) for native slideshow acceptance, Content Mix XML, private cited research, the macro strategy brief, and durable FIFO with human review. Native export is separate from the previous PowerPoint overlay/MP4 path. Do not treat package validation as a Microsoft PowerPoint playback test.

## v0.8 module migration

See `docs/PPB_MODULAR_ARCHITECTURE_v0.8.md` and `docs/PPB_GITHUB_MODULE_GUIDE.md`.
Run `ppb module workflow info` or `ppb module workflow ui` (Tk required).

## v0.8.1 Windows smoke-test patch

See [Windows setup and smoke tests](docs/WINDOWS_SMOKE.md). Run `ppb module core doctor` to check local prerequisites. The speech extra is skipped on Python 3.14+; use Python 3.12 x64 on Windows if you need Kokoro.
