"""Narrow JSON adapters for modules not already exposed by Workbench."""


def module_inventory():
    from ppb.modular.registry import inventory
    return inventory()


def template_catalog(directory):
    from ppb.rendering.curated import inspect_catalog
    return inspect_catalog(directory)


def author_validate(source, strict=False):
    from ppb.application.validate import validate
    from ppb.serialization.readers import read
    errors, warnings = validate(read(source), strict=strict)
    return {'errors': errors, 'warnings': warnings}


def author_apply(source, answers, output):
    from ppb.application.edit import apply_answers
    return {'output': str(apply_answers(source, answers, output))}


def narration_plan(source, voice_dir, output=None):
    from ppb.application.voice import make_manifest
    from ppb.serialization.readers import read
    return make_manifest(read(source), voice_dir, output)


def pptx_build(source, template, output, voice_dir=None, best_effort=False):
    from ppb.application.build import diagnostic, export, read_for_export
    from ppb.application.voice import mp3_tracks
    document, issues = read_for_export(source, best_effort)
    tracks, missing = mp3_tracks(document, voice_dir) if voice_dir else ({}, [])
    issues.extend(diagnostic('warning','audio','Missing MP3',f'sections[{i}].slides[{j}]')
                  for i, section in enumerate(document.sections) for j, slide in enumerate(section.slides)
                  if slide.id in missing)
    return export(document, template, output, tracks=tracks, issues=issues, best_effort=best_effort)


def pdf_export(pptx, output):
    from ppb.rendering.pdf import export_pdf
    return {'output': str(export_pdf(pptx, output))}


def doctor():
    from ppb.modular.prerequisites import report
    return report()


ACTIONS = {'doctor': doctor, 'module-inventory': module_inventory, 'template-catalog': template_catalog,
           'author-validate': author_validate, 'author-apply': author_apply,
           'narration-plan': narration_plan, 'pptx-build': pptx_build, 'pdf-export': pdf_export}
