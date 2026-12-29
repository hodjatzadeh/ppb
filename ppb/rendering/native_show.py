"""Editable in-slide sequences; no clip or separate slide is generated."""
from itertools import count
from typing import Literal

from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Pt
from pydantic import BaseModel, ConfigDict, Field, model_validator


class Frame(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, str_strip_whitespace=True)
    lines: list[str] = Field(min_length=1, max_length=5)
    atMs: int | None = Field(default=None, ge=0, le=120_000)

    @model_validator(mode='after')
    def bound_lines(self):
        if any(not x.strip() or len(x) > 60 or x.splitlines() != [x] for x in self.lines):
            raise ValueError('Each frame needs 1–5 single lines of 1–60 characters')
        return self


class Show(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, str_strip_whitespace=True)
    schemaVersion: Literal[2]
    mode: Literal['next', 'narration']
    plugin: Literal['terminal', 'blackboard', 'tv']
    title: str = Field(min_length=1, max_length=42)
    frames: list[Frame] = Field(min_length=1, max_length=12)
    restoreMs: int | None = Field(default=None, ge=1, le=120_000)

    @model_validator(mode='after')
    def chronology(self):
        if len(self.title.splitlines()) != 1:
            raise ValueError('Title must be one line')
        times = [f.atMs for f in self.frames]
        if self.mode == 'next':
            if self.restoreMs is not None or any(t is not None for t in times):
                raise ValueError('Next mode does not take timestamps')
        elif (self.restoreMs is None or None in times or times[0] < 50 or
              any(b-a < 50 for a, b in zip(times, times[1:] + [self.restoreMs]))):
            raise ValueError('Narration cues must start at >=50 ms and be >=50 ms apart, including restore')
        return self


def _node(parent, tag, **attrs):
    el = OxmlElement('p:' + tag)
    for key, value in attrs.items():
        el.set(key, str(value))
    parent.append(el)
    return el


def _animation(slide, ids_and_times, mode):
    """Add an independent main sequence beside existing autoplay audio nodes."""
    timing = slide._element.get_or_add_timing()
    roots = timing.get_or_add_tnLst()
    ids = count(max([int(x.get('id')) for x in timing.xpath('.//p:cTn')] or [0]) + 1)
    root = [n for p in roots.findall(qn('p:par')) for n in p.findall(qn('p:cTn')) if n.get('nodeType')=='tmRoot']
    if root:
        root = root[0]
    else:
        root = _node(_node(roots, 'par'), 'cTn', id=next(ids), dur='indefinite', restart='never', nodeType='tmRoot')
    children = root.find(qn('p:childTnLst'))
    if children is None:
        children = _node(root, 'childTnLst')
    if any(n.get('nodeType')=='mainSeq' for seq in children.findall(qn('p:seq')) for n in seq.findall(qn('p:cTn'))):
        raise ValueError('Slide already has a main animation sequence; not overwritten')
    sequence = _node(children, 'seq', concurrent=1, nextAc='seek')
    children.remove(sequence)
    children.insert(0, sequence)
    main = _node(_node(sequence, 'cTn', id=next(ids), dur='indefinite', nodeType='mainSeq'), 'childTnLst')

    def wrapper(delay):
        outer = _node(_node(main, 'par'), 'cTn', id=next(ids), fill='hold')
        _node(_node(outer, 'stCondLst'), 'cond', delay=delay)
        inner = _node(_node(_node(outer, 'childTnLst'), 'par'), 'cTn', id=next(ids), fill='hold')
        _node(_node(inner, 'stCondLst'), 'cond', delay=0)
        return _node(inner, 'childTnLst')

    def effect(container, target, visible, delay, node_type):
        row = _node(_node(container, 'par'), 'cTn', id=next(ids), fill='hold', presetID=1,
                    presetSubtype=0, presetClass='entr' if visible else 'exit', nodeType=node_type)
        _node(_node(row, 'stCondLst'), 'cond', delay=delay)
        setting = _node(_node(row, 'childTnLst'), 'set')
        behavior = _node(setting, 'cBhvr')
        _node(_node(_node(behavior, 'cTn', id=next(ids), dur=1, fill='hold'), 'stCondLst'), 'cond', delay=0)
        _node(_node(behavior, 'tgtEl'), 'spTgt', spid=target)
        _node(_node(behavior, 'attrNameLst'), 'attrName').text = 'style.visibility'
        _node(_node(setting, 'to'), 'strVal', val='visible' if visible else 'hidden')

    automatic = wrapper(0) if mode == 'narration' else None
    prior = None
    for new, at in ids_and_times:
        group = automatic if automatic is not None else wrapper('indefinite')
        delay = at if automatic is not None else 0
        first = 'withEffect' if automatic is not None else 'clickEffect'
        if prior is not None:
            effect(group, prior, False, delay, first)
        if new is not None:
            effect(group, new, True, delay, 'withEffect' if prior is not None else first)
        prior = new
    for name, event in (('prevCondLst', 'onPrev'), ('nextCondLst', 'onNext')):
        condition = _node(_node(sequence, name), 'cond', evt=event, delay=0)
        _node(_node(condition, 'tgtEl'), 'sldTgt')


def _panel(slide, slot, spec, frame, index, style):
    """One opaque editable shape conceals the exact layout body while visible."""
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, slot.left, slot.top, slot.width, slot.height)
    shape.name = f'PPB {spec.plugin} frame {index}'
    shape._element.xpath('./p:nvSpPr/p:cNvPr')[0].set('descr','PPB native body panel v2')
    bg, fg = style.get('dark_color', '20242A'), style.get('light_color', 'FFFFFF')
    shape.fill.solid()
    shape.fill.fore_color.rgb = RGBColor.from_string(bg)
    shape.line.fill.background()
    tf = shape.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.TOP
    tf.margin_left = tf.margin_right = Pt(24)
    tf.margin_top = tf.margin_bottom = Pt(15)
    title = tf.paragraphs[0]
    title.text = spec.title
    title.alignment = PP_ALIGN.LEFT
    title.space_after = Pt(14)
    title.font.bold = True
    title.font.size = Pt(22)
    title.font.color.rgb = RGBColor.from_string(fg)
    title.font.name = style.get('fonts', {}).get('heading', 'Aptos')
    for line in frame.lines:
        p = tf.add_paragraph()
        p.alignment = PP_ALIGN.LEFT
        p.text = ('> ' if spec.plugin == 'terminal' else '• ' if spec.plugin == 'blackboard' else '') + line
        p.space_after = Pt(5)
        p.font.size = Pt(18)
        p.font.color.rgb = RGBColor.from_string(fg)
        p.font.name = style.get('fonts', {}).get('body', 'Consolas' if spec.plugin == 'terminal' else 'Aptos')
    return shape.shape_id


def add_native_show(slide, raw, track, style):
    """Called after audio is embedded; narration mode uses the same slide clock."""
    spec = Show.model_validate(raw)
    slot = slide.slide_layout.placeholders.get(14)
    if slot is None or not all(x is not None for x in (slot.left, slot.top, slot.width, slot.height)) or slot.width < Pt(700) or slot.height < Pt(210):
        raise ValueError('Native shows require a body slot at least 700 × 210 pt')
    if spec.mode == 'narration':
        from ppb.application.narration import duration_ms
        if track is None or spec.restoreMs >= duration_ms(track):
            raise ValueError('Narration mode needs an embedded MP3 extending past restoreMs')
    ids = [(_panel(slide, slot, spec, frame, index, style), frame.atMs)
           for index, frame in enumerate(spec.frames, 1)]
    _animation(slide, [*ids, (None, spec.restoreMs)], spec.mode)


def remove_panels_for_static_export(deck):
    """A PDF has no animation state; export the original slide, not a storyboard."""
    changed = False
    for slide in deck.slides:
        panels = [s for s in slide.shapes if s._element.xpath(
                  './p:nvSpPr/p:cNvPr[@descr="PPB native body panel v2"]')]
        if panels:
            # PowerPoint media placeholders can be rendered as large poster art
            # by converters even when hidden. Keep audio only in the PPTX.
            audio = [s for s in slide.shapes if s._element.xpath('.//a:audioFile')]
            for shape in [*panels,*audio]:
                shape._element.getparent().remove(shape._element)
            # This copy is static; dropping slide timing avoids dangling animation targets.
            timing = slide._element.find(qn('p:timing'))
            if timing is not None:
                slide._element.remove(timing)
            changed = True
    return changed
