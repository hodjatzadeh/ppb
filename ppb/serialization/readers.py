import json
from pathlib import Path
from xml.etree import ElementTree as ET
from ppb.domain.visuals import VISUAL, VISUAL_TYPES
from ppb.domain.model import Presentation, Section, Slide, Paragraph, ListBlock, Reference

def _blocks(raw):
    out=[]
    for b in raw or []:
        if b.get('type')=='paragraph': out.append(Paragraph(b['id'],b.get('title',''),b.get('text',''),b.get('description'),b.get('link')))
        elif b.get('type')=='list': out.append(ListBlock(b['id'],b.get('title',''),b.get('items',[]),b.get('ordered',False),b.get('description'),b.get('link')))
        elif b.get('type') in VISUAL_TYPES: out.append(VISUAL.validate_python(b))
        else: raise ValueError(f"Unsupported content type: {b.get('type')}")
    return out

def from_dict(d):
    p=d.get('presentation',d); sections=[]
    for sec in p.get('sections',[]):
        slides=[]
        for s in sec.get('slides',[]):
            slides.append(Slide(s['id'],s.get('title',''),s.get('heading'),_blocks(s.get('content')),s.get('referenceIds',[]),s.get('presenterScript'),s.get('layoutKey'),s.get('attributes',{})))
        sections.append(Section(sec['id'],sec.get('title',''),sec.get('heading'),slides,sec.get('attributes',{})))
    refs=[]
    for r in d.get('references',{}).get('items',[]): refs.append(Reference(r['id'],r.get('title',''),r.get('authors',[]),r.get('year'),r.get('url'),r.get('publisher')))
    return Presentation(p['id'],p.get('title',''),p.get('heading'),sections,refs,d.get('opening',{}),d.get('closing',{}),p.get('attributes',{}),d.get('documentStatus','draft'))

def from_json(path): return from_dict(json.loads(Path(path).read_text(encoding='utf-8')))

def _text(el, tag, default=''):
    x=el.find('{*}'+tag)
    return x.text.strip() if x is not None and x.text else default

def _basic(root):
    def label(el, key, required=False):
        value = (el.get(key) or '').strip()
        if required and not value: raise ValueError(f'{el.tag}: missing {key}')
        if len(value) > (20 if key == 'Title' else 35): raise ValueError(f'{el.tag}: {key} too long')
        return value or None
    def children(el, tag):
        if any(x.tag != tag for x in el): raise ValueError(f'{el.tag}: expected only {tag} elements')
        return list(el)
    sections=[]
    for i, sec in enumerate(children(root,'Section') if root.tag=='Presentation' else [root],1):
        slides=[]
        for j, sl in enumerate(children(sec,'Slide'),1):
            if len(sl): raise ValueError('Basic XML slide body must be plain text')
            sid=f'sld_{i:03}_{j:03}'; body=(sl.text or '').strip()
            slides.append(Slide(sid,label(sl,'Title',True),label(sl,'Heading'),[Paragraph(f'blk_{sid}','Content',body)] if body else []))
        sections.append(Section(f'sec_{i:03}',label(sec,'Title',True),label(sec,'Heading'),slides))
    return Presentation('pres_001',label(root,'Title',True),label(root,'Heading'),sections)

def _attrs(el):
    return {x.get('name'):x.text for x in el.findall('{*}Attributes/{*}Attribute')}

def _config(root, tag):
    el=root.find('{*}'+tag)
    if el is None: return {}
    d=dict(el.attrib)
    if 'enabled' in d: d['enabled']=d['enabled'].lower() in ('true','1')
    if _text(el,'Title'): d['title']=_text(el,'Title')
    return d

def from_xml(path):
    root=ET.parse(path).getroot()
    if root.tag in ('Presentation','Section'): return _basic(root)
    pres=root.find('{*}Presentation')
    if pres is None: raise ValueError('Missing Presentation')
    secs=[]; secroot=pres.find('{*}Sections')
    for se in secroot.findall('{*}Section') if secroot is not None else []:
        slides=[]; sr=se.find('{*}Slides')
        for sl in sr.findall('{*}Slide') if sr is not None else []:
            blocks=[]; cr=sl.find('{*}Content')
            if cr is not None:
                for b in list(cr):
                    typ=b.tag.rsplit('}',1)[-1].lower()
                    if typ=='paragraph': blocks.append(Paragraph(b.attrib.get('id','blk_'+str(len(blocks)+1)),_text(b,'Title'),_text(b,'Text'),_text(b,'Description') or None))
                    elif typ=='list': blocks.append(ListBlock(b.attrib.get('id','blk_'+str(len(blocks)+1)),_text(b,'Title'),[(i.text or '').strip() for i in b.findall('{*}Items/{*}Item')],b.attrib.get('ordered','false').lower()=='true',_text(b,'Description') or None))
                    else: raise ValueError(f'Unsupported XML content type: {typ}')
            refs=[x.text.strip() for x in sl.findall('{*}ReferenceIds/{*}ReferenceId') if x.text]
            slides.append(Slide(sl.attrib.get('id','sld_'+str(len(slides)+1)),_text(sl,'Title'),_text(sl,'Heading') or None,blocks,refs,_text(sl,'PresenterScript') or None))
        secs.append(Section(se.attrib.get('id','sec_'+str(len(secs)+1)),_text(se,'Title'),_text(se,'Heading') or None,slides))
    refs=[]; rr=root.find('{*}References')
    if rr is not None:
        for r in rr.findall('{*}Reference'):
            y=_text(r,'Year'); refs.append(Reference(r.attrib.get('id','ref_'+str(len(refs)+1)),_text(r,'Title'),[(a.text or '').strip() for a in r.findall('{*}Authors/{*}Author')],int(y) if y.isdigit() else None,_text(r,'URL') or None))
    return Presentation(pres.attrib.get('id','pres_001'),_text(pres,'Title'),_text(pres,'Heading') or None,secs,refs,_config(root,'Opening'),_config(root,'Closing'),_attrs(pres),root.attrib.get('documentStatus','draft'))

def read(path): return from_json(path) if str(path).lower().endswith('.json') else from_xml(path)
