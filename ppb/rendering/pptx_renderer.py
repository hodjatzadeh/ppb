import os
from copy import deepcopy
from pathlib import Path
from tempfile import NamedTemporaryFile
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.oxml.ns import qn
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches, Pt
from ppb.domain.visuals import Curated
from ppb.domain.content import body_text as _content
from ppb.domain.visuals import Visual
from ppb.rendering.visuals import draw_visual
from ppb.rendering.audio import embed_mp3
from ppb.rendering.template import resolve

SIZE = {'cover':48,'presentation_title':66,'section_title':72,'slide_title':24,'presentation_heading':28,'section_heading':24,'slide_heading':24,'body':24,'index':16,'reference':18,'footer':9,'final':48}
TITLE = {'cover','presentation_title','section_title','slide_title','final'}
HEAD = {'presentation_heading','section_heading','slide_heading'}


def _put(slide, idx, text, role, style, *, dark=False, links=None):
    ph = next((x for x in slide.placeholders if x.placeholder_format.idx == idx), None)
    if ph is None:
        source=next((x for x in slide.slide_layout.placeholders if x.placeholder_format.idx == idx),None)
        if not text or source is None: return
        ph=slide.shapes.add_textbox(source.left,source.top,source.width,source.height)
    if '\x0b' in text: text=text.replace('\x0b','\n')
    ph.text=text
    ph.text_frame.word_wrap=True
    for i,p in enumerate(ph.text_frame.paragraphs):
        if any('\u0600' <= c <= '\u06ff' for c in p.text): p._p.get_or_add_pPr().set('rtl','1')
        for run in p.runs:
            run.font.size=Pt(style.get('sizes',{}).get(role,SIZE[role]))
            group='title' if role in TITLE else 'heading' if role in HEAD else 'body'
            font=style.get('fonts',{}).get(group)
            if font:
                run.font.name=font
                rp=run._r.get_or_add_rPr()
                cs=rp.find(qn('a:cs'))
                if cs is None: cs=OxmlElement('a:cs'); rp.append(cs)
                cs.set('typeface',font)
            if dark or role in TITLE or role == 'footer':
                run.font.color.rgb=RGBColor.from_string(style.get('light_color','FFFFFF') if dark else style.get('dark_color','20242A'))
            if links and not dark and i<len(links):
                hlink=OxmlElement('a:hlinkClick')
                hlink.set(qn('r:id'),slide.part.relate_to(links[i].part,'http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide'))
                hlink.set('action','ppaction://hlinksldjump'); run._r.get_or_add_rPr().append(hlink)
    if links and dark:
        # Some viewers override dark-index hyperlinks with the theme's dark link
        # color. Link invisible row regions instead; retain the text's contrast.
        from pptx.enum.shapes import MSO_SHAPE
        margin_left = ph.text_frame.margin_left or 0
        margin_top = ph.text_frame.margin_top or 0
        step = Pt(style.get('sizes', {}).get(role, SIZE[role]) * 1.22)
        for i, target in enumerate(links):
            hit = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, ph.left + margin_left,
                                         ph.top + margin_top + step*i, ph.width - margin_left, step)
            hit.fill.solid()
            hit.fill.fore_color.rgb = RGBColor(255, 255, 255)
            color = hit._element.xpath('./p:spPr/a:solidFill/a:srgbClr')[0]
            alpha = OxmlElement('a:alpha'); alpha.set('val', '0'); color.append(alpha)
            hit.line.fill.background()
            hit.click_action.target_slide = target


def _issue(diagnostics, slide_id, number, stage, exc):
    issue = {'severity': 'error', 'stage': stage, 'slideId': slide_id,
             'slideNumber': number, 'message': f'{type(exc).__name__}: {exc}'}
    diagnostics.append(issue)
    return issue


def _flag(slide, height, issues):
    """Visible badge plus full diagnostics in speaker notes (not spoken audio)."""
    mark = slide.shapes.add_textbox(Inches(0.44), height - Inches(0.36), Inches(3.2), Inches(0.32))
    text = mark.text_frame.paragraphs[0].add_run()
    label = 'ERROR' if any(x['severity'] == 'error' for x in issues) else 'WARNING'
    text.text = f'PPB REVIEW • {label} ({len(issues)})'
    text.font.size = Pt(11)
    text.font.bold = True
    text.font.color.rgb = RGBColor.from_string('A41926')
    notes = slide.notes_slide.notes_text_frame
    notes.text = notes.text + '\n\nPPB diagnostics (not narration):\n' + '\n'.join(
        f"{issue['severity']}: {issue['message']}" for issue in issues)


def build(doc, template, output, *, style=None, tracks=None, assets=None,
          curated_dir=None, best_effort=False, diagnostics=None, native_shows=True):
    style=style or {}; tracks=tracks or {}
    diagnostics = [] if diagnostics is None else diagnostics
    library = [None]
    for color in ('light_color','dark_color'):
        if color in style: RGBColor.from_string(style[color])
    for key,size in style.get('sizes',{}).items():
        if key not in SIZE or not isinstance(size,(int,float)) or not 6<=size<=120: raise ValueError(f'Invalid size: {key}')
    target=Path(output)
    if target.resolve()==Path(template).resolve(): raise ValueError('Output must not overwrite the template')
    prs=Presentation(str(template)); layouts=resolve(prs)
    ids=prs.slides._sldIdLst
    for node in list(ids): prs.part.drop_rel(node.rId); ids.remove(node)
    add=lambda role: prs.slides.add_slide(layouts[role])
    put=lambda *args,**kw: _put(*args,style,**kw)
    if doc.opening.get('enabled',True): put(add('Cover'),0,doc.title,'cover',dark=True)
    idx=None
    if len(doc.sections)>1:
        idx=add('Presentation'); put(idx,0,doc.title,'presentation_title'); put(idx,11,doc.heading or '','presentation_heading',dark=True)
    section_slides=[]
    for section_index, sec in enumerate(doc.sections):
        divider=add('Section'); section_slides.append(divider)
        put(divider,0,sec.title,'section_title',dark=True); put(divider,1,sec.heading or '','section_heading',dark=True)
        rendered={}
        for slide_index, sl in enumerate(sec.slides):
            kind = sl.layout_key or 'single_column'
            role = {'single_column':'Slide','two_column':'Slide2C','comparison':'SlideCompare'}.get(kind, 'Slide')
            s = add(role)
            rendered[sl.id] = s
            position = f'sections[{section_index}].slides[{slide_index}]'
            report = [issue for issue in diagnostics if issue.get('position') == position]
            for issue in report:
                issue.update(slideId=sl.id, slideNumber=len(prs.slides))
            before = set(s.shapes._spTree)
            rels = set(s.part.rels)
            try:
                kind=sl.layout_key or 'single_column'
                if kind not in ('single_column','two_column','comparison'): raise ValueError(f'{sl.id}: unknown layout {kind}')
                put(s,0,sl.title,'slide_title',dark=True); put(s,13,sl.heading or '','slide_heading')
                put(s,10,' | '.join(r.title for rid in sl.reference_ids for r in doc.references if r.id==rid),'footer')
                if kind!='single_column':
                    mid=(len(sl.content)+1)//2
                    put(s,14,_content(sl.content[:mid]),'body')
                    if kind=='comparison' or any(p.placeholder_format.idx==15 for p in s.placeholders):
                        put(s,15,_content(sl.content[mid:]),'body')
                    else: # Supplied Slide2C has one full-width body slot.
                        left=s.placeholders[14]; width=left.width; gap=Pt(18); left.width=(width-gap)//2
                        right=s.shapes.add_textbox(left.left+left.width+gap,left.top,left.width,left.height)
                        right.text=_content(sl.content[mid:]); right.text_frame.word_wrap=True
                        for p in right.text_frame.paragraphs:
                            for r in p.runs:
                                r.font.size=Pt(style.get('sizes',{}).get('body',SIZE['body']))
                                if style.get('fonts',{}).get('body'): r.font.name=style['fonts']['body']
                else:
                    text = _content(sl.content)
                    put(s,14,text,'body')
                    visual = next((block for block in sl.content if isinstance(block, Visual)), None)
                    if visual is not None:
                        if isinstance(visual, Curated):
                            if text or not curated_dir:
                                raise ValueError('Curated visuals require an empty body and a curated asset directory')
                            if library[0] is None:
                                from ppb.rendering.curated import CuratedLibrary
                                library[0] = CuratedLibrary(curated_dir)
                            library[0].draw(s, s.placeholders[14], visual, style)
                        else:
                            draw_visual(s, visual, s.placeholders[14], assets, bool(text))
                if sl.presenter_script: s.notes_slide.notes_text_frame.text=sl.presenter_script

            except Exception as exc:
                if not best_effort:
                    raise
                # Roll back just this slide and retain its index / output position.
                tree = s.shapes._spTree
                for node in list(tree):
                    if node not in before:
                        tree.remove(node)
                for rid in set(s.part.rels) - rels:
                    s.part.drop_rel(rid)
                put(s, 0, sl.title or 'Slide needs review', 'slide_title', dark=True)
                put(s, 14, _content(sl.content), 'body')
                if sl.presenter_script:
                    s.notes_slide.notes_text_frame.text = sl.presenter_script
                report.append(_issue(diagnostics, sl.id, len(prs.slides), 'render', exc))
            if sl.id in tracks:
                audio_shapes = set(s.shapes._spTree)
                audio_rels = set(s.part.rels)
                old_timing = s._element.find(qn('p:timing'))
                timing_copy = deepcopy(old_timing) if old_timing is not None else None
                try:
                    embed_mp3(s, tracks[sl.id])
                except Exception as exc:
                    if not best_effort:
                        raise
                    for shape in list(s.shapes._spTree):
                        if shape not in audio_shapes:
                            s.shapes._spTree.remove(shape)
                    for rid in set(s.part.rels) - audio_rels:
                        s.part.drop_rel(rid)
                    timing = s._element.find(qn('p:timing'))
                    if timing is not None:
                        position_in_xml = s._element.index(timing)
                        s._element.remove(timing)
                        if timing_copy is not None:
                            s._element.insert(position_in_xml, timing_copy)
                    report.append(_issue(diagnostics, sl.id, len(prs.slides), 'audio', exc))
            raw_show = sl.attributes.get('nativeShow') if native_shows else None
            if raw_show is not None:
                from ppb.rendering.native_show import add_native_show
                before_show = set(s.shapes._spTree)
                old = s._element.find(qn('p:timing'))
                saved = deepcopy(old) if old is not None else None
                try:
                    if kind != 'single_column' or any(x['stage'] == 'render' for x in report):
                        raise ValueError('Native show requires a successfully rendered single-column slide')
                    add_native_show(s, raw_show, tracks.get(sl.id) if s._element.xpath('.//p:audio') else None, style)
                except Exception as exc:
                    if not best_effort:
                        raise
                    for element in list(s.shapes._spTree):
                        if element not in before_show:
                            s.shapes._spTree.remove(element)
                    current = s._element.find(qn('p:timing'))
                    if current is not None:
                        s._element.remove(current)
                    if saved is not None:
                        s._element.append(saved)
                    report.append(_issue(diagnostics, sl.id, len(prs.slides), 'native-show', exc))
            if best_effort and report:
                _flag(s, prs.slide_height, report)
            put(s, 4, str(len(prs.slides)), 'footer')
        groups=sec.index(); put(divider,10,'\n'.join(g['title'] for g in groups),'index',links=[rendered[g['slideIds'][0]] for g in groups])
    if idx is not None: put(idx,10,'\n'.join(x.title for x in doc.sections),'index',dark=True,links=section_slides)
    if doc.references: put(add('References'),14,'\n'.join(f"{r.id}: {', '.join(r.authors)}. {r.title} ({r.year or 'n.d.'}) {r.url or ''}" for r in doc.references),'reference')
    if doc.closing.get('enabled',True): put(add('Final'),0,doc.closing.get('title','Thank You'),'final',dark=True)
    target.parent.mkdir(parents=True,exist_ok=True)
    with NamedTemporaryFile(dir=target.parent,suffix='.pptx',delete=False) as tmp: temp=Path(tmp.name)
    try:
        prs.save(temp); Presentation(temp); os.replace(temp,target)
    finally: temp.unlink(missing_ok=True)
    return output
