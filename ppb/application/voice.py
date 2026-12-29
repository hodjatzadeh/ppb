import json
import re
from pathlib import Path


def make_manifest(doc, voice_dir, output=None):
    voice_dir=Path(voice_dir)
    tracks=[]
    for sec in doc.sections:
        for sl in sec.slides:
            if not re.fullmatch(r'[A-Za-z0-9_-]+',sl.id):
                raise ValueError(f'Invalid narration filename ID: {sl.id!r}')
            p=voice_dir/f'{sl.id}.mp3'
            tracks.append({'slideId':sl.id,'filename':p.name,'path':str(p),'autoplay':True,'startAfterMs':0,'exists':p.is_file() and p.stat().st_size>0,'script':sl.presenter_script})
    data={'voiceGen':{'version':'0.1','status':'files_detected' if tracks and all(x['exists'] for x in tracks) else 'waiting'},'presentationId':doc.id,'tracks':tracks}
    if output is not None:
        out=Path(output); out.parent.mkdir(parents=True,exist_ok=True); out.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    return data


def mp3_tracks(doc, directory, require_all=False):
    tracks=make_manifest(doc,directory)['tracks']
    missing=[t['slideId'] for t in tracks if not t['exists']]
    if missing and require_all: raise ValueError('Missing narration: '+', '.join(missing))
    return {t['slideId']:Path(t['path']) for t in tracks if t['exists']},missing
