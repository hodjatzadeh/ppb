# PPB Project Architecture

**Project:** PowerPoint Builder (PPB)\
**Architecture version:** 0.1 (proposed baseline)\
**Date:** 2026-12-25\
**Status:** Design proposal; product-owner decisions are listed
explicitly.

## 1. Purpose and design principles

PPB converts structured presentation data into a styled PowerPoint
document. Its central job is not to store slide geometry in the content
file. It is to understand a presentation semantically, validate it,
select suitable approved layouts, and render it consistently.

The architecture separates:

1.  **Document model:** Presentation, sections, slides, references and
    special pages.
2.  **Content model:** Paragraphs, lists and later charts, shapes,
    images, tables and other typed blocks.
3.  **Style model:** Theme, colors, fonts, sizes and later
    component-specific visual rules.
4.  **Template model:** Approved PowerPoint Slide Masters, layouts and
    reusable visual components.
5.  **Renderer:** Converts the validated model into PPTX and, through a
    separate conversion stage, PDF.
6.  **Interfaces:** CLI first; UI later, calling the same application
    services.

Core principles:

-   Content is independent from visual layout.
-   JSON is the canonical interchange format for MVP. XML is a supported
    alternative serialization of the same model, not a second
    independent design.
-   Python domain models are the in-memory source of truth.
-   Every mutable entity has a stable ID. Titles and headings are
    human-readable labels, not database primary keys.
-   Index lists are derived from the ordered entity collections. They
    should not be separately hand-maintained.
-   The renderer uses approved templates and layout components. Content
    data must not contain arbitrary PowerPoint coordinates.
-   Unknown or unsupported content types produce explicit validation
    errors or warnings; they are never silently discarded.
-   Rendering should be deterministic for the same input, template
    version, style and renderer version, as far as the PowerPoint/PDF
    environment allows.

## 2. Recommended entity model

``` text
Document (abstract/future root)
└── PresentationDocument
    ├── OpeningPage (Cover; special page, not a Slide)
    ├── Presentation
    │   ├── id, title, heading?
    │   ├── attributes
    │   ├── sections[1..63]
    │   │   └── Section
    │   │       ├── id, title, heading?
    │   │       ├── attributes
    │   │       └── slides[2..255]
    │   │           └── Slide
    │   │               ├── id, title, heading, shortHeading (derived)
    │   │               ├── attributes
    │   │               ├── referenceIds[]
    │   │               ├── content[]
    │   │               └── presenterScript?
    │   └── derived presentation index
    ├── ReferencesCollection (special collection, title fixed to "References")
    │   ├── heading?
    │   ├── reference records[]
    │   └── generated ReferencePages[] (not ordinary Slides)
    └── ClosingPage (special page; not a Slide)
```

### 2.1 Document and Presentation

`Document` is a conceptual future abstraction, allowing PPB eventually
to support other document types. MVP implements `PresentationDocument`
only. Do not build a generic document framework before the presentation
workflow works.

`Presentation` is the content container and has:

  --------------------------------------------------------------------------------------
  Field            Type                                Required Rule
  ---------------- ---------------------- --------------------- ------------------------
  `id`             string                                   Yes Stable, immutable
                                                                identifier; unique in
                                                                document.

  `title`          string                                   Yes Non-empty after
                                                                trimming.

  `heading`        string                                    No If supplied, unique
                                                                within its defined
                                                                heading scope.

  `attributes`     object                                    No User-defined metadata;
                                                                not a place for renderer
                                                                geometry.

  `sections`       array of Section                         Yes 1--63 sections, in
                                                                presentation order.

  `index`          derived                             No input Ordered list of section
                                                                titles/IDs, computed
                                                                from `sections`.

  `opening`        OpeningPage                               No Cover
                                                                configuration/content.

  `closing`        ClosingPage                               No Final page
                                                                configuration/content.

  `references`     ReferencesCollection                      No Special references
                                                                collection.
  --------------------------------------------------------------------------------------

### 2.2 Section

  ------------------------------------------------------------------------
  Field            Type                          Required Rule
  ---------------- ---------------- --------------------- ----------------
  `id`             string                             Yes Stable, unique
                                                          identifier.

  `title`          string                             Yes Unique among
                                                          sections in the
                                                          presentation
                                                          after normalized
                                                          comparison.

  `heading`        string                              No Unique among
                                                          supplied section
                                                          headings.

  `attributes`     object                              No Custom metadata.

  `slides`         array of Slide                     Yes 2--255 slides
                                                          for a
                                                          publishable
                                                          presentation.

  `index`          derived                       No input Ordered distinct
                                                          slide-title
                                                          groups; see
                                                          index rules.
  ------------------------------------------------------------------------

A Section is an organizational unit, not necessarily a single PowerPoint
page. A section-divider/index page may be generated from it by the
renderer.

### 2.3 Slide

  ----------------------------------------------------------------------------------------
  Field               Type                                 Required Rule
  ------------------- ----------------------- --------------------- ----------------------
  `id`                string                                    Yes Stable, immutable
                                                                    identifier; unique in
                                                                    the document.

  `title`             string                                    Yes Topic/title shown in
                                                                    indexes and used as a
                                                                    human-readable
                                                                    selector. Repetition
                                                                    is allowed only in
                                                                    adjacent runs within
                                                                    one section.

  `heading`           string                                    Yes Main slide heading;
                                                                    unique across all
                                                                    slides in the
                                                                    presentation after
                                                                    normalization.

  `shortHeading`      derived                        Yes at runtime Initials of every word
                                                                    in `heading`, in
                                                                    order; globally unique
                                                                    across slides. Do not
                                                                    author manually.

  `attributes`        object                                     No Custom metadata.

  `referenceIds`      array\[string\]                            No IDs of reference
                                                                    records used by this
                                                                    slide.

  `content`           array\[ContentBlock\]                     Yes Ordered content
                                                                    blocks. MVP permits
                                                                    Paragraph and List
                                                                    only.

  `presenterScript`   string or structured                       No Stored in the model.
                      notes                                         Exporting it to
                                                                    PowerPoint speaker
                                                                    notes is a separate
                                                                    capability and should
                                                                    not be assumed to work
                                                                    in MVP.

  `layoutKey`         string                                     No Optional semantic
                                                                    layout request,
                                                                    e.g. `single_column`
                                                                    or `two_column`; must
                                                                    resolve to an approved
                                                                    layout. Not raw
                                                                    coordinates.
  ----------------------------------------------------------------------------------------

### 2.4 Content blocks

Every content block has a stable `id`, a `type`, a required `title`, and
optional `description` and `link`. The `title` is the block's semantic
label; for a paragraph it functions as the subheading. This follows the
stated requirement that content elements have a title. If the owner
later decides plain paragraphs may be untitled, that can be relaxed in a
schema version change.

**MVP: Paragraph**

  Field           Type                    Required Meaning
  --------------- --------------------- ---------- ------------------------------------
  `id`            string                       Yes Stable block ID.
  `type`          literal `paragraph`          Yes Discriminator.
  `title`         string                       Yes Paragraph subheading.
  `text`          string                       Yes Paragraph body.
  `description`   string                        No Additional description/annotation.
  `link`          Link                          No Optional associated hyperlink.

**MVP: List**

  -------------------------------------------------------------------------
  Field            Type                           Required Meaning
  ---------------- ----------------- --------------------- ----------------
  `id`             string                              Yes Stable block ID.

  `type`           literal `list`                      Yes Discriminator.

  `title`          string                              Yes List title.

  `items`          array\[string\]                     Yes At least one
                                                           item; each item
                                                           is plain text in
                                                           MVP.

  `ordered`        boolean                              No Defaults to
                                                           `false`.

  `description`    string                               No Optional
                                                           description.

  `link`           Link                                 No Optional
                                                           associated
                                                           hyperlink.
  -------------------------------------------------------------------------

**Later content types (not MVP):** `text`, `titledList`, `chart`,
`shape`, `image`, `table`, `diagram`, `video`, `audio` and richer text
runs. Each type should have a typed schema and renderer, not arbitrary
unvalidated dictionaries. A future chart should carry data and semantic
chart intent separately from its visual specification. A future shape
should describe semantic geometry/meaning, not embed PowerPoint XML in
the content file.

**Link model:** use an object such as
`{ "url": "https://...", "label": "Source" }`. Do not use bare strings
for links because a label and URL are different information.

### 2.5 References

There are two distinct concepts:

-   A slide's `referenceIds`: links from a slide to the sources
    supporting its content.
-   The presentation's `ReferencesCollection`: a special end-matter
    collection titled exactly `References`, optionally with a heading,
    containing reference records.

A reference record should have a stable ID and structured fields such as
`authors`, `title`, `year`, `publisher`, `url`, `doi`, `accessedAt` and
optional `citationText`. The precise citation standard (APA, Chicago,
IEEE, custom) is a product decision for a later task.

The renderer can paginate reference records into one or more
`ReferencePage` instances. These are generated special pages, not
ordinary Slide entities and do not count toward the 2--255 slides per
section limit. Duplicate references should be deduplicated by ID, not by
comparing rendered citation strings.

### 2.6 Opening and closing pages

`OpeningPage` (Cover) and `ClosingPage` (Final/Thank You) are special
presentation-level objects. They do not have Slide IDs, slide headings
or slide references, and do not count toward section slide limits. They
may have their own content fields and template/layout keys.

Generated index pages and section-divider pages are also
renderer-generated special pages. They are not content Slides and do not
count toward the section limits.

## 3. Identity, titles, headings and index rules

### 3.1 Stable IDs are the authoritative identity

Titles can change and can repeat under defined rules. Therefore,
commands that edit/delete entities should use IDs wherever possible.
Human-readable title selectors are convenience selectors only.

Suggested ID format: UUID/ULID strings, e.g. `sec_01J...`, `sld_01J...`,
`blk_01J...`, `ref_01J...`. IDs must not be derived from titles because
titles are editable.

### 3.2 Normalization and uniqueness

Before comparison:

1.  Trim leading/trailing whitespace.
2.  Normalize Unicode to NFKC.
3.  Collapse repeated internal whitespace to one space.
4.  Compare using Unicode `casefold()`.

Recommended rules:

-   Presentation title: required; unique only within the document
    context (there is no global repository in MVP).
-   Section titles: required and unique within one presentation.
-   Slide titles: may repeat within a section only as one consecutive
    group. The same title may appear in another section.
-   Slide headings: required and globally unique across all slides in
    the presentation.
-   Slide short headings: derived and globally unique across all slides
    in the presentation.
-   Presentation and section headings: optional; supplied headings must
    be unique within their own entity scope. Cross-type uniqueness is
    not required unless later decided.
-   Content-block IDs: unique within the document; content-block titles
    need not be unique.

### 3.3 Short heading algorithm

`shortHeading` is computed from `heading`:

1.  Normalize Unicode (NFKC).
2.  Split into words using whitespace.
3.  For each word, take its first alphanumeric character after leading
    punctuation.
4.  Concatenate those characters in the original order.
5.  Uppercase the result.

Example: `Market Entry Strategy` → `MES`.

Do not silently shorten, truncate or add numeric suffixes when a
collision occurs. A collision is a validation error because the short
heading is intended as a unique selector. Punctuation-only tokens are
ignored. If no alphanumeric character remains, validation fails.

### 3.4 Index lists are derived

Do not store independently editable `indexList` arrays in the canonical
input. Derive them from the ordered child arrays to prevent stale
indexes after insertions, deletions or renames.

-   Presentation index: ordered section references, displaying each
    Section title once.
-   Section index: ordered distinct Slide-title groups. If two or more
    adjacent slides share a title, show one index entry for that title
    and associate it with the IDs of all slides in the group.
    Clicking/selecting the entry resolves to the first slide in the
    group by default.
-   The actual slide order remains the order of the `slides` array.
    Index order must never be sorted alphabetically.

This resolves the conflict between a unique section index list and the
permission for adjacent slides to share a title. A title-based selector
returns the first matching slide; an ID selector can target any member
of the group.

### 3.5 One-section presentation rule (provisional)

The statement that a one-section Presentation and its Section share the
same title, heading and index list needs a precise interpretation
because the presentation index lists sections while a section index
lists slides. Proposed behavior:

-   If there is exactly one Section, the Presentation title and heading
    inherit from that Section unless explicitly supplied.
-   Do not render a redundant presentation-level index page. The Section
    index remains the slide index.
-   Keep the two index concepts distinct in the data model.

This is recorded as an open product decision. If literal identical index
data is required, the model needs a different definition of `IndexList`.

## 4. Limits and validation states

For a publishable document:

-   Presentation contains 1--63 Sections.
-   Each Section contains 2--255 Slides.
-   A document may contain up to 16,065 ordinary Slides under these
    limits (63 × 255), excluding Cover, Closing, generated index pages
    and Reference pages.
-   References and reference pages do not count as ordinary Slides.

A practical authoring exception is recommended:
`documentStatus: "draft"` may allow incomplete sections (including a
temporary one-slide section) and missing content while editing.
`documentStatus: "ready"` or an explicit publish/export validation must
enforce the full constraints. Draft mode must not silently produce a
final PPTX that violates the publish rules; it should report warnings
and block strict export unless the user explicitly chooses a preview
mode.

Validation should be layered:

1.  **Syntax validation:** valid JSON/XML, supported schema version.
2.  **Field validation:** required fields, types, lengths and allowed
    content block types.
3.  **Structural validation:** section/slide counts, IDs, nesting and
    order.
4.  **Semantic validation:** uniqueness, title grouping, short-heading
    collisions, valid reference IDs, supported layout keys.
5.  **Render preflight:** missing fonts, unavailable images, unsupported
    blocks, overflow risks and template compatibility.

Errors should include a stable code and a precise path,
e.g. `sections[1].slides[2].heading`, not just a generic failure
message.

## 5. JSON and XML syntax

### 5.1 Canonical JSON example

JSON is the primary MVP format because it maps naturally to Python
dictionaries/lists, is easy to validate, and can be consumed by future
UIs and APIs. Use a schema-version field and a document type
discriminator.

``` json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "format": "ppb.presentation",
  "schemaVersion": "1.0.0",
  "documentStatus": "ready",
  "presentation": {
    "id": "pres_demo_001",
    "title": "Market Overview",
    "heading": "Market Overview and Strategic Context",
    "attributes": {
      "owner": "Strategy Team"
    },
    "sections": [
      {
        "id": "sec_context",
        "title": "Market Context",
        "heading": "Understanding the Market",
        "attributes": {},
        "slides": [
          {
            "id": "sld_context_001",
            "title": "Market Size",
            "heading": "The Market Is Expanding",
            "attributes": {},
            "referenceIds": ["ref_report_2026"],
            "content": [
              {
                "id": "blk_par_001",
                "type": "paragraph",
                "title": "Recent Growth",
                "text": "The market has expanded over the measured period.",
                "description": "Replace this sample with validated source data."
              },
              {
                "id": "blk_list_001",
                "type": "list",
                "title": "Key Drivers",
                "ordered": false,
                "items": [
                  "Increasing customer demand",
                  "New distribution channels",
                  "Improved product availability"
                ]
              }
            ],
            "presenterScript": "Explain the growth drivers and qualify the evidence."
          }
        ]
      }
    ]
  },
  "opening": {
    "enabled": true,
    "titleMode": "presentation_title"
  },
  "references": {
    "title": "References",
    "heading": "Sources and Further Reading",
    "items": [
      {
        "id": "ref_report_2026",
        "authors": ["Example Research Group"],
        "title": "Annual Market Report",
        "year": 2026,
        "url": "https://example.org/report"
      }
    ]
  },
  "closing": {
    "enabled": true,
    "title": "Thank You"
  }
}
```

`shortHeading`, `presentation.index` and `section.index` are
deliberately omitted: they are computed. `style` should normally be
supplied as a separate versioned style resource or execution option, not
mixed into content. A future schema may allow a document-level
`styleRef`.

### 5.2 XML equivalent

XML must represent the same semantic model and ordering. The following
is an illustrative instance, not yet the final XSD:

``` xml
<?xml version="1.0" encoding="UTF-8"?>
<ppb:PresentationDocument
    xmlns:ppb="https://ppb.example/schema/presentation/1.0"
    schemaVersion="1.0.0"
    documentStatus="ready">
  <ppb:Presentation id="pres_demo_001">
    <ppb:Title>Market Overview</ppb:Title>
    <ppb:Heading>Market Overview and Strategic Context</ppb:Heading>
    <ppb:Attributes>
      <ppb:Attribute name="owner" type="string">Strategy Team</ppb:Attribute>
    </ppb:Attributes>
    <ppb:Sections>
      <ppb:Section id="sec_context">
        <ppb:Title>Market Context</ppb:Title>
        <ppb:Heading>Understanding the Market</ppb:Heading>
        <ppb:Attributes/>
        <ppb:Slides>
          <ppb:Slide id="sld_context_001">
            <ppb:Title>Market Size</ppb:Title>
            <ppb:Heading>The Market Is Expanding</ppb:Heading>
            <ppb:ReferenceIds>
              <ppb:ReferenceId>ref_report_2026</ppb:ReferenceId>
            </ppb:ReferenceIds>
            <ppb:Content>
              <ppb:Paragraph id="blk_par_001">
                <ppb:Title>Recent Growth</ppb:Title>
                <ppb:Text>The market has expanded over the measured period.</ppb:Text>
                <ppb:Description>Replace this sample with validated source data.</ppb:Description>
              </ppb:Paragraph>
              <ppb:List id="blk_list_001" ordered="false">
                <ppb:Title>Key Drivers</ppb:Title>
                <ppb:Items>
                  <ppb:Item>Increasing customer demand</ppb:Item>
                  <ppb:Item>New distribution channels</ppb:Item>
                  <ppb:Item>Improved product availability</ppb:Item>
                </ppb:Items>
              </ppb:List>
            </ppb:Content>
            <ppb:PresenterScript>Explain the growth drivers and qualify the evidence.</ppb:PresenterScript>
          </ppb:Slide>
        </ppb:Slides>
      </ppb:Section>
    </ppb:Sections>
  </ppb:Presentation>
  <ppb:Opening enabled="true" titleMode="presentation_title"/>
  <ppb:References title="References">
    <ppb:Heading>Sources and Further Reading</ppb:Heading>
    <ppb:Reference id="ref_report_2026">
      <ppb:Authors><ppb:Author>Example Research Group</ppb:Author></ppb:Authors>
      <ppb:Title>Annual Market Report</ppb:Title>
      <ppb:Year>2026</ppb:Year>
      <ppb:URL>https://example.org/report</ppb:URL>
    </ppb:Reference>
  </ppb:References>
  <ppb:Closing enabled="true">
    <ppb:Title>Thank You</ppb:Title>
  </ppb:Closing>
</ppb:PresentationDocument>
```

The JSON and XML examples are two encodings of one model. Do not
maintain two unrelated implementations. Parse both into the same Python
domain models, then run the same validators and renderer.

## 6. Editing and command syntax

There are two layers: a Python API and, if desired later, a small
user-facing command language. Do not invent a second syntax before the
Python API is stable.

Recommended Python API:

``` python
slide = doc.get_slide(slide_id="sld_context_001")

# Normal Python assignment works with literal values and variables alike.
slide.title = "Updated Market Size"
new_heading = "Demand Continues to Expand"
slide.heading = new_heading

# Explicit method form is useful for generic commands and UI bindings.
slide.set_attribute("heading", new_heading)

# Content is edited by stable block ID.
slide.update_block("blk_par_001", text=paragraph_text)
slide.delete_block("blk_list_001")
```

A compact command syntax could be layered on top:

``` text
slide("sld_context_001").title = "Updated Market Size"
slide("sld_context_001").set("heading", $new_heading)
slide("sld_context_001").delete()
```

The `$variable` notation is a proposed command-language convention, not
Python syntax. In Python, simply pass the variable value:
`slide.heading = new_heading` or
`slide.set_attribute("heading", new_heading)`. Avoid an ambiguous form
such as `slide.attribute($value)` because it does not identify which
attribute is being changed.

Human-readable selectors can be supported as convenience methods:

``` python
doc.find_slide(section_title="Market Context", slide_title="Market Size")
doc.find_slide_by_heading("The Market Is Expanding")
doc.find_slide_by_short_heading("TMIE")
```

If duplicate slide titles exist,
`find_slide(section_title, slide_title)` returns the first slide in the
consecutive title group. Add an explicit `occurrence` argument or use
the stable slide ID to target a later slide in that group. Do not use
concatenated strings like `sectionTitle_shortHeading` as the primary
key; delimiters, spaces and renames make them fragile.

Mutations should pass through domain methods so uniqueness, indexes and
references are revalidated. Direct list manipulation should not be
exposed as the supported public API.

## 7. Style and template boundary

The content document should not contain font sizes, colors, shape
coordinates or PowerPoint-specific styling. Those belong in Style and
Template resources.

Recommended separation:

-   **Data:** titles, headings, paragraphs, list items, references,
    presenter script.
-   **Style:** palette, font families, font sizes, weights, spacing
    scale and component-level tokens.
-   **Template:** approved `.pptx` Slide Master, layouts, placeholders,
    reusable shapes and visual component definitions.
-   **Layout intent:** optional semantic request such as
    `single_column`, `two_column`, `comparison`; renderer maps it to an
    approved layout.

For an execution with a user style override, clone/load the approved
default template into a separate working instance and apply the override
there. Never mutate the canonical approved template file. MVP overrides:
color, font family and font size.

The goal of unique charts and shapes should be addressed through **typed
visual components**. A chart's data and chart type are content; colors,
labels, typography, axes, aspect ratio and placement are visual
specification. This lets the same chart data be rendered in different
approved styles without rewriting the data.

## 8. Rendering pipeline

``` text
JSON or XML input
      ↓
Parser / deserializer
      ↓
Python domain model
      ↓
Schema + semantic validation
      ↓
Style resolver + template resolver
      ↓
Layout planner (maps semantic blocks to approved layouts)
      ↓
PPTX renderer
      ↓
PPTX validation / render preflight
      ↓
PPTX output
      ↓
Optional PDF conversion stage
```

The CLI and future UI must call the same application service,
e.g. `build_presentation(document, style, template, output_options)`.
They must not implement separate generation logic.

### 8.1 Initial rendering strategy

Use `python-pptx` as the primary MVP PowerPoint library. It can
open/create presentations and work with slides, shapes, text, images and
common chart types. It is not a complete implementation of every
PowerPoint feature; advanced or unsupported OOXML features may require
carefully isolated `lxml`/OOXML extensions. Keep such extensions in an
adapter layer rather than scattering private XML manipulation throughout
the code.

PDF export should be a separate conversion adapter. `python-pptx`
creates PPTX; it is not itself a PowerPoint-to-PDF rendering engine.
Candidate backends include LibreOffice headless for cross-platform batch
conversion and Microsoft PowerPoint automation on Windows where
installed/licensed. Choose and test the supported backend before
promising identical rendering on all machines.

## 9. Recommended Python libraries

### MVP core

  -----------------------------------------------------------------------
  Library                 Role                    Recommendation
  ----------------------- ----------------------- -----------------------
  `python-pptx`           Create/read/edit PPTX   Primary PPTX renderer.
                          slides, text, shapes,   
                          images and common       
                          charts                  

  `pydantic` v2           Typed domain models,    Recommended
                          validation,             model/validation layer.
                          serialization and       
                          generated JSON Schema   

  `jsonschema`            Validate input against  Optional additional
                          published JSON Schema   external schema
                                                  validation; Pydantic
                                                  may cover most internal
                                                  validation.

  `lxml`                  XML parsing, XSD        Add for XML input and
                          validation and          advanced PPTX features.
                          controlled OOXML        
                          manipulation            

  `Pillow`                Image inspection,       Add when image blocks
                          resizing, format        are implemented; useful
                          conversion and          for template analysis
                          preprocessing           too.

  `pytest`                Unit, integration and   Required development
                          parametrized            dependency.
                          validation/render tests 

  `typer`                 Typed command-line      Recommended CLI layer.
                          interface               
  -----------------------------------------------------------------------

### Later / optional capabilities

  -----------------------------------------------------------------------
  Library / tool          Role                    When to consider
  ----------------------- ----------------------- -----------------------
  `matplotlib`            Static charts,          When chart blocks are
                          high-control plots,     introduced; static
                          SVG/PNG rendering       visual fidelity is more
                                                  important than in-slide
                                                  data editing.

  `plotly`                Interactive-quality     Consider for polished
                          chart design; can       charts and future HTML
                          export static assets    output.
                          with a suitable image   
                          backend                 

  `kaleido`               Static image export for Only if Plotly export
                          Plotly                  is selected.

  `cairosvg`              SVG to PNG/PDF          When SVG assets need
                          conversion              raster conversion.

  `svglib` + `reportlab`  SVG/PDF-related         Optional, depending on
                          workflows               export strategy.

  `networkx` + Graphviz   Relationship diagrams   For future
                          and graph layouts       diagram/shape
                                                  components.

  `rich`                  Better CLI diagnostics  Optional CLI
                          and progress output     quality-of-life.

  `textual` or `PySide6`  Terminal UI or desktop  UI phase; choose one
                          UI                      after workflows are
                                                  validated.

  `hypothesis`            Property-based testing  When entity rules and
                          for complex validators  mutation operations
                                                  mature.
  -----------------------------------------------------------------------

Do not install every library in the first environment. Keep dependencies
modular and add them when a feature requires them.

## 10. Project code architecture

Suggested package layout:

``` text
ppb/
  pyproject.toml
  README.md
  src/ppb/
    __init__.py
    cli/
      app.py
      commands.py
    application/
      build.py
      edit.py
      validate.py
    domain/
      document.py
      presentation.py
      section.py
      slide.py
      content_blocks/
        base.py
        paragraph.py
        list.py
        # chart.py, image.py, shape.py later
      references.py
      indexes.py
      selectors.py
      errors.py
    schemas/
      json/
      xml/
    serialization/
      json_reader.py
      json_writer.py
      xml_reader.py
      xml_writer.py
    styles/
      style_model.py
      resolver.py
    templates/
      registry.py
      loader.py
      approval.py
    rendering/
      planner.py
      pptx_renderer.py
      components/
        cover.py
        index.py
        section.py
        paragraph.py
        list.py
        references.py
        closing.py
    export/
      pdf.py
    diagnostics/
      preflight.py
      report.py
  resources/
    templates/
    styles/
    schemas/
  tests/
    unit/
    integration/
    fixtures/
```

Keep `domain` independent of `python-pptx`. The renderer imports the
domain model; the domain model must not import PowerPoint classes. This
is what allows later HTML rendering or another PPTX backend without
rewriting document semantics.

## 11. Initial template mapping

The uploaded `Template.pptx` contains 8 physical PowerPoint pages, with
layouts/text indicating these roles:

  --------------------------------------------------------------------------
         Physical page Existing layout  Proposed PPB           Domain Slide?
                       name             role            
  -------------------- ---------------- --------------- --------------------
                     1 `Cover`          Opening / Cover                   No

                     2 `MainTitle`      Presentation           No; generated
                                        title and               special page
                                        section index   

                     3 `Section`        Section divider        No; generated
                                        and section             special page
                                        index           

                     4 `Slide`          Standard         Yes, when populated
                                        single-column    from a Slide entity
                                        content layout  

                     5 `Slide2C`        Two-column       Yes, when populated
                                        content layout   from a Slide entity

                     6 `SlideCompare`   Comparison       Yes, when populated
                                        layout           from a Slide entity

                     7 `Reference`      References page        No; generated
                                                                special page

                     8 `Final`          Closing / Thank                   No
                                        You             
  --------------------------------------------------------------------------

This mapping is inferred from the uploaded template's layout names and
placeholder text. It is a starting interpretation, not a formal approval
of the template. The next template-analysis task must inspect actual
masters, placeholders, shape names, fonts, sizes, colors, geometry and
theme relationships.

## 12. Special conditions and expected behavior

  -----------------------------------------------------------------------
  Condition                           Recommended behavior
  ----------------------------------- -----------------------------------
  One section only                    Inherit Presentation title/heading
                                      from the Section if absent;
                                      suppress redundant presentation
                                      index page. Keep presentation and
                                      section index semantics distinct.
                                      Product-owner confirmation
                                      required.

  A section temporarily has one slide Permit in draft mode; block strict
                                      publish/export until it has at
                                      least two slides.

  More than 63 sections               Validation error; do not truncate.

  More than 255 slides in a section   Validation error; do not split
                                      automatically because that changes
                                      editorial structure.

  Duplicate section titles            Validation error after normalized
                                      comparison.

  Duplicate slide titles not adjacent Validation error within that
                                      section.

  Duplicate adjacent slide titles     Allowed; one index entry represents
                                      the consecutive group; title
                                      selector returns first; ID selector
                                      addresses each slide.

  Duplicate slide headings            Validation error across the entire
                                      presentation.

  Duplicate short headings            Validation error; require heading
                                      rewrite rather than automatic
                                      suffixing.

  Heading changes                     Recompute short heading and
                                      validate global collisions.

  Slide title changes                 Recompute section index; stable ID
                                      and references remain intact.

  Slide deletion                      Remove it from ordered collection;
                                      recompute indexes; check inbound
                                      references/links; require explicit
                                      confirmation if deleting the
                                      last/only slides would violate
                                      publish rules.

  Section deletion                    Remove from presentation index;
                                      check whether its slides are
                                      referenced by external links or
                                      commands; do not silently delete
                                      reference records.

  Reordering slides                   Update array order and derived
                                      index; enforce adjacency rule for
                                      duplicate titles.

  Missing reference ID                Validation error; do not silently
                                      omit citation.

  Unused reference record             Allow it, but report it as an
                                      optional warning.

  Same source cited by many slides    Store one reference record and
                                      reuse its ID.

  Missing optional heading            Allowed for Presentation and
                                      Section; do not synthesize one
                                      unless a rendering rule explicitly
                                      requires it.

  Missing required slide              Validation error.
  heading/title                       

  Unknown content block type          Unsupported-type error; preserve
                                      raw input only if an explicit
                                      forward-compatibility mode is
                                      implemented. Never silently drop
                                      it.

  Empty paragraph/list                Reject empty required text/items in
                                      ready mode; draft mode may warn.

  Extremely long text/list            Preflight overflow; renderer may
                                      split content into continuation
                                      slides only if that behavior is
                                      explicitly enabled. Never silently
                                      shrink fonts below template
                                      minimum.

  Font unavailable on rendering       Warning/error according to
  machine                             strictness; report fallback font
                                      and preserve requested font in
                                      metadata.

  Missing/broken image (future)       Preflight error with block path;
                                      never render a silent blank
                                      placeholder in final export.

  Unsupported layout key              Validation error or explicit
                                      fallback warning; never silently
                                      choose an unrelated layout.

  Style override                      Work on a copy of the approved
                                      template; never mutate the
                                      canonical template.

  PowerPoint rendering differs by     Record renderer/backend/font
  machine                             environment; use visual regression
                                      tests on a controlled reference
                                      environment.

  PDF converter unavailable           PPTX may still be generated; report
                                      PDF failure separately and retain
                                      PPTX.

  Crash during output                 Write to a temporary file, validate
                                      it, then atomically move to final
                                      destination. Avoid leaving a
                                      partially written final file.
  -----------------------------------------------------------------------

## 13. Testing and quality gates

MVP tests should cover:

-   JSON and XML parse to equivalent domain objects.
-   Required fields and all collection limits.
-   Unicode normalization and case-insensitive uniqueness.
-   Short-heading derivation and collisions.
-   Consecutive duplicate slide-title grouping and index generation.
-   Insert, edit, delete and reorder operations preserving IDs and
    reference integrity.
-   Paragraph and List serialization and rendering.
-   Approved template remains unchanged after style override runs.
-   PPTX opens successfully and expected slide/page counts are present.
-   PDF conversion is tested separately from PPTX generation.
-   Visual regression snapshots for the initial template's
    representative layouts.

A successful `build` should produce a diagnostic report containing
input/schema versions, template ID/version, style ID/version, warnings,
errors, output paths and renderer information.

## 14. Decisions still required

1.  Confirm the one-section Presentation/Section title, heading and
    index behavior.
2.  Confirm whether slide title duplicates are allowed only as adjacent
    groups (recommended) and whether a group produces one index entry
    (recommended).
3.  Confirm whether every content block must have a title. This proposal
    says yes, with Paragraph.title serving as its subheading.
4.  Confirm whether the references collection contains source records
    only, or whether users also need to author its physical pages. This
    proposal treats physical reference pages as generated pages.
5.  Confirm whether a draft presentation with a one-slide section may be
    exported as a preview, while strict final export remains blocked.
6.  Confirm PDF backend and target operating systems.
7.  Confirm whether presenter scripts must be written into PowerPoint
    speaker notes in MVP or merely stored in the model for later export.
8.  Confirm the preferred ID format (UUID or ULID); recommendation is
    opaque stable IDs.

## 15. Research and technical references

-   [Pydantic models and
    validation](https://pydantic.dev/docs/validation/latest/concepts/models/)
    --- typed models and input validation.
-   [Pydantic JSON Schema
    generation](https://pydantic.dev/docs/validation/latest/concepts/json_schema/)
    --- generating JSON Schema from model definitions.
-   [JSON Schema object
    reference](https://json-schema.org/understanding-json-schema/reference/object)
    --- required properties and controlling additional properties.
-   [python-pptx
    documentation](https://python-pptx.readthedocs.io/en/latest/) ---
    PowerPoint presentation, shapes and chart APIs; its feature coverage
    is not the entirety of the PowerPoint format.
-   [lxml XML Schema validation](https://lxml.de/validation.html) ---
    validating XML against XSD.
-   [Pillow documentation](https://pillow.readthedocs.io/en/stable/) ---
    image processing.
-   [pytest
    parametrization](https://docs.pytest.org/en/stable/how-to/parametrize.html)
    --- testing multiple validation cases systematically.

These references support the technical recommendations. They do not
replace testing against PPB's own requirements and target PowerPoint
environment.
