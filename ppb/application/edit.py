import json
from pathlib import Path
from ppb.serialization.readers import read, _blocks
from ppb.application.validate import validate
from ppb.domain.visuals import VISUAL, Visual
from ppb.application.narration import check_script


def apply_answers(source, answer_file, output):
    doc=read(source)
    answers=json.loads(Path(answer_file).read_text(encoding='utf-8'))
    entities={obj.id:obj for obj in [doc,*doc.sections,*(s for sec in doc.sections for s in sec.slides)]}
    seen=set()
    for row in answers if isinstance(answers,list) else answers['requests']:
        key=row['id'],row['field']; value=row.get('value')
        if key in seen: raise ValueError(f'Duplicate answer: {key}')
        seen.add(key)
        obj=entities.get(key[0]); field=key[1]
        if obj is None or field not in ('heading','content','presenterScript','visual'): raise ValueError(f'Unknown target: {key}')
        if value is None: continue
        if field=='heading':
            if obj.heading: raise ValueError(f'Heading already set: {key}')
            if not isinstance(value,str) or not 1<=len(value.strip())<=35: raise ValueError(f'Invalid heading: {key}')
            obj.heading=value.strip()
        elif field=='content' and hasattr(obj,'content') and not obj.content and isinstance(value,list) and value:
            if any(not isinstance(block, dict) or block.get('type') not in ('paragraph','list') for block in value):
                raise ValueError(f'Use paragraph or list for content; add visuals in a separate pass: {key}')
            obj.content=_blocks([{**b,'id':f'blk_{obj.id}_{i}'} for i,b in enumerate(value,1)])
        elif field=='visual' and hasattr(obj,'content') and obj.content and isinstance(value,dict) and not any(isinstance(b, Visual) for b in obj.content):
            obj.content.append(VISUAL.validate_python({**value,'id':f'blk_{obj.id}_visual'}))
        elif field=='presenterScript' and hasattr(obj,'presenter_script') and not obj.presenter_script and isinstance(value,str) and value.strip():
            obj.presenter_script=check_script(value)
        else: raise ValueError(f'Invalid or already populated target: {key}')
    hard=[e for e in validate(doc)[0] if e[1]!='required_heading']
    if hard: raise ValueError(str(hard))
    dest=Path(output); dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_text(json.dumps(doc.to_dict(),ensure_ascii=False,indent=2),encoding='utf-8')
    return dest
