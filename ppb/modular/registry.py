"""Explicit migration inventory; not an updater or arbitrary plugin loader."""
from dataclasses import asdict, dataclass
from importlib import metadata
from importlib.util import find_spec

from ppb import __version__


@dataclass(frozen=True)
class Module:
    purpose: str
    sources: tuple[str, ...]
    actions: tuple[str, ...]
    libraries: tuple[str, ...] = ()
    extras: tuple[str, ...] = ()
    tools: tuple[str, ...] = ()
    ports: tuple[str, ...] = ()


MODULES = {
    'core': Module('Contracts, diagnostics, registry and presentation-neutral transports',
                   ('modular','domain','advanced/runtime','advanced/service','advanced/http','cli/app','cli/advanced','desktop','advanced/desktop','desktop_project'),
                   ('capabilities', 'module-inventory', 'doctor'), ('pydantic',)),
    'workflow': Module('Durable FIFO, operator review, compatible recovery', ('authoring/contracts','authoring/pipeline','authoring/operations'),
                       ('pipeline-enqueue','pipeline-run','pipeline-status','pipeline-submit','pipeline-review','pipeline-recover','pipeline-resolve','pipeline-diagnostics'), ('pydantic',)),
    'strategy': Module('Macro rationale before research', ('authoring/strategy',), ('strategy-propose',), ('pydantic',), ports=('strategy.v1',)),
    'research': Module('Local retrieval and cited private notes', ('authoring/research','advanced/evidence'),
                       ('research-collect','research-search','research-note','research-notes'), ('pydantic','pypdf','python-pptx','openpyxl','python-docx'),
                       ('research',), ('pandoc [EPUB/ODT/RTF]','pdftoppm + tesseract [opt-in OCR]'), ('research.find.v1',)),
    'template': Module('Layout eligibility, inventory and fit', ('authoring/content_mix','rendering/template','rendering/curated'),
                       ('strategy-template','mix-inventory','mix-fit','mix-prompt','template-catalog'), ('python-pptx','lxml','openpyxl'), ports=('template.v1',)),
    'authoring': Module('Read, validate and enrich semantic inputs', ('serialization','application/prepare','application/edit','application/validate','application/capabilities'),
                        ('author-prompt','author-validate','author-apply'), ('pydantic',)),
    'project': Module('Local data store, CRUD and authoring sessions', ('storage','application/project_build','cli/project'),
                      ('project-command',)),
    'narration': Module('Scripts, language exchange, timeline ranges and synthesis', ('application/narration','application/voice','advanced/speech'),
                        ('voice-list','voice-generate','voice-project','narration-plan'), ('kokoro-onnx','numpy'), ('speech',), ('ffmpeg','ffprobe','eSpeak NG [Kokoro]')),
    'pptx': Module('Native PowerPoint, shapes, charts, narration and show timing', ('application/build','rendering/pptx_renderer','rendering/visuals','rendering/audio','rendering/native_show'),
                   ('pptx-build',), ('python-pptx','lxml','pydantic','Pillow','matplotlib'), tools=('ffprobe [narration timing]',)),
    'pdf': Module('Static exact-size conversion and validation', ('rendering/pdf',), ('pdf-export',), ('python-pptx','pypdf'), tools=('LibreOffice',)),
    'video': Module('Rendered MP4 timeline and graphical plugins', ('advanced/movie','advanced/shows'), ('media-build',),
                    ('python-pptx','lxml','pydantic','Pillow','pypdfium2'), ('media',), ('ffmpeg','ffprobe','LibreOffice')),
}


def _version(distribution):
    try:
        return metadata.version(distribution)
    except metadata.PackageNotFoundError:
        return None


def _present(path):
    try:
        return find_spec('ppb.' + path.replace('/', '.')) is not None
    except (ImportError, ValueError):
        return False


def inventory(module=None):
    """Presence is not readiness; verify the chosen operation's prerequisites."""
    wanted = MODULES if module is None else {module: MODULES[module]}
    result = {}
    for key, entry in wanted.items():
        definitions = {path: _present(path) for path in entry.sources}
        result[key] = {'id': key, **asdict(entry), 'sourcePresence': definitions,
                       'runtimeSourceVersion': __version__,
                       'installedDistributionVersion': _version('ppb'),
                       'detectedDependencies': {name: _version(name) for name in entry.libraries},
                       'availableUpdate': None, 'readiness': 'not-probed'}
    return {'schemaVersion': 1, 'modules': result}
