"""Common application operations for Python, CLI, local HTTP and desktop."""
from pathlib import Path
from tempfile import TemporaryDirectory
from subprocess import SubprocessError
from uuid import uuid4
import json

from ppb.authoring.operations import OPERATIONS
from ppb.modular.actions import ACTIONS
from ppb.advanced.runtime import Resources, atomic_output


class Workbench:
    def __init__(self, model_dir=None, workers=2):
        self.resources = Resources(workers)
        self.model_dir = model_dir
        self.synth = None
        self.operations = {
            'capabilities': self.describe, 'voice-list': self.voice_list, 'voice-generate': self.voice,
            'voice-project': self.voice_project, 'evidence-add': self.evidence_add,
            'evidence-search': self.evidence_search, 'evidence-save': self.evidence_save,
            'evidence-sections': self.evidence_sections, 'media-build': self.render,
            'project-command': self.project_command, 'author-prompt': self.author_prompt,
            **OPERATIONS, **ACTIONS,
        }

    def describe(self):
        import inspect
        try:
            from ppb.advanced.evidence import FORMATS
        except ImportError:
            FORMATS = ()
        try:
            from ppb.advanced.shows import capabilities
            shows = capabilities()
        except ImportError:
            shows = None
        return {'operations': {name: str(inspect.signature(fn)) for name, fn in self.operations.items()},
                'evidenceFormats': list(FORMATS), 'voiceLimit': 50000,
                'shows': shows, 'timeline': 'slide.attributes.temporaryShows, schemaVersion=1'}

    def run(self, name, payload):
        if name not in self.operations or not isinstance(payload, dict):
            raise ValueError('Use an operation from capabilities and a JSON object')
        return self.operations[name](**payload)

    def submit(self, name, payload):
        return self.resources.submit(self.run, name, payload)

    @staticmethod
    def voice_list():
        from ppb.advanced.speech import voices
        return voices()

    def voice(self, output, voice='af_heart', speed=1., text=None, source=None):
        if (source is None) == (text is None):
            raise ValueError('Supply either text or a UTF-8 source file')
        if source is not None:
            with Path(source).open(encoding='utf-8-sig') as stream:
                text = stream.read(50_001)
        with self.resources.speech:
            if self.synth is None:
                from ppb.advanced.speech import KokoroSpeech
                self.synth = KokoroSpeech(self.model_dir)
            return self.synth.generate(text, output, voice=voice, speed=speed)

    def voice_project(self, project, voice='af_heart', speed=1., slide_ids=None, replace=False):
        from ppb.application import narration
        from ppb.storage.project import Project
        project = Project(project)
        assigned = {a['slide_id'] for a in narration.assignments(project) if a['lang'] == 'en'}
        rows = narration.scripts(project, 'en')
        if slide_ids is not None:
            if not isinstance(slide_ids, list) or set(slide_ids) - {row['slideId'] for row in rows}:
                raise ValueError('Choose existing slide IDs')
            rows = [row for row in rows if row['slideId'] in slide_ids]
        result = {'assigned': [], 'skipped': [], 'errors': []}
        with TemporaryDirectory(prefix='ppb-voice-') as folder:
            for row in rows:
                key = row['slideId']
                if not row['text'] or key in assigned and not replace:
                    result['skipped'].append(key)
                    continue
                try:
                    path = str(Path(folder) / 'clip.mp3')
                    self.voice(path, voice, speed, text=narration.check_script(row['text']))
                    rid = 'kokoro_' + uuid4().hex
                    narration.import_recording(project, rid, 'en', path)
                    narration.assign(project, key, 'en', rid)
                    result['assigned'].append(key)
                except Exception as exc:
                    result['errors'].append({'slideId': key, 'message': str(exc)})
        return result

    @staticmethod
    def evidence_add(db, source, uri='', ocr=False):
        from ppb.advanced.evidence import Evidence
        return Evidence(db).ingest(source, uri, ocr)

    @staticmethod
    def evidence_search(db, query, limit=8):
        from ppb.advanced.evidence import Evidence
        return Evidence(db).find(query, limit)

    @staticmethod
    def evidence_save(db, title, query, picks=None, note=''):
        from ppb.advanced.evidence import Evidence
        return Evidence(db).save(title, query, picks, note)

    @staticmethod
    def evidence_sections(db):
        from ppb.advanced.evidence import Evidence
        return Evidence(db).sections()

    @staticmethod
    def author_prompt(source, output, scripts=True, visuals=True):
        from ppb.application.prepare import prepare
        files = prepare(source, output, scripts=scripts, visuals=visuals)
        return dict(zip(('canonical', 'prompt', 'dataRequest'), map(str, files)))

    @staticmethod
    def project_command(arguments):
        """Expose v0.5 CRUD and narration operations without a process/shell bridge."""
        import argparse
        from ppb.cli import project

        class Parser(argparse.ArgumentParser):
            def error(self, message):
                raise ValueError(message)

        if (not isinstance(arguments, list) or len(arguments) > 40 or
            not all(isinstance(x, str) and len(x) < 4096 for x in arguments) or
            '--help' in arguments or '-h' in arguments):
            raise ValueError('Use an argument array as in `ppb project --help`')
        parser = Parser(prog='ppb project', add_help=False)
        project.register(parser)
        parsed = parser.parse_args(arguments)
        if parsed.project_cmd in ('build', 'voice-play'):
            raise ValueError('Use media-build for API renders; audition on the desktop or CLI')
        return project.execute(parsed)

    def render(self, source=None, template='templates/Template.pptx', assets=None, pptx=None, mp4=None, pdf=None, voice_dir=None,
               special_voice=None, fps=24, width=1280, default_ms=3600, best_effort=True,
               style=None, project=None, language='en'):
        """Build a narrated deck/video from input plus recordings, or a v0.5 project."""
        from ppb.advanced.movie import media_outputs, roles
        from ppb.advanced.shows import Theme
        from ppb.application import narration
        from ppb.application.build import diagnostic, export, read_for_export
        from ppb.rendering.pdf import export_pdf
        from ppb.serialization.readers import from_dict
        from ppb.storage.project import Project, _id
        import shutil
        if not pptx and not mp4:
            raise ValueError('Request at least one of PPTX or MP4')
        if bool(project) == bool(source):
            raise ValueError('Supply either source or a project folder')
        if project and voice_dir:
            raise ValueError('Project builds use its saved assignments, not voice_dir')
        output_paths = [Path(v).resolve() for v in (pptx, mp4, pdf) if v]
        protected = {Path(v).resolve() for v in (source, template) if v}
        if len(set(output_paths)) != len(output_paths) or protected.intersection(output_paths):
            raise ValueError('Choose distinct outputs that do not overwrite source or template')
        for v, suffix in ((pptx, '.pptx'), (mp4, '.mp4'), (pdf, '.pdf')):
            if v and Path(v).suffix.lower() != suffix:
                raise ValueError(f'Output must use the {suffix} extension')
        narration.language(language)
        if mp4:
            from ppb.modular.prerequisites import media_blockers
            if problems := media_blockers():
                raise RuntimeError('MP4 prerequisites missing: ' + ' '.join(problems))
        with self.resources.video, TemporaryDirectory(prefix='ppb-build-') as folder:
            tmp = Path(folder)
            tracks = {}
            if project:
                local = Project(project)
                doc = from_dict(local.document())
                issues = []
                recordings = {r['id']: r for r in narration.recordings(local)}
                assignments = {a['slide_id']: a for a in narration.assignments(local) if a['lang'] == language}
                scripts = {r['slideId']: r['text'] for r in narration.scripts(local, language)}
                for si, section in enumerate(doc.sections):
                    for i, slide in enumerate(section.slides):
                        slide.presenter_script = scripts.get(slide.id)
                        if slide.id in assignments:
                            a = assignments[slide.id]
                            try:
                                tracks[slide.id] = narration.render_clip(local, a, recordings[a['recording_id']], tmp/f'{si}_{i}.mp3')
                            except (OSError, ValueError, KeyError, RuntimeError, SubprocessError) as exc:
                                issues.append(diagnostic('error', 'audio', str(exc), f'sections[{si}].slides[{i}]'))
            else:
                doc, issues = read_for_export(source, best_effort)
                if voice_dir:
                    for sid, slide in roles(doc):
                        if slide is None:
                            continue
                        p = Path(voice_dir) / (_id(sid) + '.mp3')
                        if p.is_file():
                            tracks[sid] = p
            for key, p in (special_voice or {}).items():
                if not key.startswith('@') or Path(p).suffix.lower() != '.mp3':
                    raise ValueError('Special-page audio must map @role IDs to MP3 files')
                tracks[key] = p
            if any('nativeShow' in slide.attributes for sec in doc.sections for slide in sec.slides):
                raise ValueError('Native shows use ppb build (or project build); media-build is the legacy MP4/overlay path')
            plan = list(roles(doc))
            if set(tracks)-{key for key, _ in plan}:
                raise ValueError('Unknown audio role in this presentation')
            from ppb.advanced.movie import duration_ms
            for si, section in enumerate(doc.sections):
                for i, slide in enumerate(section.slides):
                    position = f'sections[{si}].slides[{i}]'
                    if slide.id in tracks:
                        try:
                            if Path(tracks[slide.id]).suffix.lower() != '.mp3':
                                raise ValueError('Use an MP3 narration file')
                            narration.duration_ms(tracks[slide.id])
                            duration_ms(tracks[slide.id])
                        except Exception as exc:
                            if not best_effort:
                                raise
                            issues.append(diagnostic('error', 'audio', str(exc), position))
                            tracks.pop(slide.id)
                    elif slide.presenter_script:
                        issues.append(diagnostic('warning','audio','No selected MP3; this page will be silent',position))
            assets = assets or (local.root / "assets" if project else "assets")
            curated = Path(assets) / 'curated'
            base = export(doc, template, tmp/'base.pptx', best_effort=best_effort, issues=issues, assets=assets,
                          style=style, curated_dir=curated if curated.is_dir() else None, native_shows=False)
            still = export_pdf(tmp/'base.pptx', tmp/'static.pdf')
            custom = style or {}
            theme = Theme(background='#'+custom.get('dark_color','132630'), ink='#'+custom.get('light_color','F1F7F7'),
                          font=custom.get('fonts', {}).get('body','DejaVuSans.ttf'))
            skip = {issue.get('slideId') for issue in base['issues'] if issue['stage']=='render'}
            report = media_outputs(doc, tmp/'base.pptx', still, tracks, assets, pptx=pptx, mp4=mp4, fps=fps,
                                   width=width, default_ms=default_ms, best_effort=best_effort, theme=theme, skip_show_ids=skip)
            report['issues'] = base['issues'] + report['issues']
            report['status'] = 'completed_with_errors' if any(x['severity']=='error' for x in report['issues']) else 'completed'
            report['outputs'] = {k:str(v) for k,v in {'pptx':pptx, 'mp4':mp4, 'pdf':pdf}.items() if v}
            for out in (pptx, mp4):
                if out:
                    with atomic_output(Path(out).with_suffix(Path(out).suffix + '.report.json')) as candidate:
                        candidate.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
            if pdf:
                with atomic_output(pdf) as candidate:
                    shutil.copyfile(still, candidate)
            return report

    def close(self):
        self.resources.close()
