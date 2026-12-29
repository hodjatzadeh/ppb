"""Portable regressions for the Windows handoff; no Windows tools required."""
from pathlib import Path
from unittest.mock import patch

from pptx import Presentation
import pytest

from ppb.advanced.service import Workbench
from ppb.advanced.speech import KokoroSpeech
from ppb.application.validate import validate
from ppb.modular import prerequisites as checks
from ppb.rendering.pdf import export_pdf
from ppb.serialization.readers import read
from tools.package_modules import SMOKE


def test_export_examples_are_strict_but_authoring_example_stays_draft(tmp_path):
    for module in ('pptx', 'video'):
        assert validate(read(SMOKE[module][1]['source']), strict=True) == ([], [])
    draft = SMOKE['authoring'][1]['source']
    assert ('sections[0].slides[0].heading', 'required_heading') in validate(read(draft))[1]
    action, args = SMOKE['pptx']
    out = tmp_path / 'demo.pptx'
    host = Workbench()
    try:
        assert host.run(action, {**args, 'output': str(out)})['status'] == 'completed'
        assert len(Presentation(out).slides) > 0
    finally:
        host.close()


def test_speech_unsupported_python_does_not_create_output(tmp_path):
    engine = KokoroSpeech(tmp_path)
    output = tmp_path / 'existing.wav'
    output.write_bytes(b'existing')
    with patch.object(checks, 'sys') as python:
        python.version_info = (3, 15, 3)
        with pytest.raises(RuntimeError, match='Python 3.12'):
            engine.generate('Hello.', output)
    assert output.read_bytes() == b'existing'


def test_doctor_and_mp4_report_all_blockers(monkeypatch, tmp_path):
    monkeypatch.setattr(checks, 'office_backend', lambda: (None, None))
    monkeypatch.setattr(checks, 'tool_path', lambda _: None)
    monkeypatch.setattr(checks, 'find_spec', lambda _: None)
    monkeypatch.setenv('PPB_KOKORO_DIR', str(tmp_path))
    host = Workbench()
    try:
        report = host.run('doctor', {})
        assert len(report['mp4Blockers']) == 4
        assert not any(report['kokoro']['assetsFound'].values())
        output = tmp_path / 'demo.mp4'
        with pytest.raises(RuntimeError, match='LibreOffice.*ffmpeg.*ffprobe.*media extra'):
            host.render(source='examples/basic.ready.xml', mp4=str(output))
        assert not output.exists()
    finally:
        host.close()


def test_windows_missing_pdf_source_has_actionable_error(tmp_path):
    with pytest.raises(FileNotFoundError, match='Build it before exporting PDF'):
        export_pdf(tmp_path / 'missing.pptx', tmp_path / 'demo.pdf')


def test_ffmpeg_directory_override_is_shared(monkeypatch, tmp_path):
    from ppb.advanced import runtime
    monkeypatch.setenv('PPB_FFMPEG_DIR', str(tmp_path / 'Space in Path'))
    monkeypatch.setattr(runtime.shutil, 'which', lambda name: name)
    assert Path(checks.tool_path('ffprobe')).parent == tmp_path / 'Space in Path'
    assert Path(checks.tool_path('ffprobe')).stem == 'ffprobe'
