"""Project/narration command adapters. Logic lives in the application services."""
import argparse
import json
from pathlib import Path

from ppb.application import narration as voice
from ppb.application.project_build import build_project
from ppb.storage.project import FIELDS, Project


def json_file(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def register(parser):
    parser.add_argument('root', help='PPB project folder')
    commands = parser.add_subparsers(dest='project_cmd', required=True)
    p = commands.add_parser('create', help='Create SQLite project and asset folders'); p.add_argument('--title', default='Untitled presentation'); p.add_argument('--source')
    p = commands.add_parser('fields', help='List editable entity fields'); p.add_argument('entity', choices=FIELDS, nargs='?')
    p = commands.add_parser('export-input', help='Export canonical JSON'); p.add_argument('output')
    for entity, help_text in (('section','Edit or list sections'),('slide','Edit or list slides'),('theme','Edit or list styles'),('template','Edit or list PowerPoint templates')):
        p = commands.add_parser(entity, help=help_text)
        edits = p.add_subparsers(dest='edit_cmd', required=True)
        for action in ('list','add','edit','delete'):
            e = edits.add_parser(action, help=f'{action.title()} {entity}')
            if action != 'list': e.add_argument('entity_id')
            if action in ('add','edit'): e.add_argument('--json-file', required=True, help=f'JSON object fields: {", ".join(FIELDS[entity])}')
            if entity == 'slide': e.add_argument('--section', required=action != 'list')
    p = commands.add_parser('build', help='Render local project and diagnostics'); p.add_argument('-o','--out'); p.add_argument('--theme'); t=p.add_mutually_exclusive_group(); t.add_argument('--template'); t.add_argument('--template-path'); p.add_argument('--language', choices=('en','fa'), default='en'); p.add_argument('--strict', action='store_true'); p.add_argument('--require-voices', action='store_true'); p.add_argument('--pdf')
    p = commands.add_parser('speech-prompt', help='Map whole speech or translate Persian to English'); p.add_argument('text_file'); p.add_argument('output'); p.add_argument('--language', choices=('en','fa'), default='fa'); p.add_argument('--translate-to-english', action='store_true')
    p = commands.add_parser('speech-import', help='Import stable-ID JSON script'); p.add_argument('json_file'); p.add_argument('--language', choices=('en','fa'), default='en')
    p = commands.add_parser('speech-list', help='List stored scripts'); p.add_argument('--language', choices=('en','fa'), default='en')
    p = commands.add_parser('voice-chunks', help='Export scripts and ordered MP3 manifest'); p.add_argument('output'); p.add_argument('--language', choices=('en','fa'), default='fa'); p.add_argument('--limit', type=int, default=4950)
    p = commands.add_parser('voice-add', help='Copy an MP3 into project storage'); p.add_argument('recording_id'); p.add_argument('mp3'); p.add_argument('--language', choices=('en','fa'), default='en')
    p = commands.add_parser('voice-join', help='Join MP3 parts by manifest order'); p.add_argument('recording_id'); p.add_argument('manifest'); p.add_argument('directory')
    p = commands.add_parser('voice-scan', help='Import and assign <slide-id>.mp3 files'); p.add_argument('directory'); p.add_argument('--language', choices=('en','fa'), default='en')
    commands.add_parser('voice-list', help='List recordings and durations')
    commands.add_parser('voice-assignments', help='List slide-language ranges')
    p = commands.add_parser('voice-assign', help='Assign a whole MP3 or specify millisecond bounds'); p.add_argument('slide_id'); p.add_argument('recording_id'); p.add_argument('--language', choices=('en','fa'), default='en'); p.add_argument('--start-ms', type=int, default=0); p.add_argument('--end-ms', type=int)
    p = commands.add_parser('voice-unassign', help='Clear a slide-language assignment'); p.add_argument('slide_id'); p.add_argument('--language', choices=('en','fa'), default='en')
    p = commands.add_parser('voice-play', help='Listen to an MP3 range locally via FFplay'); p.add_argument('recording_id'); p.add_argument('--start-ms', type=int, default=0); p.add_argument('--end-ms', type=int)


def execute(args):
    cmd = args.project_cmd
    if cmd == 'create':
        return {'root': str(Project.create(args.root, args.title, args.source).root)}
    if cmd == 'fields': return FIELDS[args.entity] if args.entity else FIELDS
    p = Project(args.root)
    if cmd == 'export-input':
        out = Path(args.output); out.write_text(json.dumps(p.document(), ensure_ascii=False, indent=2), encoding='utf-8'); return {'output':str(out)}
    if cmd in FIELDS:
        section = getattr(args, 'section', None)
        if args.edit_cmd == 'list': return p.list(cmd, section)
        data = json_file(args.json_file) if getattr(args, 'json_file', None) else None
        return p.edit(cmd, args.edit_cmd, args.entity_id, data, section)
    if cmd == 'build':
        result = build_project(p, args.out, template_id=args.template, template_path=args.template_path,
                               theme_id=args.theme, lang=args.language, best_effort=not args.strict, require_voices=args.require_voices)
        if args.pdf:
            from ppb.rendering.pdf import export_pdf
            try:
                result['pdf'] = str(export_pdf(result['output'], args.pdf))
            except (ValueError, OSError, RuntimeError) as exc:
                result['pdfError'] = str(exc)
        return result
    if cmd == 'speech-prompt':
        prompt = voice.whole_speech_prompt(p, args.language, Path(args.text_file).read_text(encoding='utf-8-sig'), args.translate_to_english)
        Path(args.output).write_text(prompt, encoding='utf-8'); return {'output':args.output}
    if cmd == 'speech-import': return {'imported':voice.import_scripts(p, args.language, json_file(args.json_file))}
    if cmd == 'speech-list': return voice.scripts(p, args.language)
    if cmd == 'voice-chunks': return voice.export_exchange(p, args.language, args.output, args.limit)
    if cmd == 'voice-add': return voice.import_recording(p, args.recording_id, args.language, args.mp3)
    if cmd == 'voice-join': return voice.join_parts(p, args.recording_id, args.manifest, args.directory)
    if cmd == 'voice-scan': return voice.scan_slide_recordings(p, args.language, args.directory)
    if cmd == 'voice-list': return voice.recordings(p)
    if cmd == 'voice-assignments': return voice.assignments(p)
    if cmd == 'voice-assign': return voice.assign(p, args.slide_id, args.language, args.recording_id, args.start_ms, args.end_ms)
    if cmd == 'voice-unassign': return {'removed':voice.unassign(p, args.slide_id, args.language)}
    if cmd == 'voice-play':
        player = voice.audition(p, args.recording_id, args.start_ms, args.end_ms)
        try:
            if player.wait(): raise ValueError('FFplay did not finish cleanly')
        except KeyboardInterrupt:
            player.terminate(); player.wait(); raise
        return {'played':args.recording_id}
    raise argparse.ArgumentError(None, f'Unknown action {cmd}')
