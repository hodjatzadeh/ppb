# Architecture audit and implementation delta — v0.4 preview

Source: `PPB_Project_Architecture_v0.1.md`, especially §§2–5 and 7–14; `Last_10_conversations.md` preserves one earlier architecture record. The v0.1 proposal is unchanged. This file describes what runs, not owner approval of an architecture change.

| Area | v0.1 / prior conversation | Current implementation |
|---|---|---|
| Domain | Semantic entities and stable IDs; content independent of rendering | Implemented in outline. Dataclasses for existing entities; Pydantic v2 validates chart/photo/process at the JSON boundary and exposes field constraints. No full core-model migration or finalized JSON Schema/XSD. |
| Serialization | Canonical JSON plus equivalent XML | Basic and legacy text XML import and canonical JSON. The original examples agree semantically. New visuals are JSON-only; rich XML parity and an XML writer remain open. Stdlib XML reads input; `lxml` underlies python-pptx/OOXML, not a standalone XSD validator. |
| CLI/UI | Typer recommended; PySide6 later | argparse and Tkinter remain preview choices. HTML is an offline prompt workbench, not a wrapper that executes local processes. No approval to replace the proposed stack was recorded. |
| Renderer | python-pptx, separate template and style, per-type components | Retained. Matplotlib exports static charts, Pillow inspects local photos, python-pptx draws editable process shapes. No Plotly/Kaleido/NetworkX until there is a requirement for those backends. |
| PDF | Independent conversion backend | LibreOffice preview adapter with `pypdf` page count and exact size checks, no fit-to-paper step. Only small converter rounding is normalized; significant mismatches fail without replacing the prior PDF. LibreOffice font/render fidelity and Microsoft PowerPoint parity are separate. |
| Tests | Unit, integration, conversion and visual checks | pytest suite and GitHub Actions matrix. Visual demo inspected manually. Windows GUI, rendered snapshot suite, and audible native PowerPoint autoplay remain open. |

Visual requests are an optional second pass. One chart, photo or process on the single-column layout. Slide text remains; a 420-character / seven-line cap is a drafting limit, not a full wrap/overflow proof for all fonts and templates. New asset support uses supplied PNG/JPEG in an explicit local folder. No asset acquisition, unsupported SmartArt, multiple visual slots or arbitrary geometry. Matplotlib charts are not editable inside PowerPoint and complex-script chart labels are not verified.

## Handoff and owner decisions

1. Review this delta and explicitly approve which of the deviations to retain before revising the architecture baseline. In particular, decide whether to migrate the remaining models to Pydantic and replace argparse/Tkinter with Typer/PySide6.
2. Run the validation checklist and test on the intended Windows PC with the actual fonts, LibreOffice, Microsoft PowerPoint and real narration.
3. Before a public GitHub push, choose a license, confirm template/fixture redistribution rights or replace them, and run the matrix remotely. Do not publish conversation rolls, uploads, user files, or the private handoff ZIP wholesale.
4. Next engineering priorities: schema/legacy compatibility, robust measured overflow, complex-script chart rendering, expanded layout slots and visual regression; voiceGen and timeline only after the interface is defined. See latest backlog for status.
