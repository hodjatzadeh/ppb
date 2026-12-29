"""Use one language per deck; storage retains both language variants."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from ppb.application import narration
from ppb.application.build import diagnostic, export
from ppb.rendering.curated import CATALOG, DECK
from ppb.serialization.readers import from_dict


def build_project(project, output=None, *, template_id=None, theme_id=None, template_path=None,
                  lang='en', best_effort=True, require_voices=False):
    doc = from_dict(project.document())
    script_by_id = {row['slideId']: row['text'] for row in narration.scripts(project, lang)}
    voices = {row['id']: row for row in narration.recordings(project)}
    assigned = {row['slide_id']: row for row in narration.assignments(project) if row['lang'] == lang}
    issues, tracks = [], {}
    templates = {row['id']: row for row in project.list('template')}
    themes = {row['id']: row for row in project.list('theme')}
    if template_id is not None:
        template = project.root / templates[template_id]['path']
    elif template_path:
        template = Path(template_path)
    elif len(templates) == 1:
        template = project.root / next(iter(templates.values()))['path']
    else:
        raise ValueError('Choose a registered template ID or specify a template path')
    out = Path(output) if output else project.root / 'output' / f'presentation_{lang}.pptx'
    curated = project.root / 'assets' / 'curated'
    with TemporaryDirectory() as temporary:
        for si, sec in enumerate(doc.sections):
            for i, slide in enumerate(sec.slides):
                slide.presenter_script = script_by_id.get(slide.id)
                assignment = assigned.get(slide.id)
                path = f'sections[{si}].slides[{i}]'
                if assignment is None:
                    if require_voices:
                        issues.append(diagnostic('error', 'audio', f'No {lang} recording assigned', path))
                    elif slide.presenter_script:
                        issues.append(diagnostic('warning', 'audio', f'No {lang} recording assigned', path))
                    continue
                try:
                    tracks[slide.id] = narration.render_clip(project, assignment, voices[assignment['recording_id']],
                                                             Path(temporary) / f'clip_{si}_{i}.mp3')
                except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
                    issues.append(diagnostic('error', 'audio', str(exc), path))
        return export(doc, template, out, style=themes[theme_id] if theme_id else None, tracks=tracks,
                      assets=project.root / 'assets', curated_dir=curated if all((curated / p).is_file() for p in (CATALOG, DECK)) else None,
                      issues=issues, best_effort=best_effort)
