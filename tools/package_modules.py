"""Build module-scoped source packs. Run at repository root after validation."""
import inspect
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from ppb import __version__
from ppb.advanced.service import Workbench
from ppb.authoring.contracts import PORTS
from ppb.modular.registry import MODULES, inventory

OUT = Path('output') / f'v{__version__}'
ZIP_DIR = OUT / 'modules'
SMOKE = {
    'core': ('module-inventory', {}),
    'workflow': ('pipeline-status', {'db': 'output/module-smoke/queue.sqlite3'}),
    'strategy': ('strategy-propose', {'value': {'topic': 'Pilot', 'audience': 'Owners', 'barrier': 'risk',
                 'decision': 'Test a pilot', 'success': 'Record a stop-or-go decision'}}),
    'research': ('research-notes', {'db': 'output/module-smoke/research.sqlite3'}),
    'template': ('mix-inventory', {'source': 'templates/Template.pptx', 'output': 'output/module-smoke/mix.xml'}),
    'authoring': ('author-validate', {'source': 'examples/basic.xml'}),
    'project': ('project-command', {'arguments': ['output/module-smoke/project', 'create']}),
    'narration': ('voice-list', {}),
    'pptx': ('pptx-build', {'source': 'examples/basic.ready.xml', 'template': 'templates/Template.pptx', 'output': 'output/module-smoke/demo.pptx'}),
    'pdf': ('pdf-export', {'pptx': 'output/module-smoke/demo.pptx', 'output': 'output/module-smoke/demo.pdf'}),
    'video': ('media-build', {'source': 'examples/basic.ready.xml', 'template': 'templates/Template.pptx', 'mp4': 'output/module-smoke/demo.mp4', 'fps': 12, 'width': 480}),
}


def json_text(value):
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n'


def build():
    ZIP_DIR.mkdir(parents=True, exist_ok=True)
    snapshot = inventory()
    (OUT/'PPB_Module_Inventory.json').write_text(json_text(snapshot), encoding='utf-8')
    schemas = {name: {'request': port.input.model_json_schema(), 'result': port.output.model_json_schema()}
               for name, port in PORTS.items()}
    (OUT/'PPB_Registered_Port_Schemas.json').write_text(json_text(schemas), encoding='utf-8')
    wb = Workbench()
    try:
        for key, module in MODULES.items():
            args_pdf = ' Run the pptx pack sample first.' if key == 'pdf' else ''
            action, example = SMOKE[key]
            extras = ','.join((*module.extras, 'test'))
            guide = f'''# PPB {key} module — installation

This is a source handoff for the **shared PPB {__version__} runtime**, not an independent Python distribution. Extract it into a separate folder. Unzip `PPB_v{__version__}_Runtime.zip` elsewhere; from the runtime root, create a Python 3.10+ virtual environment with `python -m venv .venv`, activate it (`source .venv/bin/activate` or `.venv\\Scripts\\Activate.ps1`), then `python -m pip install -e ".[{{extras}}]"`. If installing the speech extra, use Python 3.12 x64 on Windows; Python 3.14+ skips Kokoro. Run commands from the runtime root. Keep the bundled private template out of public repositories.

Prerequisites beyond Python: {', '.join(module.tools) or 'none for listed command-line operations'}. All desktop consoles require Tkinter and a graphical desktop; confirm with `python -m tkinter`. Install the OS/vendor Tk package locally if missing. Install executable dependencies using the platform's supported installer. For Kokoro, supply weights and voices from the approved model release and set `PPB_KOKORO_DIR`; see runtime `docs/KOKORO_ASSETS_v1.0.txt`. None of these external tools or models ship in this ZIP.

`ppb module {key} info` prints current help; `ppb module {key} ui` opens this module’s desktop panel. Commands use JSON arguments and return JSON. Read `HELP.md` for a sample and `docs/` for contract and rewrite guidance. Do not overwrite the runtime by extracting this ZIP on top of it. To develop, branch the complete runtime source or your GitHub checkout and change the listed files there.
'''.replace('{extras}', extras)
            signatures = {name: str(inspect.signature(wb.operations[name])) for name in module.actions}
            help_text = f'''# {key}: {module.purpose}

Run from the runtime root. Example:

```text
ppb module {key} {action} --args <EXTRACTED_MODULE_FOLDER>/example.args.json
```

Example paths are relative to the runtime root. Choose a fresh output folder for write operations.{args_pdf}
The shared CLI, Python `Workbench.run`, and authenticated loopback API have the same named argument surface. See `INSTALL.md` for the desktop UI and dependencies; it is a module-scoped operation panel, not a custom domain editor.

| Action | Named arguments |
|---|---|
''' + ''.join(f'| `{name}` | `{sig}` |\n' for name,sig in signatures.items())
            with ZipFile(ZIP_DIR/f'PPB_{key.title()}_Module.zip', 'w', ZIP_DEFLATED) as z:
                z.writestr('INSTALL.md', guide)
                z.writestr('HELP.md', help_text)
                z.writestr('manifest.json', json_text(snapshot['modules'][key] | {'signatures': signatures, 'runtimeRequired': __version__}))
                z.writestr('example.args.json', json_text(example))
                z.writestr('run_module.py', f'''"""Run this module against the installed PPB runtime."""\nimport sys\nfrom ppb.modular.surface import main\n\nif __name__ == '__main__':\n    raise SystemExit(main([{key!r}, *sys.argv[1:]]))\n''')
                if module.ports or key in ('workflow','core'):
                    selected = {name: schemas[name] for name in (module.ports or tuple(schemas))}
                    z.writestr('contracts/registered-ports.json', json_text(selected))
                for spec in module.sources:
                    stem = Path('ppb')/spec
                    paths = sorted(stem.rglob('*.py')) if stem.is_dir() else [stem.with_suffix('.py')]
                    for path in paths:
                        z.write(path, 'source/'+path.as_posix())
                for path in [*sorted(Path('docs').glob('PPB_*md')), Path('docs/WINDOWS_SMOKE.md')]:
                    z.write(path)
                for path in ('tests/test_v07_contracts.py','tests/test_v08_modular.py','tests/test_windows_smoke.py'):
                    z.write(path)
    finally:
        wb.close()


if __name__ == '__main__':
    build()
