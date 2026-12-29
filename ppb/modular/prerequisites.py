"""Offline discovery shared by CLI diagnostics and the export entry points."""
from importlib.util import find_spec
import os
from pathlib import Path
import shutil
import sys

from ppb.advanced.runtime import missing_tool, tool_path

KOKORO_ASSETS = ('kokoro-v1.0.onnx', 'voices-v1.0.bin')
SPEECH_PYTHON = ('Bundled Kokoro synthesis requires Python 3.10–3.13. '
                 'On Windows use a separate Python 3.12 x64 environment; see docs/WINDOWS_SMOKE.md.')
OFFICE_MISSING = 'Install LibreOffice or set SOFFICE_BINARY to its executable.'


def office_backend():
    """Return (helper, executable). A configured helper is an explicit override."""
    if helper := os.getenv('PPB_OFFICE_HELPER'):
        return str(Path(helper).resolve()), None
    candidates = [os.getenv('SOFFICE_BINARY'), 'soffice', 'libreoffice']
    if os.name == 'nt':
        candidates += [str(Path(root) / 'LibreOffice/program/soffice.exe')
                       for key in ('ProgramFiles', 'ProgramFiles(x86)', 'ProgramW6432')
                       if (root := os.getenv(key))]
    if sys.platform == 'darwin':
        candidates.append('/Applications/LibreOffice.app/Contents/MacOS/soffice')
    for name in candidates:
        if name and (engine := shutil.which(name)):
            return None, str(Path(engine).resolve())
    return None, None


def office_problem():
    helper, executable = office_backend()
    if helper and not Path(helper).is_file():
        return 'PPB_OFFICE_HELPER does not point to a file; fix it or unset it to use LibreOffice.'
    if not (helper or executable):
        return OFFICE_MISSING
    return None


def media_blockers():
    problems = [missing_tool(name) for name in ('ffmpeg', 'ffprobe') if not tool_path(name)]
    if problem := office_problem():
        problems.insert(0, problem)
    if not find_spec('pypdfium2'):
        problems.append('Install the media extra: python -m pip install -e ".[media]".')
    return problems


def model_root(model_dir=None):
    return Path(model_dir or os.getenv('PPB_KOKORO_DIR') or Path.home() / '.ppb/kokoro').expanduser()


def speech_blockers(root):
    if not (3, 10) <= sys.version_info[:2] < (3, 14):
        return [SPEECH_PYTHON]
    problems = []
    if not all(find_spec(name) for name in ('kokoro_onnx', 'onnxruntime')):
        problems.append('Install the speech extra in this interpreter: python -m pip install -e ".[speech]".')
    missing = [name for name in KOKORO_ASSETS if not (root / name).is_file()]
    if missing:
        problems.append(f'Missing Kokoro assets in {root}: {", ".join(missing)}. See docs/WINDOWS_SMOKE.md.')
    return problems


def report():
    """Discovery only: this does not run codecs, render Office, or load models."""
    helper, office = office_backend()
    root = model_root()
    problem = office_problem()
    return {'python': sys.version.split()[0], 'interpreter': sys.executable,
            'scope': 'Discovery only; run the export/synthesis smoke tests to verify functionality.',
            'office': {'executable': office, 'helper': helper, 'blockers': [problem] if problem else []},
            'ffmpeg': {name: tool_path(name) for name in ('ffmpeg', 'ffprobe', 'ffplay')},
            'mp4Blockers': media_blockers(),
            'kokoro': {'directory': str(root),
                       'assetsFound': {name: (root / name).is_file() for name in KOKORO_ASSETS},
                       'wavBlockers': speech_blockers(root),
                       'mp3AdditionalBlockers': [] if tool_path('ffmpeg') else [missing_tool('ffmpeg')]},
            'optionalResearchTools': {name: tool_path(name) for name in ('pandoc', 'pdftoppm', 'tesseract')}}
