"""Adapter for explicitly reviewed, editable shapes from the user-supplied library.

The catalog establishes availability; the actual deck and notes establish slots.
A reviewed variant is deliberately narrower than a catalog entry.
"""
from copy import deepcopy
from pathlib import Path
import re

from lxml import etree
from openpyxl import load_workbook
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Pt
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.oxml.ns import qn
from pptx.oxml.xmlchemy import OxmlElement

CATALOG = 'Shape_Collection_CURATED50_CATALOG.xlsx'
DECK = 'Shape_Collection_CURATED_50.pptx'
REVIEWED = {
    ('PROCESS', 4): 'PROCESS_04ITEM_S029_V1',
    ('TIMELINE', 4): 'TIMELINE_04ITEM_S167_V1',
    ('GENERAL', 3): 'GENERAL_03ITEM_S126_V1',
}


def inspect_catalog(directory):
    """List actual catalog entries, marking readiness separately."""
    book = load_workbook(Path(directory) / CATALOG, read_only=True, data_only=True)
    try:
        rows = book['CATALOG50'].values
        headers = next(rows)
        result = [dict(zip(headers, row)) for row in rows]
    finally:
        book.close()
    for row in result:
        row['reviewed'] = row['slide_name'] in REVIEWED.values()
    return result


def walk(shapes):
    for shape in shapes:
        yield shape
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from walk(shape.shapes)


def _slot_text(shape, values, style, major, minor):
    """Replace sample runs without flattening paragraph styles or blank separators."""
    paragraphs = [p for p in shape.text_frame.paragraphs if p.text.strip()]
    if len(paragraphs) != len(values):
        raise ValueError(f'Unexpected paragraph count: {shape.name}')
    for paragraph, (value, role) in zip(paragraphs, values):
        if not paragraph.runs:
            raise ValueError(f'Expected formatted runs: {shape.name}')
        paragraph.runs[0].text = value
        for run in paragraph.runs[1:]:
            run.text = ''
        run = paragraph.runs[0]
        # Explicit readable text over the destination theme’s light swatches.
        run.font.color.rgb = RGBColor.from_string(style.get('dark_color', '20242A'))
        run.font.size = Pt(11 if role == 'body' else 14)
        font = style.get('fonts', {}).get(role) or (minor if role == 'body' else major)
        if font:
            run.font.name = font
            props = run._r.get_or_add_rPr()
            for tag in ('a:ea', 'a:cs', 'a:sym'):
                element = props.find(qn(tag))
                if element is not None:
                    element.set('typeface', font)
            if re.search('[\u0600-\u06ff]', value):
                paragraph._p.get_or_add_pPr().set('rtl', '1')
                cs = props.find(qn('a:cs'))
                if cs is None:
                    cs = OxmlElement('a:cs'); props.append(cs)
                cs.set('typeface', font)


def _theme(slide):
    master = slide.slide_layout.slide_master
    rel = next(r for r in master.part.rels.values() if r.reltype.endswith('/theme'))
    theme = etree.fromstring(rel.target_part.blob)
    def font(name):
        nodes = theme.findall(f'.//{qn(name)}/{qn("a:latin")}')
        return nodes[0].get('typeface') if nodes else None
    return font('a:majorFont'), font('a:minorFont')


class CuratedLibrary:
    """Load supplied source assets once per build; never modify either source file."""

    def __init__(self, directory):
        directory = Path(directory)
        self.catalog = {row['slide_name']: row for row in inspect_catalog(directory)}
        self.slides = {slide.name: slide for slide in Presentation(directory / DECK).slides}

    def draw(self, slide, box, visual, style):
        name = REVIEWED.get((visual.category, len(visual.items)))
        if name not in self.catalog or name not in self.slides:
            raise ValueError(f'No reviewed curated variant for {visual.category} / {len(visual.items)}')
        source = self.slides[name]
        notes = source.notes_slide.notes_text_frame.text
        if f'SLIDE_NAME: {name}\n' not in notes:
            raise ValueError(f'Slot notes do not match {name}')
        # The three reviewed slides use no external media/relationship IDs.
        # Fail safely if a replacement upload changes that assumption.
        originals = list(source.shapes)
        for shape in originals:
            if shape._element.xpath('.//@r:id | .//@r:embed | .//@r:link | .//p:ph'):
                raise ValueError(f'{name}: unsupported relationship or placeholder')
        group = slide.shapes.add_group_shape()
        group.name = name
        elements = [deepcopy(x._element) for x in originals]
        ids = [node for el in elements for node in el.xpath('.//p:cNvPr')]
        old_ids = [node.get('id') for node in ids]
        if len(set(old_ids)) != len(old_ids):
            raise ValueError(f'{name}: duplicate source shape IDs')
        first = slide.shapes._next_shape_id
        remap = dict(zip(old_ids, map(str, range(first, first + len(ids)))))
        for node in ids:
            node.set('id', remap[node.get('id')])
        for el in elements:
            for node in el.xpath('.//a:stCxn | .//a:endCxn'):
                if node.get('id') not in remap:
                    raise ValueError(f'{name}: unresolved connector')
                node.set('id', remap[node.get('id')])
            group._element.insert_element_before(el, 'p:extLst')
        # Fit the group uniformly into the approved body slot, not individual shapes.
        group._element.recalculate_extents()
        scale = min((box.width * 0.98) / group.width, (box.height * 0.94) / group.height)
        group.width = round(group.width * scale)
        group.height = round(group.height * scale)
        group.left = box.left + (box.width - group.width) // 2
        group.top = box.top + (box.height - group.height) // 2
        # Color scheme references resolve through the destination master; retain
        # its theme's neutral/contrast colors instead of recoloring every shape.
        fonts = _theme(slide)
        shapes = {}
        for shape in walk(group.shapes):
            if re.fullmatch(r'ITEM\d+_(TITLEBODY|NUMBER|YEAR)', shape.name):
                if shape.name in shapes:
                    raise ValueError(f'Duplicate slot {shape.name}')
                shapes[shape.name] = shape
        for index, item in enumerate(visual.items, 1):
            prefix = f'ITEM{index:02d}'
            roles = {'TITLEBODY': [(item.title, 'heading'), (item.body, 'body')]}
            if visual.category == 'PROCESS':
                roles['NUMBER'] = [(str(index).zfill(len(shapes[prefix + '_NUMBER'].text)), 'title')]
            if visual.category == 'TIMELINE':
                roles['YEAR'] = [(item.year, 'title')]
            for role, values in roles.items():
                key = f'{prefix}_{role}'
                if f'{role}="{key}"' not in notes or key not in shapes:
                    raise ValueError(f'Missing verified slot {key}')
                _slot_text(shapes[key], values, style, *fonts)
        return name
