# PPB v0.8 modular migration backlog

- [x] Checked the supplied v0.1 architecture (original and connected copy identical), v0.7 workspace sources, handoff availability and regression evidence. The approved v0.1 source stays unchanged.
- [ ] Establish a proposed contract-first module map and GitHub migration guide.
- [ ] Implement a bounded recovery adapter for existing FIFO ports; preserve v0.7 commands and queues.
- [ ] Package each proposed module with its current source, independent entry point, UI and installation/help. Extract independently installable providers later, following approval.
- [ ] Add isolated failure/resume and bundle smoke tests, then run the final regressions.
- Runtime changes underway: lazy provider boundaries for deployed FIFO ports; correlated persisted recovery with local file or JSON replacement, explicit retry/cancel, and structured event history. ZIPs will be source handoff packs over the shared v0.8 runtime, not claimed as separately installable plugin wheels.

## Handoff status
- [x] Contract-first architecture, boundary/profile catalog, registry and diagnostics design, and GitHub migration guide.
- [x] Recovery, adapter, correlation and source-discovery changes; original architecture unchanged.
- [x] Eleven scoped source ZIPs, shared runtime, and module help/launchers. All eleven ZIP help launchers ran in Linux.
- [ ] Independently installable providers; recovery ports for authoring/project/narration/PPTX/PDF/video; approved-release updater and global diagnostics; typed managed media substitutions; task-specific UI for each module.
- [ ] Desktop UI launch and workflow acceptance on a Tk-enabled machine; Microsoft PowerPoint native slideshow acceptance; optional Kokoro weights test in a configured run.
