import argparse
import json
import sqlite3
import sys
from subprocess import SubprocessError
from ppb.cli import advanced, project
from ppb.application.build import diagnostic, export, read_for_export
from pathlib import Path
from ppb.application.validate import validate
from ppb.application.prepare import prepare
from ppb.application.edit import apply_answers
from ppb.application.voice import make_manifest, mp3_tracks
from ppb.rendering.pdf import export_pdf
from pypdf.errors import PdfReadError
from pptx.exc import PackageNotFoundError


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "module":
        from ppb.modular.surface import main as module_main
        return module_main(argv[1:])
    ap=argparse.ArgumentParser(prog='ppb'); sub=ap.add_subparsers(dest='cmd',required=True)
    p=sub.add_parser('prepare'); p.add_argument('source'); p.add_argument('-o','--out',default='output/input'); p.add_argument('--scripts',action='store_true'); p.add_argument('--visuals',action='store_true')
    p=sub.add_parser('apply'); p.add_argument('source'); p.add_argument('answers'); p.add_argument('-o','--out',required=True)
    p=sub.add_parser('validate'); p.add_argument('source'); p.add_argument('--strict',action='store_true')
    p=sub.add_parser('build'); p.add_argument('source'); p.add_argument('-t','--template',default='templates/Template.pptx'); p.add_argument('-o','--out',default='output/presentation.pptx'); p.add_argument('--preview',action='store_true'); p.add_argument('--voice-dir'); p.add_argument('--require-voices',action='store_true'); p.add_argument('--style'); p.add_argument('--assets'); p.add_argument('--pdf',metavar='OUTPUT.pdf')
    p=sub.add_parser('pdf'); p.add_argument('source'); p.add_argument('-o','--out',required=True)
    p=sub.add_parser('voice-plan'); p.add_argument('source'); p.add_argument('--voice-dir',default='voices'); p.add_argument('-o','--out',default='output/voice_manifest.json')
    b = sub.choices['build']; b.add_argument('--best-effort', action='store_true'); b.add_argument('--curated-dir')
    project.register(sub.add_parser('project', help='Create and edit local PPB projects'))
    p = sub.add_parser('catalog', help='Inspect curated support and available variants'); p.add_argument('directory')
    p = sub.add_parser('capabilities', help='List supported author input and limits')
    sub.add_parser('module', help='Module-specific info, operations and desktop UI')
    advanced.register(sub)
    a=ap.parse_args(argv)
    try:
        if a.cmd in advanced.COMMANDS:
            return advanced.execute(a)
        if a.cmd == 'project':
            result = project.execute(a); print(json.dumps(result, ensure_ascii=False, indent=2)); return 2 if isinstance(result,dict) and (result.get('status') == 'completed_with_errors' or result.get('pdfError')) else 0
        if a.cmd == 'catalog':
            from ppb.rendering.curated import inspect_catalog
            print(json.dumps(inspect_catalog(a.directory), ensure_ascii=False, indent=2)); return 0
        if a.cmd == 'capabilities':
            from ppb.application.capabilities import CAPABILITIES, VISUAL_RULES
            print(json.dumps({'content':CAPABILITIES, 'visualRules':VISUAL_RULES}, ensure_ascii=False, indent=2)); return 0
        if a.cmd=='prepare':
            c,prompt,form=prepare(a.source,a.out,scripts=a.scripts,visuals=a.visuals); print(json.dumps({'canonical':str(c),'prompt':str(prompt),'dataRequest':str(form)},ensure_ascii=False)); return 0
        if a.cmd=='apply': print(apply_answers(a.source,a.answers,a.out)); return 0
        if a.cmd=='pdf': print(export_pdf(a.source,a.out)); return 0
        doc, parse_issues = read_for_export(a.source, getattr(a, 'best_effort', False))
        if a.cmd=='voice-plan': print(json.dumps(make_manifest(doc,a.voice_dir,a.out),ensure_ascii=False,indent=2)); return 0
        errs,warns=validate(doc,strict=getattr(a,'strict',a.cmd=='build' and not getattr(a,'preview',False)))
        if (errs and not getattr(a,'best_effort',False)) or a.cmd=='validate':
            print(json.dumps({'errors':errs,'warnings':warns},ensure_ascii=False,indent=2)); return int(bool(errs))
        if a.require_voices and not a.voice_dir: raise ValueError('--require-voices needs --voice-dir')
        tracks,missing=mp3_tracks(doc,a.voice_dir,a.require_voices and not a.best_effort) if a.voice_dir else ({},[])
        style=json.loads(Path(a.style).read_text(encoding='utf-8')) if a.style else None
        if missing:
            parse_issues.extend(diagnostic('error' if a.require_voices else 'warning', 'audio', 'Missing MP3', f'sections[{si}].slides[{i}]')
                                for si, section in enumerate(doc.sections) for i, slide in enumerate(section.slides) if slide.id in missing)
        report = export(doc,a.template,a.out,style=style,tracks=tracks,assets=a.assets,curated_dir=a.curated_dir,
                        best_effort=a.best_effort, strict=not a.preview, issues=parse_issues)
        if a.pdf: report['pdf'] = str(export_pdf(a.out,a.pdf))
        report['missingVoiceSlideIds'] = missing
        print(json.dumps(report,ensure_ascii=False,indent=2)); return 2 if report['status']=='completed_with_errors' else 0
    except (ValueError,OSError,KeyError,TypeError,SyntaxError,RuntimeError,sqlite3.Error,SubprocessError,PdfReadError,PackageNotFoundError) as exc:
        ap.exit(1,f'PPB: {exc}\n')

if __name__=='__main__': raise SystemExit(main())
