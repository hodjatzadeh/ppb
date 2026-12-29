PPB RESOURCE GUIDE — v0.4-dev

Goal: use AI for strategy, evidence and selected writing; let PPB build and rebuild the actual PPTX on the PC. Keep a short approved strategy brief and structured data instead of passing the full project archive to AI repeatedly.

TRACK A — RESEARCH AND INPUT CREATION

1. Strategy first. When asked to set up a presentation around a title, start with the audience, desired decision and context. Read the two persuasion documents only in this phase, unless strategy is explicitly reopened:
   - Presentation_Analysis_and_Persuasion_Framework_English.docx: define success, map the overall argument before individual slides, distinguish slide content from narration, and plan how the final arguments converge. Treat its scoring model as provisional.
   - Styles_of_Persuasion_In_Depth.docx: identify the audience’s barrier and select fitting persuasion routes, sequencing and tone. Do not use the taxonomy as a checklist of techniques to include.
   Produce an overall rationale, section-by-section rationale, proposed slide types, tone of voice, and the evidence needed. Ask for approval before conducting broad research or composing the deck.
2. Search after approval. Reuse the brief, not the two source documents. Seek only the evidence needed for the agreed argument. Record source, date and relevant slide; separate sourced claims from assumptions and mark gaps.
3. Prepare input. Read Basic_Formats.md when supplied titles and bodies or when exchanging a simple XML presentation/section. It describes the attribute-based authoring format, not the canonical XML. PPB imports simple XML, initializes IDs and produces canonical JSON, a fillable data-request file and a scoped AI prompt. A missing heading stays missing until answered. Keep IDs after import; do not regenerate them from reordered basic XML. Use ppb_presentation_example_v0.1.json and .xml as equivalent interchange examples, not final schemas. Both say ready but have only one content slide in their section and therefore fail strict validation.
4. Enrich content only where needed. Have the app request only fields its renderer can validate and use. The six-step process request includes its actual step and label limits; do not ask AI for a payload the app cannot render. Paragraph and list are supported. In the optional enrichment pass, canonical JSON supports one bar/line chart, local JPEG/PNG, or editable process on an eligible single-column slide. Read the generated request for limits; leave missing evidence or assets as null. After content is settled, request any missing presenter scripts separately. Re-export locally after edits.

TRACK B — PPB APPLICATION DEVELOPMENT AND EXPORT

- PPB_Project_Architecture_v0.1.md: read relevant sections before changing the model, validation, serialization or rendering. Read docs/ARCHITECTURE_DELTA_v0.4.md for implemented behavior and handover. Separation: content, style, template, renderer. Product proposals are not blanket approvals.
- PPB_Project_Backlog_v0.2.md: historical baseline. Use PPB_Project_Backlog_v0.4.md for current progress, open decisions and next steps; log changes as work proceeds and do not mark unverified features Done.
- Basic_Formats.md: consult when changing the basic XML importer or tests. The supplied Markdown contains examples and prose, not one machine-readable XML document; import an actual XML instance.
- ppb_presentation_example_v0.1.json and .xml: fixtures for semantic equivalence and validation. Do not consult during topical research.
- Template.pptx: consult for layout, placeholder geometry, supported presentation roles and style defaults; not a research source. Required layout roles: Cover, Presentation, Section, Slide, Slide2C, SlideCompare, References, Final. MainTitle and Reference are aliases in the supplied file. This file is the reference template, not formal approval of all copies or custom templates. The app validates role names and expected placeholder slots before export.
- Last_10_conversations.md: rolling detailed decision history. last_50__Compressed_Conversation_result.md: rolling short history. Consult them for continuity and handoffs, not as topical research. Update the current thread or append a new one, keeping only up to 10/50 verified records.
- Audio: consult docs/VOICE_HANDSHAKE.md when implementing the local handoff or API. Export the expected MP3 filenames by stable slide ID, drop received MP3s in the chosen folder, scan, and export. The app embeds bytes and writes timing, but autoplay must be heard in desktop PowerPoint before marking it verified. No API credentials, speech downloads or AI file assembly are required for the implemented local workflow.

- site/index.html: offline guide and prompt generation. For release or backend changes use docs/VALIDATION.md; use the project resource panel to upload the standalone guide and updated history copies, as workspace files do not automatically replace uploaded project resources.

## v0.5: curated and narration paths

Consult the curated catalog, builder TXT and source PPTX **only** for curated content selection/integration, not for general strategy or routine research. The catalog is an inventory; `ppb catalog` marks implemented variants and `ppb capabilities` carries constraints for compact data requests. Use `docs/PROJECT_WORKFLOW_v0.5.md` for local project, bilingual speech, VoiceGen transfer and diagnostics. Never send the source asset or database to an external service just to render a presentation.

## v0.6: source research, voice and timed media

Use the approved brief and the local evidence index (`ppb evidence … search`) to obtain only the passages needed. Hidden research groups remain separate from deck inputs. Open [the v0.6 workflow](PROJECT_WORKFLOW_v0.6.md) for deployment, and use machine-readable `ppb workbench capabilities` for plugin data contracts; consult the [architecture delta](ARCHITECTURE_DELTA_v0.6.md) and matching backlog for development. For voice issues read `ppb/advanced/speech.py` or the separately documented Persian exchange, not the persuasion files.
