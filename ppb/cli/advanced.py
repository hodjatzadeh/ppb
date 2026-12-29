"""Discoverable CLI over the same services used by the desktop and HTTP."""
import json
from pathlib import Path

from ppb.advanced.service import Workbench


COMMANDS = {'voice', 'evidence', 'media-build', 'workbench', 'serve', 'strategy', 'content-mix', 'research', 'pipeline'}


def register(sub):
    p = sub.add_parser('voice', help='Standalone or project Kokoro narration')
    p.add_argument('--model-dir')
    group = p.add_subparsers(dest='action', required=True)
    group.add_parser('list', help='List all supported English accents and voices')
    q = group.add_parser('generate', help='Generate one MP3/WAV, no project required')
    text = q.add_mutually_exclusive_group(required=True)
    text.add_argument('--text'); text.add_argument('--source')
    q.add_argument('-o', '--output', required=True)
    t = group.add_parser('project', help='Generate and assign English recordings to project slides')
    t.add_argument('project'); t.add_argument('--slide-id', action='append', dest='slide_ids')
    t.add_argument('--replace', action='store_true')
    for a in (q, t):
        a.add_argument('--voice', default='af_heart'); a.add_argument('--speed', type=float, default=1.)
    p = sub.add_parser('evidence', help='Build a local evidence index and save private research sections')
    p.add_argument('db', help='Local SQLite index path')
    group = p.add_subparsers(dest='action', required=True)
    q = group.add_parser('add'); q.add_argument('source'); q.add_argument('--uri', default=''); q.add_argument('--ocr', action='store_true')
    q = group.add_parser('search'); q.add_argument('query'); q.add_argument('--limit', type=int, default=8)
    q = group.add_parser('save'); q.add_argument('title'); q.add_argument('query'); q.add_argument('--pick', dest='picks', type=int, action='append'); q.add_argument('--note', default='')
    group.add_parser('sections')
    p = sub.add_parser('media-build', help='Export timed PPTX / narrated MP4 with optional static PDF')
    sources = p.add_mutually_exclusive_group(required=True)
    sources.add_argument('--source'); sources.add_argument('--project')
    p.add_argument('--template', default='templates/Template.pptx'); p.add_argument('--assets')
    for key in ('pptx', 'mp4', 'pdf', 'voice-dir', 'style', 'special-voice'):
        p.add_argument('--'+key)
    p.add_argument('--fps', type=int, default=24); p.add_argument('--width', type=int, default=1280)
    p.add_argument('--default-ms', type=int, default=3600)
    p.add_argument('--language', choices=('en','fa'), default='en')
    p.add_argument('--strict', dest='best_effort', action='store_false')
    p = sub.add_parser('workbench', help='Automation: pass an operation and JSON arguments')
    p.add_argument('--model-dir'); p.add_argument('operation'); p.add_argument('--args')
    from ppb.authoring.operations import OPERATIONS
    for group, prefix, summary in (
        ('strategy','strategy','Propose a brief or select a template'),
        ('content-mix','mix','Inspect a template or prepare a fit prompt'),
        ('research','research','Collect and cite local evidence'),
        ('pipeline','pipeline','Enqueue, review and resume supervised jobs'),
    ):
        p = sub.add_parser(group,help=summary)
        actions = p.add_subparsers(dest='operation',required=True)
        for operation, func in OPERATIONS.items():
            if operation.startswith(prefix+'-'):
                from inspect import signature
                action = actions.add_parser(operation.removeprefix(prefix+'-'), description=str(signature(func)))
                action.set_defaults(operation=operation)
                action.add_argument('--args',required=True,help='UTF-8 JSON object with named arguments')
    p = sub.add_parser('serve', help='Loopback-only HTTP job API')
    p.add_argument('--port', type=int, default=8766); p.add_argument('--workers', type=int, default=2); p.add_argument('--model-dir')


def _jsonfile(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def execute(args):
    values = vars(args).copy()
    cmd = values.pop('cmd')
    wb = Workbench(values.pop('model_dir', None), values.pop('workers', 2))
    try:
        if cmd == 'serve':
            from ppb.advanced.http import server
            with server(wb, values['port']) as httpd:
                print(f'PPB local API: http://127.0.0.1:{httpd.server_port}', flush=True)
                try:
                    httpd.serve_forever()
                except KeyboardInterrupt:
                    pass
            return 0
        if cmd in ('workbench','strategy','content-mix','research','pipeline'):
            result = wb.run(values['operation'], _jsonfile(values['args']) if values['args'] else {})
        elif cmd == 'media-build':
            for key in ('style','special_voice'):
                values[key] = _jsonfile(values[key]) if values[key] else None
            result = wb.run(cmd, values)
        else:
            result = wb.run(cmd+'-'+values.pop('action'), values)
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        return 2 if isinstance(result, dict) and (result.get('errors') or result.get('status') == 'completed_with_errors') else 0
    finally:
        wb.close()
