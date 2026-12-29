"""Shared export orchestration and machine-readable diagnostics."""
import json
from pathlib import Path
import re

from ppb.application.validate import validate
from ppb.rendering.pptx_renderer import build


def diagnostic(severity, stage, message, path=''):
    item = dict(severity=severity, stage=stage, message=message, path=path)
    match = re.match(r'(sections\[\d+\]\.slides\[\d+\])', path)
    if match:
        item['position'] = match[1]
    return item


def export(doc, template, output, *, best_effort=False, strict=True, issues=None, **kwargs):
    """Continue after localized failures, not invalid templates or output paths."""
    messages = list(issues or [])
    errors, warnings = validate(doc, strict=strict)
    for severity, rows in (('error', errors), ('warning', warnings)):
        messages.extend(diagnostic(severity, 'validate', code, path) for path, code in rows)
    if not best_effort and any(x['severity'] == 'error' for x in messages):
        raise ValueError('; '.join(f"{x['path']}: {x['message']}" for x in messages if x['severity'] == 'error'))
    build(doc, template, output, best_effort=best_effort, diagnostics=messages, **kwargs)
    summary = {'output': str(output), 'status': 'completed_with_errors' if any(x['severity'] == 'error' for x in messages) else 'completed', 'issues': messages}
    sidecar = Path(output).with_suffix('.diagnostics.json')
    sidecar.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    return summary


def read_for_export(path, best_effort):
    """Recover bad slide content in otherwise readable canonical JSON."""
    from ppb.serialization.readers import _blocks, from_dict, read
    if not best_effort or Path(path).suffix.lower() != '.json':
        return read(path), []
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    issues = []
    for si, section in enumerate(data.get('presentation', data).get('sections', [])):
        for i, slide in enumerate(section.get('slides', [])):
            raw = slide.get('content', []) or []
            good = []
            for bi, block in enumerate(raw if isinstance(raw, list) else [raw]):
                try:
                    _blocks([block])
                except (AttributeError, KeyError, TypeError, ValueError) as exc:
                    issues.append(diagnostic('error', 'parse', str(exc), f'sections[{si}].slides[{i}].content[{bi}]'))
                else:
                    good.append(block)
            slide['content'] = good
    return from_dict(data), issues
