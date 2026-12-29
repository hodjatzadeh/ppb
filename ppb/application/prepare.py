import json
from pathlib import Path
from ppb.application.capabilities import CAPABILITIES, UNAVAILABLE, VISUAL_RULES
from ppb.domain.content import fits_visual_body
from ppb.domain.visuals import Visual
from ppb.serialization.readers import read

def prepare(source, out_dir, *, scripts=False, visuals=False):
    doc=read(source)
    out=Path(out_dir); out.mkdir(parents=True,exist_ok=True)
    canonical=out/(Path(source).stem+'.canonical.json')
    canonical.write_text(json.dumps(doc.to_dict(),ensure_ascii=False,indent=2),encoding='utf-8')
    requests=[]
    def ask(entity, field, limit=None):
        row = {'id':entity.id,'title':entity.title,'field':field,'maxCharacters':limit,'value':None}
        if field == 'visual': row['allowedTypes'] = ['chart', 'photo', 'process']
        if field == 'content': row['allowedTypes'] = ['paragraph', 'list']
        requests.append(row)
    for entity in [doc]+doc.sections:
        if not entity.heading: ask(entity,'heading',35)
    for sec in doc.sections:
        for sl in sec.slides:
            if not sl.heading: ask(sl,'heading',35)
            if not sl.content: ask(sl,'content')
            if visuals and sl.content and (sl.layout_key or 'single_column') == 'single_column' and fits_visual_body(sl.content) and not any(isinstance(b, Visual) for b in sl.content):
                ask(sl,'visual')
            if scripts and not sl.presenter_script: ask(sl,'presenterScript')
    form={'format':'ppb.data-request','version':1,'capabilities':{k: v for k,v in CAPABILITIES.items() if k != 'curated'} if visuals else {k:CAPABILITIES[k] for k in ('paragraph','list')},'visualRules':VISUAL_RULES if visuals else None,'unsupported':UNAVAILABLE,'requests':requests}
    request_json=out/(Path(source).stem+'.data_request.json')
    request_json.write_text(json.dumps(form,ensure_ascii=False,indent=2),encoding='utf-8')
    prompt=out/(Path(source).stem+'.ai_prompt.txt')
    prompt.write_text('Complete only requested values by ID, using the supplied context. Return the filled requests array as JSON. Keep IDs. Do not invent facts. Use only listed capabilities. A visual answer is a single object with type chart, photo or process and the listed fields; omit id. If no visual is useful or the facts/asset are missing, leave its value null. For photo only name a file the user has confirmed. Unsupported visual needs may be reported separately; do not write them into content. Missing evidence: leave value null. Script is separate from slide body. Never say absolute slide numbers; relative slide references are fine.\n'+json.dumps(form,ensure_ascii=False)+'\nPresentation and sections: '+json.dumps({'title':doc.title,'sections':[{'id':sec.id,'title':sec.title,'slides':[s.title for s in sec.slides]} for sec in doc.sections]},ensure_ascii=False)+'\nSlide context:\n'+json.dumps([{'id':s.id,'title':s.title,'content':[b.model_dump(exclude={'id'}) if isinstance(b, Visual) else getattr(b,'text',getattr(b,'items',None)) for b in s.content]} for sec in doc.sections for s in sec.slides if any(r['id']==s.id for r in requests)],ensure_ascii=False),encoding='utf-8')
    return canonical,prompt,request_json
