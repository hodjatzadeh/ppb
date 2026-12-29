"""Stable recovery tickets and safe, bounded local JSON exchange."""
import json
from pathlib import Path
from uuid import uuid4

MAX_RESPONSE = 512_000
PORT_MODULES = {'strategy.v1': 'strategy', 'template.v1': 'template', 'research.find.v1': 'research'}


def read_response(path):
    """File import is local only and never treats text as executable code."""
    with Path(path).open('rb') as stream:
        data = stream.read(MAX_RESPONSE + 1)
    if len(data) > MAX_RESPONSE:
        raise ValueError('Recovery response exceeds 512,000 bytes')
    return json.loads(data.decode('utf-8-sig'))


def ticket(job, position, port_name, port, exc):
    missing = isinstance(exc, ImportError)
    module = PORT_MODULES.get(port_name, port_name)
    request = {'jobId': job, 'step': position, 'port': port_name, 'requestId': uuid4().hex}
    return {**request, 'module': module,
            'diagnostic': {'code': 'PPB_MODULE_UNAVAILABLE' if missing else 'PPB_MODULE_FAILED',
                           'severity': 'error', 'module': module, 'operation': port_name,
                           'jobId': job, 'step': position, 'actual': type(exc).__name__,
                           'message': 'Install or repair the provider and retry, or import a matching result.',
                           'diagnosticId': uuid4().hex},
            'actions': ['retry', 'submit_result', 'submit_file', 'cancel'],
            'installHelp': f'Run ppb module {module} info; see that module ZIP’s INSTALL.md.',
            'responseEnvelope': {**request, 'result': None},
            'resultSchema': port.output.model_json_schema()}
