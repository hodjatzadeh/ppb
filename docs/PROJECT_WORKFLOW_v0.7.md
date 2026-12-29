# PPB v0.7 corrective handoff

The v0.1 architecture remains the baseline: semantic input, templates and rendering are separate. The new modules are optional layers over v0.6, not a rewrite. `PromptReply.md` is preserved as design background, not a dependency list or proof of Google Slides/PowerPoint compatibility. No new third-party Python dependencies were needed: python-pptx and lxml handle Open XML, Pydantic validates exchange records, SQLite/FTS5 persists research and workflow checkpoints, the existing parser libraries handle source text and Tkinter binds background calls.

## Start here

Python 3.10+ (tested with 3.12), from the unpacked project directory:

```powershell
py -m pip install -e ".[speech,media,research,test]"
py -m ppb.desktop
ppb workbench capabilities
ppb strategy --help
ppb content-mix --help
ppb research --help
ppb pipeline --help
```

All new subcommands take `--args path.json`, an object of their named arguments. Run `--help` on a subcommand for its signature, or `ppb workbench capabilities` for the complete shared registry. The **Strategy & pipeline** desktop tab accepts strategy inputs and starts a local or AI queue. Other operations are available in its **Automation & schemas** tab (choose operation and paste its arguments). It runs work off the Tk event thread; the local HTTP workbench dispatches the same operations and can be used from OpenCode. Windows Tk behavior has not been exercised in this sandbox.

## 1. Strategy and template selection

- Read the two files in `docs/strategy/` only during initial strategy, unless a decision changes. Reuse a short approved brief; do not send both manuals back to AI at each step.
- `ppb strategy propose --args examples/workflow/strategy_args.json` produces a proposal: primary/support routes, macro and per-section rationale, evidence gaps, roles, tone, decision and observable success criterion. It never starts research or declares its own proposal approved.
- `strategy template` takes `{"brief": {…}, "candidates": ["templates/Template.pptx"]}`. It checks the renderer's standard role/slot requirements and selects the first compatible deck in the operator's preference order. This is an eligibility screen, not visual ranking. Use the next step to inspect actual slot fit. Treat the source taxonomy and signed scores as provisional; no scoring engine was implemented.

## 2. Content Mix: inventory and design review

```powershell
ppb content-mix inventory --args examples/workflow/mix_inventory_args.json
ppb content-mix fit --args examples/workflow/mix_fit_args.json
ppb content-mix prompt --args examples/workflow/mix_fit_args.json
```

The extractor opens the actual PPTX, enumerates masters’ layouts and real authored slides, and records individual shapes and nested group paths in `contentMix` XML. It distinguishes title, phrase, sentence, paragraph, list, chart (e.g. LINE), picture, table, diagram, shape and fallback container. A slot name starting `PPB_FIXED` is not usable for replacement; a plain graphical shape defaults to `review` unless named with `PPB_SLOT`. Inherited decoration is inventory, not a request to recreate it. A blank body slot 14/15 is marked fallback. It records observed per-line text sizes and counts separately from upper budgets and suggested lower ranges. Empty slots use clearly marked unmeasured defaults. It omits original sample wording from XML. Text budgets do not measure glyphs or promise fit.

`fit` assigns distinct replaceable slots by type and budget and prefers actual authored slide examples over bare layouts. If no match fits, it returns `container-review` for text-only reflow where a fallback exists, otherwise `template-redesign`. `prompt` includes at most five candidate compositions, a compact subset of their XML fields, and the requested units. The output is a proposed mapping or design brief, not a new slide. Arbitrary authored-slide cloning and machine application of that mapping are not in this iteration. Visually assess paragraph balance, whitespace and charts before approving.

## 3. Research notes

```text
research collect  (db, source, uri='', ocr=False)
research search   (db, query, limit=8)
research note     (db, note)
research notes    (db, limit=30)
```

`note` fields: `question`, `text`, `kind` (`observation`, `inference`, `hypothesis`, `gap`), `passageIds`. An observation must cite an indexed passage. Citations preserve source ID, local file name, optional URI, source checksum and page/line/block locator. Feed in local source files after the brief is approved. Local indexing, selective OCR and lexical retrieval reuse the v0.6 evidence database; see its source format support. This is a local collector, not an autonomous Internet crawler or fact checker. Notes stay private until you explicitly use them in slide content.

## 4. Durable workflow and AI exchange

```powershell
ppb pipeline enqueue --args examples/workflow/queue_args.json
ppb pipeline run --args examples/workflow/run_args.json
```

- A queue database runs the oldest unfinished job first. `run` processes up to 12 stages by default, stopping when idle or at a waiting checkpoint. The head blocks later jobs until resolved. A parallel stage is an array of 2–4 distinct, compatible, allowlisted read operations. The job does not advance until all finish, and a failed stage is recorded.
- `strategy.v1` can run locally or pause for a predefined AI exchange. The result of an approved strategy is linked to `template.v1` by its typed `brief` slot; do not pass it twice. `research.find.v1` can follow the approved strategy or template step, including in parallel with template inspection when the research query is independent of the template. Research ingestion, note creation, PPTX and video building are independent operations outside this initial queue. Module contracts, not imports across implementations, define the links.
- AI mode returns `ticket.prompt` and `ticket.responseEnvelope`. Send those two explicitly to the user’s chosen AI or edit the draft values locally. Keep `jobId`, `step`, `port`, and `requestId` unchanged. Submit `{"db":"output/workflow/queue.sqlite3","job":1,"response":{…}}` with `ppb pipeline submit --args response_args.json`. A wrong request, invalid schema or changed decision/success criterion is rejected, leaving the job paused. No automatic provider calls are made.
- `pipeline review` requires `{"db":"…","job":1,"approve":true}`. A false value cancels the job; true permits the next `run`. Local strategy also pauses for review. `pipeline status` takes `db` and optional `job`. After a worker interruption, `pipeline recover` with `job` and `confirmed_stopped:true` requeues the stage **only after** you verify the old process is gone. For an always-on runner, call `pipeline-run` from a trusted local scheduler; this release does not start a daemon on its own.

## 5. Native PowerPoint acceptance

Supported in `ppb build` and `ppb project ROOT build`. Add `slide.attributes.nativeShow` with `schemaVersion:2`, `mode:"next"` or `"narration"`, plugin `terminal`, `blackboard` or `tv`, `title`, and `frames` (`lines`, and `atMs` for narration). Narration also needs `restoreMs` and an embedded MP3 with longer duration. This is one native body-slot sequence per single-column slide and all times use the slide-entry clock. Vary `lines` in each frame to update/clear displayed content. The panel is opaque and editable; its native exit reveals the original shapes underneath. It does not execute terminal contents. Audio is separate with hidden media controls. The legacy `media-build` uses `temporaryShows` schema 1 and explicitly rejects the native format. None of the richer media plugins were silently substituted for native effects; PPTX-native turntable, globe, album and chart focus remain open. PDF export removes native panels from a temporary copy to keep the original body visible.

In desktop Microsoft PowerPoint, open `demo/Native_Show.pptx`, start Slide Show **from slide 3** and verify:

1. Original body first; Next displays the terminal on slide 3, Next updates the command, Next restores the original body. Only the next press advances to slide 4. Check with both keyboard and your normal presenter remote.
2. Slide 4 plays its narration and changes on its own: board opens at 0.60 s, gains the second line at 1.30 s, and clears at 2.10 s. Expect no video or player controls. Re-enter the slide and repeat.
3. Check the PowerPoint Animation Pane and note any repair warning, early visibility, unwanted slide advance or timing error. Native playback is **not verified on Windows or Mac** here; static LibreOffice renders and XML tests cannot certify this.

OOXML reference: [Microsoft visibility attribute values](https://learn.microsoft.com/en-us/openspecs/office_standards/ms-oi29500/0b35ab0b-2029-4180-8a76-8d784dac1d2b). The click sequence follows PresentationML `mainSeq`/`onNext` patterns; the package contains no temporary-show video parts.
