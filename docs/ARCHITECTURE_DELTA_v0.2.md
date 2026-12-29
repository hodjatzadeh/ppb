# Architecture delta v0.2-dev — handover

Read alongside Architecture v0.1, not as approval of its open product decisions.

- Editorial and application pipelines are separate. Strategy brief approved before broad research; keep only the brief for subsequent phases. No AI calls in PPB; `prepare` exports draft canonical JSON, a request form and a scoped AI prompt. `apply` imports answers by ID without overwriting populated fields. Additional script requests are optional. Technical capabilities currently advertise paragraph and list only; visual formats are not advertised as renderable.
- Basic XML roots: `Presentation` or standalone `Section` (wrapped as a one-section deck using its title/heading). Plain-text slide bodies map to paragraphs. Missing headings are accepted for drafting; final build requires slide headings, sections with at least two slides and nonempty content. Basic labels have 20/35-character limits; those limits are not retroactively applied to existing canonical examples. Basic IDs are initialized from order, then treated as stable in canonical JSON. Uploaded examples marked `ready` contain one slide and fail strict validation.
- Template matching by eight named roles, `MainTitle` and `Reference` aliases. Placeholder indices are defined in `ppb/rendering/template.py`. Original template remains untouched. `Slide2C` falls back to splitting the body area when only slot 14 exists; use two content blocks for two populated columns. Section and presentation index hyperlinks use output deck relationships. The one-section presentation index is omitted provisionally.
- `ppb/desktop.py` (Tkinter) and CLI reuse import, prepare/apply, render and voice services. Two configurable text colors, three font-family groups, role-based point sizes; defaults reference inspected layout sizes where available. Background/theme recoloring is not included. `python-pptx` and `lxml` are runtime dependencies; Tk/Tcl is provided by the Python installation; pytest is optional for development.
- See `VOICE_HANDSHAKE.md` for the implemented folder workflow and experimental embedded-media adapter. Domain objects do not depend on PowerPoint APIs.

## Resume here

1. Run `python -m pytest -q`. Then run desktop GUI and PowerPoint on the actual target PC; test template layout and real MP3 playback before calling the feature production-ready.
2. Implement capability registry for chart/photo/native shapes by adding a typed payload validator and renderer before exposing a request. For example, only after a concrete six-step component is approved should its prompt carry `maxItems: 6` and measured label limits.
3. Implement voiceGen API and manual timeline assignment only after confirming target provider/interface and supported desktop/PowerPoint versions. Add regression tests for new layouts and stronger preflight (overflow, font fallback, invalid audio).
4. Pending from v0.1: formal schema/XSD and XML writer, full domain editing/reordering, PDF backend, template approval, and cross-platform QA.
