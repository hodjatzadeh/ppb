from ppb.domain.model import norm
from ppb.domain.visuals import Curated, Visual
from ppb.domain.content import body_text, fits_visual_body

def validate(doc, strict=False):
    errors=[]; warnings=[]; ids=set(); headings={}; shorts={}
    def add_id(x,path):
        if not x: errors.append((path,'required_id'))
        elif x in ids: errors.append((path,'duplicate_id'))
        else: ids.add(x)
    add_id(doc.id,'presentation.id')
    if not doc.title.strip(): errors.append(('presentation.title','required'))
    if len(doc.sections)<1: errors.append(('presentation.sections','min_items'))
    if len(doc.sections)>63: errors.append(('presentation.sections','max_items'))
    section_titles=set()
    for i,sec in enumerate(doc.sections):
        path=f'sections[{i}]'; add_id(sec.id,path+'.id')
        k=norm(sec.title)
        if k in section_titles: errors.append((path+'.title','duplicate_section_title'))
        section_titles.add(k)
        if strict and len(sec.slides)<2: errors.append((path+'.slides','min_items_2'))
        elif len(sec.slides)<2: warnings.append((path+'.slides','draft_section_has_fewer_than_2'))
        if len(sec.slides)>255: errors.append((path+'.slides','max_items_255'))
        prev=None; seen=set()
        if not k: errors.append((path+".title","required"))
        for j,s in enumerate(sec.slides):
            sp=f'{path}.slides[{j}]'; add_id(s.id,sp+'.id')
            if not s.title.strip(): errors.append((sp+'.title','required'))
            if not s.heading or not s.heading.strip(): (errors if strict else warnings).append((sp+'.heading','required_heading'))
            else:
                hk=norm(s.heading)
                if hk in headings: errors.append((sp+'.heading','duplicate_heading'))
                headings[hk]=sp
                sh=s.short_heading
                if not sh: errors.append((sp+'.heading','cannot_derive_short_heading'))
                elif sh in shorts: errors.append((sp+'.heading','duplicate_short_heading'))
                shorts[sh]=sp
            visuals = [b for b in s.content if isinstance(b, Visual)]
            if visuals and ((s.layout_key or 'single_column') != 'single_column' or len(visuals) > 1):
                errors.append((sp+'.content','requires_one_visual_on_single_column'))
            if any(isinstance(v, Curated) for v in visuals) and body_text(s.content):
                errors.append((sp+'.content','curated_requires_no_other_body'))
            if visuals and not fits_visual_body(s.content):
                errors.append((sp+'.content','visual_body_limit_420_chars_7_lines'))
            for b in s.content:
                add_id(b.id,sp+'.content.'+b.id)
                if not getattr(b,'title','').strip(): errors.append((sp+'.content.'+b.id+'.title','required'))
                if b.type=='paragraph' and not b.text.strip(): errors.append((sp+'.content.'+b.id+'.text','required'))
                if b.type=='list' and not b.items: errors.append((sp+'.content.'+b.id+'.items','min_items'))
            title=norm(s.title)
            if title != prev and title in seen: errors.append((sp+".title","nonadjacent_title"))
            seen.add(title); prev=title
            if not s.content and strict: errors.append((sp+".content","required"))
            for r in s.reference_ids:
                if not any(x.id==r for x in doc.references): errors.append((sp+'.referenceIds','unknown_reference:'+r))
    for i,r in enumerate(doc.references): add_id(r.id,f'references[{i}].id')
    return errors,warnings
