"""Inspect PowerPoint compositions; describe them without modifying the source."""
import re
from pathlib import Path
from lxml import etree
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE, PP_PLACEHOLDER
from pydantic import BaseModel, ConfigDict, Field

from ppb.advanced.runtime import atomic_output
from ppb.rendering.template import ALIASES, ROLE_SLOTS


class Unit(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    kind: str = Field(min_length=1, max_length=50)
    text: str = Field(default='', max_length=8000)
    items: list[str] = Field(default_factory=list, max_length=100)
    chartType: str = Field(default='', max_length=60)


TITLE = {PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE, PP_PLACEHOLDER.VERTICAL_TITLE}
SYSTEM = {PP_PLACEHOLDER.DATE, PP_PLACEHOLDER.FOOTER, PP_PLACEHOLDER.HEADER, PP_PLACEHOLDER.SLIDE_NUMBER}
WORD = re.compile(r'[^\W_]+(?:[\u200c’\'-][^\W_]+)*', re.UNICODE)


def _font(shape):
    if not shape.has_text_frame:
        return None
    sizes = [value for p in shape.text_frame.paragraphs
             for value in [p.font.size, *(r.font.size for r in p.runs)] if value]
    return round(max(sizes).pt, 1) if sizes else None


def _slots(shapes, parent='', inherited=None):
    for shape in shapes:
        path = f'{parent}/{shape.shape_id}' if parent else str(shape.shape_id)
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from _slots(shape.shapes, path)
            continue
        ph = shape.placeholder_format if shape.is_placeholder else None
        example = '' if inherited is None and ph else shape.text.strip() if shape.has_text_frame else ''
        lines = [x.strip() for x in example.splitlines() if x.strip()]
        slot = dict(id=path, name=shape.name, role='replaceable', kind='shape')
        if ph:
            slot['placeholder'] = ph.idx
        if shape.name.upper().startswith('PPB_FIXED') or ph and ph.type in SYSTEM:
            slot['role'] = 'fixed'
        if shape.has_chart:
            chart = shape.chart
            slot.update(kind='chart', chartType=chart.chart_type.name,
                        sampleSeries=len(chart.series), sampleCategories=len(chart.plots[0].categories))
        elif shape.has_table:
            slot.update(kind='table', sampleRows=len(shape.table.rows), sampleColumns=len(shape.table.columns))
        elif shape.shape_type == MSO_SHAPE_TYPE.PICTURE or ph and ph.type == PP_PLACEHOLDER.PICTURE:
            slot['kind'] = 'picture'
        elif shape._element.xpath('.//a:graphicData[contains(@uri,"/diagram")]'):
            slot.update(kind='diagram', role='review' if slot['role'] != 'fixed' else 'fixed')
        elif ph and ph.idx in (14, 15) and not lines:
            slot.update(kind='container', role='fallback')
        elif (ph and ph.type in TITLE) or lines or ph:
            chars = max(map(len, lines), default=0)
            words = max((len(WORD.findall(x)) for x in lines), default=0)
            bullets = any(p.level or p._p.xpath('./a:pPr/a:buChar | ./a:pPr/a:buAutoNum')
                          for p in shape.text_frame.paragraphs) if shape.has_text_frame else False
            kind = ('title' if ph and ph.type in TITLE else 'list' if bullets or len(lines) > 1 else
                    'phrase' if words <= 6 and lines else 'sentence' if chars <= 65 and lines else 'paragraph')
            slot.update(kind=kind, sampleChars=chars, sampleWords=words, sampleLines=len(lines),
                        fontPt=_font(shape))
            if lines:
                # Preserve the original composition. These are budgets, not a layout guarantee.
                slot.update(maxChars=max(chars, round(chars*1.15)), maxWords=max(words, round(words*1.15)),
                            recommendedMinChars=max(1, round(chars*.75)), recommendedMinWords=max(1, round(words*.75)),
                            maxItems=max(1, len(lines)), budget='observed-sample-guidance')
            else:
                defaults = {'title': (35, 6), 'list': (50, 8), 'paragraph': (150, 25)}
                chars, words = defaults.get(kind, (50, 8))
                slot.update(maxChars=chars, maxWords=words, maxItems=1, budget='unmeasured-default')
        else:
            slot['role'] = ('replaceable' if shape.name.upper().startswith('PPB_SLOT') else 'review') if slot['role'] != 'fixed' else 'fixed'
        yield {k:v for k,v in slot.items() if v is not None}


def inspect(path):
    """Enumerate every actual slide and every layout, including authored groups."""
    deck = Presentation(path)
    compositions = []
    layouts = {}
    for mi, master in enumerate(deck.slide_masters, 1):
        for li, layout in enumerate(master.slide_layouts, 1):
            key = f'm{mi}.l{li}'
            layouts[str(layout.part.partname)] = key
            compositions.append(_composition(key, 'layout', layout.name, list(_slots(layout.shapes))))
    for slide in deck.slides:
        slots = list(_slots(slide.shapes, inherited=True))
        inherited = list(_slots(slide.slide_layout.shapes))
        present = {s.get('placeholder') for s in slots}
        slots.extend(dict(s, id='layout/' + s['id'], inherited=True) for s in inherited
                     if 'placeholder' not in s or s['placeholder'] not in present)
        row = _composition(f's{slide.slide_id}', 'slide', slide.slide_layout.name, slots)
        row['layoutId'] = layouts[str(slide.slide_layout.part.partname)]
        compositions.append(row)
    return compositions


def _composition(key, origin, name, slots):
    role = ALIASES.get(name, name)
    return {'id':key, 'origin':origin, 'name':name, 'ppbRole':role if role in ROLE_SLOTS else '', 'slots':slots,
            'fallback':any(s['role']=='fallback' or s.get('placeholder') in (14, 15) for s in slots)}


def write_xml(source, output):
    """Report observed counts plus conservative authoring budgets; no sample text is exported."""
    if Path(source).resolve() == Path(output).resolve():
        raise ValueError('Inventory cannot overwrite its template')
    root = etree.Element('contentMix', schemaVersion='1', source=Path(source).name)
    root.set('limits', 'estimated-not-measured')
    rows = inspect(source)
    for row in rows:
        elem = etree.SubElement(root, 'composition', **{k:str(v).lower() if isinstance(v,bool) else str(v)
                                                         for k,v in row.items() if k!='slots'})
        for slot in row['slots']:
            etree.SubElement(elem, 'slot', **{k:str(v) for k,v in slot.items()})
    with atomic_output(output) as candidate:
        candidate.write_bytes(etree.tostring(root, pretty_print=True, xml_declaration=True, encoding='utf-8'))
    return {'output':str(output), 'compositions':len(rows)}


def _compatible(unit, slot):
    if unit.kind != slot['kind'] or (unit.chartType and unit.chartType.casefold() != slot.get('chartType','').casefold()):
        return False
    values = unit.items or ([unit.text] if unit.text else [])
    return ((not values or 'maxChars' in slot) and len(values) <= slot.get('maxItems', len(values))
            and all(len(t) <= slot['maxChars'] and len(WORD.findall(t)) <= slot['maxWords'] for t in values))


def match(compositions, raw_units):
    """Find a distinct slot per unit. Return noncommittal fallback or redesign advice."""
    units = [Unit.model_validate(item) for item in raw_units]
    if not 1 <= len(units) <= 64:
        raise ValueError('Supply 1–64 content units')
    choices = []
    for c in compositions:
        slots = [s for s in c['slots'] if s['role']=='replaceable']
        links = {}
        def place(index, seen):
            for s in slots:
                sid = s['id']
                if sid not in seen and _compatible(units[index], s):
                    seen.add(sid)
                    if sid not in links or place(links[sid], seen):
                        links[sid] = index
                        return True
            return False
        for index in range(len(units)):
            place(index, set())
        if len(links) == len(units):
            choices.append({'compositionId':c['id'], 'origin':c['origin'], 'ppbRole':c['ppbRole'],
                            'mapping':{str(i):s for s,i in links.items()},
                            'unusedSlots':len(slots)-len(links)})
    if choices:
        return {'status':'composition-match', 'choices':sorted(choices,key=lambda c:(c['origin']!='slide', c['unusedSlots'], c['compositionId']))}
    fallback = any(c['fallback'] for c in compositions)
    can_reflow = all(u.kind in ('title','phrase','sentence','paragraph','list') for u in units)
    return {'status':'container-review' if fallback and can_reflow else 'template-redesign',
            'missingMix':[u.kind for u in units], 'fallbackAvailable':fallback}


def fit_prompt(path, units):
    """Pass only compatible rows or compact slot budgets; never pass source slides."""
    import json
    compositions = inspect(path)
    decision = match(compositions, units)
    selected = {r['compositionId'] for r in decision.get('choices', [])[:5]}
    short = [{'id':c['id'], 'role':c['ppbRole'], 'slots':[
        {k:v for k,v in s.items() if k in ('id','kind','maxChars','maxWords','maxItems','chartType','recommendedMinChars','recommendedMinWords')}
        for s in c['slots'] if s['role']=='replaceable']} for c in compositions if c['id'] in selected]
    return ('Propose a fit using only these approved inventories. Preserve original slot proportions; do not '
            'invent numbers, add unsupported media or shrink fonts. If not a good fit, propose a new slide design '
            'describing missing unit types/counts, not a built deck. Use a fallback body only with user approval. '
            'Return JSON with disposition, compositionId, slotValues, and rationale. Proposed design is not a rendered template.\n'
            + json.dumps({'decision':decision, 'candidates':short, 'units':units}, ensure_ascii=False))
